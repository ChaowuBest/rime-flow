//! A small local log that users can attach to a bug report. Nothing is ever sent anywhere.
//!
//! [`note`] takes fixed names and numbers only, so recognized text, paths, device names and
//! system error messages cannot end up in it. Each line is written at once: the frontend ends
//! this process with a kill, and a crash gives no chance to flush.
use std::fmt::Write as _;
use std::io::Write as _;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

/// At most two files of about this size.
const MAX_BYTES: u64 = 256 * 1024;

static FILE: OnceLock<Option<PathBuf>> = OnceLock::new();

/// `RIME_FLOW_LOG` names another file, or turns the log off when empty.
fn default_file() -> Option<PathBuf> {
    if let Some(path) = std::env::var_os("RIME_FLOW_LOG") {
        return Some(PathBuf::from(path)).filter(|p| !p.as_os_str().is_empty());
    }
    let absolute = |name| {
        std::env::var_os(name)
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
    };
    let state = if cfg!(windows) {
        absolute("LOCALAPPDATA")
    } else {
        absolute("XDG_STATE_HOME").or_else(|| absolute("HOME").map(|h| h.join(".local/state")))
    };
    state.map(|dir| dir.join("rime-flow").join("voice.log"))
}

/// Until this is called, for example in `--wav` runs, nothing is logged.
pub fn start() {
    let _ = FILE.set(default_file());
    std::panic::set_hook(Box::new(|info| {
        // The message may quote what was said. The place in the source cannot.
        if let Some(at) = info.location() {
            let file = Path::new(at.file()).file_name().unwrap_or_default();
            write(&format!(
                "panic file={} line={}",
                file.to_string_lossy(),
                at.line()
            ));
        }
    }));
    write(&format!(
        "start version={} os={} arch={}",
        env!("CARGO_PKG_VERSION"),
        std::env::consts::OS,
        std::env::consts::ARCH
    ));
}

pub fn note(event: &'static str, numbers: &[(&'static str, u64)]) {
    let mut line = String::from(event);
    for (name, value) in numbers {
        let _ = write!(line, " {name}={value}");
    }
    write(&line);
}

fn write(line: &str) {
    if let Some(Some(file)) = FILE.get() {
        let _ = append(file, line, MAX_BYTES); // speech goes on without a log
    }
}

fn append(file: &Path, line: &str, limit: u64) -> std::io::Result<()> {
    if let Some(dir) = file.parent() {
        std::fs::create_dir_all(dir)?;
    }
    if std::fs::metadata(file).is_ok_and(|m| m.len() >= limit) {
        let mut old = file.as_os_str().to_owned();
        old.push(".1");
        std::fs::rename(file, old)?;
    }
    let mut options = std::fs::OpenOptions::new();
    options.create(true).append(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let time = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    let line = format!("{} {} {line}\n", time.as_secs(), std::process::id());
    options.open(file)?.write_all(line.as_bytes())
}

#[cfg(test)]
mod tests {
    use super::append;

    #[test]
    fn keeps_two_bounded_private_files() {
        let dir = std::env::temp_dir().join(format!("rime-flow-diag-{}", std::process::id()));
        let file = dir.join("voice.log");
        for _ in 0..20 {
            append(&file, "final audio_ms=1200", 100).unwrap();
        }
        let mut names: Vec<_> = std::fs::read_dir(&dir)
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        names.sort();
        assert_eq!(names, ["voice.log", "voice.log.1"]);
        assert!(std::fs::metadata(&file).unwrap().len() < 200);
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(&file).unwrap().permissions().mode();
            assert_eq!(mode & 0o777, 0o600);
        }
        std::fs::remove_dir_all(dir).unwrap();
    }
}
