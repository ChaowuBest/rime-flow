//! Protocol, one message per line, fields separated by tabs:
//!
//! in:  `start ID`, `stop ID` (key released), `cancel ID`,
//!      `accept ID TEXT`, `reject ID` (what became of a `final`; only matters with `--keep`)
//! out: `ready`, `recording ID`, `partial ID TEXT`, `final ID TEXT`,
//!      `choices ID PIECE...` (the same text in pieces; replacements follow each after U+001F),
//!      `error ID REASON` (ID 0 is the process itself)
//!
//! A cancelled ID gets no further `partial` or `final`. Closing stdin ends the process. The
//! microphone is open only between `start` and the end of that utterance.
mod asr;
mod bpe;
mod clean;
mod keep;
mod revise;
mod tail;
mod terms;

use asr::{Asr, Options};
use keep::Keeper;
use libpulse_binding::{def::BufferAttr, sample, stream::Direction};
use libpulse_simple_binding::Simple;
use revise::{Lexicon, Piece};
use std::io::{BufRead, Write};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, OnceLock};
use tail::{Tail, FRAME};

/// A key that never comes up must not record for ever.
const MAX_SECONDS: usize = 300;

fn say(kind: &str, id: u64, text: &str) {
    let mut out = std::io::stdout().lock();
    let sent = writeln!(out, "{kind}\t{id}\t{text}").and_then(|()| out.flush());
    if sent.is_err() {
        std::process::exit(0); // the frontend is gone
    }
}

#[derive(Default)]
struct Flags {
    released: AtomicBool,
    cancelled: AtomicBool,
}

struct Session {
    id: u64,
    flags: Arc<Flags>,
    audio: Receiver<Vec<f32>>,
}

fn record(id: u64, flags: &Flags, audio: &Sender<Vec<f32>>) -> Result<(), String> {
    let spec = sample::Spec {
        format: sample::Format::S16le,
        channels: 1,
        rate: 16_000,
    };
    let bytes = (FRAME * 2) as u32;
    let latency = BufferAttr {
        maxlength: u32::MAX,
        tlength: u32::MAX,
        prebuf: u32::MAX,
        minreq: u32::MAX,
        fragsize: bytes,
    };
    let source = Simple::new(
        None,
        "Rime Flow",
        Direction::Record,
        None,
        "speech input",
        &spec,
        None,
        Some(&latency),
    )
    .map_err(|e| e.to_string().unwrap_or_else(|| "no microphone".into()))?;
    let mut buffer = [0u8; FRAME * 2];
    let mut tail = Tail::default();
    for n in 0..MAX_SECONDS * 50 {
        source
            .read(&mut buffer)
            .map_err(|e| e.to_string().unwrap_or_else(|| "recording failed".into()))?;
        if flags.cancelled.load(Relaxed) {
            return Ok(());
        }
        if n == 0 {
            say("recording", id, "");
        }
        let frame: Vec<f32> = buffer
            .as_chunks::<2>()
            .0
            .iter()
            .map(|b| f32::from(i16::from_le_bytes(*b)) / 32768.0)
            .collect();
        tail.push(&frame);
        if audio.send(frame).is_err() || (flags.released.load(Relaxed) && tail.finished()) {
            break;
        }
    }
    Ok(())
}

fn recognize(asr: &Asr, session: &Session, keeper: Option<&Keeper>, lexicon: &Lexicon) {
    let cancelled = || session.flags.cancelled.load(Relaxed);
    let mut utterance = asr.start();
    let mut shown = String::new();
    let mut heard = Vec::new();
    while let Ok(mut samples) = session.audio.recv() {
        if cancelled() {
            return;
        }
        // Catch up in one step when audio piled up, for example while the model was loading.
        samples.extend(session.audio.try_iter().flatten());
        if keeper.is_some() {
            heard.extend_from_slice(&samples);
        }
        if utterance.accept(&samples) {
            let text = utterance.text();
            if text != shown && !cancelled() {
                say("partial", session.id, &text);
                shown = text;
            }
        }
    }
    if let Some(recognized) = utterance.finish(cancelled).filter(|_| !cancelled()) {
        let text = clean::candidate(&recognized);
        // Before the answer goes out, because the user's choice may come back at once. Keep the
        // raw recognition separate so automatic cleanup is not recorded as a user correction.
        if let Some(keeper) = keeper.filter(|_| !recognized.is_empty()) {
            keeper.offer(session.id, heard, &recognized, &text);
        }
        say("final", session.id, &text);
        // Not worth holding the sentence back for.
        let pieces = lexicon.pieces(&text, &asr.terms());
        let pieces: Vec<_> = pieces.iter().map(Piece::to_field).collect();
        say("choices", session.id, &pieces.join("\t"));
    }
}

fn serve(model: PathBuf, options: Options, keeper: Option<Keeper>) {
    let (sessions, queue) = channel::<Session>();
    let keeper = Arc::new(keeper);
    let offers = keeper.clone();
    let lexicon = Arc::new(OnceLock::new());
    if let Some(rime) = options.rime.clone() {
        let slot = lexicon.clone();
        std::thread::spawn(move || {
            let _ = slot.set(Lexicon::load(&rime));
        });
    }
    std::thread::spawn(move || {
        let none = Lexicon::default(); // until the dictionaries are in
        let asr = Asr::load(&model, &options).unwrap_or_else(|reason| {
            say("error", 0, &reason);
            std::process::exit(1)
        });
        say("ready", 0, "");
        queue.iter().for_each(|session| {
            recognize(
                &asr,
                &session,
                offers.as_ref().as_ref(),
                lexicon.get().unwrap_or(&none),
            )
        });
    });
    let mut current: Option<(u64, Arc<Flags>)> = None;
    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { break };
        let mut fields = line.splitn(3, '\t');
        let (Some(verb), Some(Ok(id))) = (fields.next(), fields.next().map(str::parse)) else {
            continue;
        };
        match verb {
            "start" => {
                if let Some((_, old)) = current.take() {
                    old.cancelled.store(true, Relaxed);
                }
                let flags = Arc::new(Flags::default());
                let (samples, audio) = channel();
                current = Some((id, flags.clone()));
                let session = Session {
                    id,
                    flags: flags.clone(),
                    audio,
                };
                if sessions.send(session).is_err() {
                    break;
                }
                std::thread::spawn(move || {
                    if let Err(reason) = record(id, &flags, &samples) {
                        if !flags.cancelled.swap(true, Relaxed) {
                            say("error", id, &reason);
                        }
                    }
                });
            }
            "stop" | "cancel" => {
                if let Some((_, flags)) = current.as_ref().filter(|(now, _)| *now == id) {
                    let flag = if verb == "stop" {
                        &flags.released
                    } else {
                        &flags.cancelled
                    };
                    flag.store(true, Relaxed);
                }
            }
            "accept" | "reject" => {
                if let Some(keeper) = keeper.as_ref() {
                    // A full disk must not take speech input down with it.
                    let _ = keeper.settle(id, verb, fields.next().unwrap_or(""));
                }
            }
            _ => {}
        }
    }
}

/// `--wav`: recognize files without a microphone, releasing the key `--early` ms before the end.
/// Prints the milliseconds spent after the last sample, the wait added by the tail, the text,
/// and its pieces with their replacements.
fn replay(
    model: PathBuf,
    options: &Options,
    files: &[PathBuf],
    early: usize,
) -> Result<(), String> {
    let asr = Asr::load(&model, options)?;
    let lexicon = options
        .rime
        .as_deref()
        .map(Lexicon::load)
        .unwrap_or_default();
    for path in files {
        let wave = sherpa_onnx::Wave::read(&path.to_string_lossy())
            .filter(|w| w.sample_rate() == 16_000)
            .ok_or_else(|| format!("{}: not a 16 kHz wav", path.display()))?;
        let samples = wave.samples();
        let release = samples.len().saturating_sub(early * 16);
        let (mut utterance, mut tail, mut waited) = (asr.start(), Tail::default(), 0);
        for n in 0.. {
            let start = n * FRAME;
            let mut frame = samples.get(start..).unwrap_or(&[]).to_vec();
            frame.resize(FRAME, 0.0); // silence after the recording ends
            tail.push(&frame);
            utterance.accept(&frame);
            if start + FRAME > release {
                waited += 20;
                if tail.finished() {
                    break;
                }
            }
        }
        let clock = std::time::Instant::now();
        let recognized = utterance.finish(|| false).unwrap_or_default();
        let text = clean::candidate(&recognized);
        let spent = clock.elapsed().as_millis();
        let pieces = lexicon.pieces(&text, &asr.terms());
        let pieces: Vec<_> = pieces
            .iter()
            .map(|p| p.to_field().replace('\u{1f}', "/"))
            .collect();
        println!("{spent}\t{waited}\t{text}\t{}", pieces.join("|"));
    }
    Ok(())
}

const USAGE: &str = "rime-flow-voice --model DIR [--rime DIR] [--hotword-score N] \
                     [--threads N] [--keep DIR] [--early MS] [--wav FILE...]";

fn main() {
    let fail = |reason: String| -> ! {
        eprintln!("{reason}\n{USAGE}");
        std::process::exit(2)
    };
    let (mut model, mut files, mut early) = (None, Vec::new(), 0);
    let mut keeper = None;
    let mut options = Options {
        threads: 2,
        rime: None,
        hotword_score: 2.0,
    };
    let mut args = std::env::args().skip(1);
    while let Some(name) = args.next() {
        if name == "--wav" {
            files.extend(args.by_ref().map(PathBuf::from));
            break;
        }
        let Some(value) = args.next() else {
            fail(format!("{name} needs a value"))
        };
        let number = || {
            value
                .parse::<f32>()
                .unwrap_or_else(|_| fail(format!("{name}: not a number")))
        };
        match name.as_str() {
            "--model" => model = Some(PathBuf::from(value)),
            // Optional, like the typed input's list: without it speech still works.
            "--rime" => options.rime = Some(PathBuf::from(value)),
            "--keep" => keeper = Some(Keeper::new(PathBuf::from(value))),
            "--hotword-score" => options.hotword_score = number(),
            "--threads" => options.threads = number() as i32,
            "--early" => early = number() as usize,
            _ => fail(format!("unknown option {name}")),
        }
    }
    let Some(model) = model else {
        fail("--model is required".into())
    };
    if files.is_empty() {
        serve(model, options, keeper);
    } else if let Err(reason) = replay(model, &options, &files, early) {
        fail(reason);
    }
}
