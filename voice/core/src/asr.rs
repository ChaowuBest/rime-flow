//! Streaming recognition. Nothing here writes audio or text anywhere.
use crate::bpe::Encoder;
use crate::terms;
use sherpa_onnx::{OnlineRecognizer, OnlineRecognizerConfig, OnlineStream};
use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::SystemTime;

const RATE: i32 = 16_000;
/// The 480 ms model only emits its last words once this much audio follows them. This is
/// computed at once, not waited for. With 0.5 s the end of the sentence goes missing.
const PAD_SAMPLES: usize = 19_200;

pub struct Asr {
    recognizer: OnlineRecognizer,
    words: Option<Mutex<Words>>,
}

pub struct Options {
    pub threads: i32,
    /// A Rime user directory: its word lists help recognition and [`crate::revise`].
    pub rime: Option<PathBuf>,
    pub hotword_score: f32,
}

impl Asr {
    pub fn load(model: &Path, options: &Options) -> Result<Self, String> {
        let file = |prefix: &str, suffix: &str| -> Result<String, String> {
            let entries = std::fs::read_dir(model)
                .map_err(|e| format!("cannot read model directory {}: {e}", model.display()))?;
            entries
                .flatten()
                .map(|e| e.file_name().to_string_lossy().into_owned())
                .filter(|n| n.starts_with(prefix) && n.ends_with(suffix))
                .min()
                .map(|n| model.join(n).to_string_lossy().into_owned())
                .ok_or_else(|| format!("no {prefix}*{suffix} in {}", model.display()))
        };
        let mut config = OnlineRecognizerConfig::default();
        config.model_config.transducer.encoder = Some(file("encoder", ".onnx")?);
        config.model_config.transducer.decoder = Some(file("decoder", ".onnx")?);
        config.model_config.transducer.joiner = Some(file("joiner", ".onnx")?);
        config.model_config.tokens = Some(file("tokens", ".txt")?);
        config.model_config.num_threads = options.threads;
        config.decoding_method = Some("greedy_search".into());
        // Optional: with a model that has no piece file, speech works without the list.
        let words = options.rime.as_ref().and_then(|rime| {
            let sources = vec![
                WordSource {
                    path: rime.join("mixed-input/terms.tsv"),
                    bird_dictionary: false,
                },
                WordSource {
                    path: rime.join("mixed_birds.dict.yaml"),
                    bird_dictionary: true,
                },
            ];
            let model = std::fs::read(file("bpe", ".model").ok()?).ok()?;
            let tokens = std::fs::read_to_string(config.model_config.tokens.as_deref()?).ok()?;
            let encoder = Encoder::new(&model, &tokens)?;
            Some(Mutex::new(Words {
                sources,
                encoder,
                read_at: Vec::new(),
                list: Vec::new(),
                ready: String::new(),
            }))
        });
        if words.is_some() {
            config.model_config.modeling_unit = Some("cjkchar".into()); // unused: already split
            config.decoding_method = Some("modified_beam_search".into());
            config.max_active_paths = 4;
            config.hotwords_score = options.hotword_score;
        }
        let recognizer = OnlineRecognizer::create(&config).ok_or("the model did not load")?;
        let asr = Self { recognizer, words };
        // The first decode allocates. Pay for it now, not in the user's first sentence.
        let mut warm = asr.start();
        warm.accept(&[0.0; RATE as usize]);
        warm.finish(|| false);
        Ok(asr)
    }

    pub fn start(&self) -> Utterance<'_> {
        let mut words = self.words.as_ref().map(|w| w.lock().unwrap());
        let stream = match words.as_mut().map(|w| w.current()) {
            Some(list) if !list.is_empty() => self.recognizer.create_stream_with_hotwords(list),
            _ => self.recognizer.create_stream(),
        };
        Utterance { asr: self, stream }
    }
}

impl Asr {
    /// The word list as of the last [`Asr::start`].
    pub fn terms(&self) -> Vec<String> {
        let words = self.words.as_ref().map(|w| w.lock().unwrap());
        words.map_or_else(Vec::new, |w| w.list.clone())
    }
}

struct WordSource {
    path: PathBuf,
    bird_dictionary: bool,
}

/// The user's word lists, read again whenever a file has changed.
struct Words {
    sources: Vec<WordSource>,
    encoder: Encoder,
    read_at: Vec<Option<SystemTime>>,
    list: Vec<String>,
    ready: String,
}

impl Words {
    fn current(&mut self) -> &str {
        let changed: Vec<_> = self
            .sources
            .iter()
            .map(|src| std::fs::metadata(&src.path).and_then(|m| m.modified()).ok())
            .collect();
        if changed != self.read_at || self.list.is_empty() {
            let mut list = Vec::new();
            for (src, stamp) in self.sources.iter().zip(changed.iter().copied()) {
                if stamp.is_none() {
                    continue;
                }
                let mut words = std::fs::read(&src.path).map_or_else(
                    |_| Vec::new(),
                    |t| {
                        if src.bird_dictionary {
                            terms::dictionary_words(&t)
                        } else {
                            terms::words(&t)
                        }
                    },
                );
                list.append(&mut words);
            }
            // The user's spelling of a word wins over the common one.
            let own: HashSet<String> = list.iter().map(|w| w.to_lowercase()).collect();
            list.extend(terms::common().filter(|w| !own.contains(&w.to_lowercase())));
            list.sort_unstable();
            list.dedup();
            self.list = list;
            let split: Vec<_> = self
                .list
                .iter()
                // Keep the original terms for revision. Sherpa's slash is a phrase separator, so
                // `path/to` is sent as the equivalent spoken phrase `path to`.
                .filter_map(|w| terms::hotword_text(w))
                .flat_map(|w| terms::spellings(&w))
                .filter_map(|w| self.encoder.encode(&w))
                // A lone word mark in front would raise the score of every new word.
                .filter(|pieces| !pieces.starts_with("\u{2581} "))
                .collect();
            self.ready = split.join("/"); // the separator this call of the library expects
            self.read_at = changed;
        }
        &self.ready
    }
}

pub struct Utterance<'a> {
    asr: &'a Asr,
    stream: OnlineStream,
}

impl Utterance<'_> {
    pub fn accept(&mut self, samples: &[f32]) -> bool {
        self.stream.accept_waveform(RATE, samples);
        let mut decoded = false;
        while self.asr.recognizer.is_ready(&self.stream) {
            self.asr.recognizer.decode(&self.stream);
            decoded = true;
        }
        decoded
    }

    pub fn text(&self) -> String {
        let text = self.asr.recognizer.get_result(&self.stream);
        let text = text.map(|r| r.text).unwrap_or_default();
        // The protocol is one line per message with tab-separated fields.
        text.split_whitespace().collect::<Vec<_>>().join(" ")
    }

    /// `None` when cancelled part-way.
    pub fn finish(self, cancelled: impl Fn() -> bool) -> Option<String> {
        self.stream.accept_waveform(RATE, &[0.0; PAD_SAMPLES]);
        self.stream.input_finished();
        while self.asr.recognizer.is_ready(&self.stream) {
            if cancelled() {
                return None;
            }
            self.asr.recognizer.decode(&self.stream);
        }
        Some(self.text())
    }
}
