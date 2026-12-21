//! Keeps recordings as test material, only when the user asked for it with `--keep`.
//!
//! Each utterance becomes one WAV file and one line in `recordings.tsv`. The last column is for
//! what was really said: filled in if the user corrected the text, empty otherwise. Nothing is written for speech that was cancelled before a
//! result appeared.
use std::fs::{DirBuilder, File, OpenOptions};
use std::io::{self, Write};
#[cfg(unix)]
use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};

const HEADER: &str = "file\tseconds\toutcome\trecognized\tspoken\n";
type Pending = (u64, Vec<f32>, String, String);

pub struct Keeper {
    directory: PathBuf,
    /// The candidate on screen, until the user accepts or rejects it.
    waiting: Mutex<Option<Pending>>,
}

impl Keeper {
    pub fn new(directory: PathBuf) -> Self {
        Self {
            directory,
            waiting: Mutex::default(),
        }
    }

    pub fn offer(&self, id: u64, samples: Vec<f32>, recognized: &str, displayed: &str) {
        *self.waiting.lock().unwrap() =
            Some((id, samples, recognized.to_owned(), displayed.to_owned()));
    }

    pub fn settle(&self, id: u64, outcome: &str, sent: &str) -> io::Result<()> {
        let waiting = self.waiting.lock().unwrap().take();
        let Some((_, samples, recognized, displayed)) =
            waiting.filter(|(offered, ..)| *offered == id)
        else {
            return Ok(());
        };
        let mut directory = DirBuilder::new();
        directory.recursive(true);
        #[cfg(unix)]
        directory.mode(0o700);
        directory.create(&self.directory)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH);
        let name = format!("{}.wav", now.unwrap_or_default().as_millis());
        let mut audio = private(&self.directory.join(&name))?;
        audio.write_all(&wav(&samples))?;
        let mut list = private(&self.directory.join("recordings.tsv"))?;
        // Cleanup changes the displayed candidate, not what the recognizer heard. Only text that
        // differs from that candidate is a user correction and belongs in `spoken`.
        let spoken = if sent == displayed { "" } else { sent };
        let seconds = samples.len() as f32 / 16_000.0;
        let line = format!("{name}\t{seconds:.1}\t{outcome}\t{recognized}\t{spoken}\n");
        let header = if list.metadata()?.len() == 0 {
            HEADER
        } else {
            ""
        };
        list.write_all(format!("{header}{line}").as_bytes())
    }
}

/// Opened for appending, readable by the owner only. On Windows the profile directory's
/// inherited permissions already keep it to the user.
fn private(path: &Path) -> io::Result<File> {
    let mut options = OpenOptions::new();
    options.create(true).append(true);
    #[cfg(unix)]
    options.mode(0o600);
    options.open(path)
}

fn wav(samples: &[f32]) -> Vec<u8> {
    let size = samples.len() as u32 * 2;
    let mut out = Vec::with_capacity(44 + size as usize);
    out.extend(b"RIFF");
    out.extend((36 + size).to_le_bytes());
    out.extend(b"WAVEfmt ");
    out.extend(16u32.to_le_bytes());
    out.extend([1, 0, 1, 0]); // PCM, one channel
    out.extend(16_000u32.to_le_bytes());
    out.extend(32_000u32.to_le_bytes());
    out.extend([2, 0, 16, 0]); // two bytes per sample
    out.extend(b"data");
    out.extend(size.to_le_bytes());
    for sample in samples {
        out.extend(((sample * 32768.0) as i16).to_le_bytes());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_only_the_settled_result() {
        let directory = std::env::temp_dir().join(format!("keep-test-{}", std::process::id()));
        let keeper = Keeper::new(directory.clone());
        keeper.offer(7, vec![0.5, -1.0], "嗯，你好 hi", "你好 hi");
        keeper.settle(6, "accept", "").unwrap();
        assert!(!directory.exists());
        keeper.offer(8, vec![0.5, -1.0], "嗯，你好 hi", "你好 hi");
        keeper.settle(8, "accept", "你好 hi").unwrap();
        keeper.settle(8, "reject", "").unwrap();
        let list = std::fs::read_to_string(directory.join("recordings.tsv")).unwrap();
        let line = list.strip_prefix(HEADER).unwrap();
        let (name, rest) = line.split_once('\t').unwrap();
        assert_eq!(rest, "0.0\taccept\t嗯，你好 hi\t\n");
        let audio = std::fs::read(directory.join(name)).unwrap();
        assert_eq!(audio[40..], [4, 0, 0, 0, 0, 0x40, 0, 0x80]);
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = |p: &Path| p.metadata().unwrap().permissions().mode() & 0o777;
            assert_eq!(
                (mode(&directory), mode(&directory.join(name))),
                (0o700, 0o600)
            );
        }
        std::fs::remove_dir_all(directory).unwrap();
    }
}
