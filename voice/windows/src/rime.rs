//! Showing a session in Rime's own candidate window. `lua/mixed_voice.lua` reads the view this
//! writes when it sees F24 in the input context, and acknowledges a shown view with its id.
//! When no acknowledgement comes, Weasel is not the input method there and the frontend draws
//! its own window instead.
use crate::session::View;
use std::path::{Path, PathBuf};

#[cfg(windows)]
#[path = "../../../src/windows_dpapi.rs"]
mod windows_dpapi;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Op {
    Show,
    Commit,
    Clear,
}

/// The directory both sides agree on, beside the installed programs.
pub fn dir() -> Option<PathBuf> {
    std::env::var_os("LOCALAPPDATA").map(|root| PathBuf::from(root).join("rime-flow").join("voice"))
}

/// The view file for `lua/mixed_voice.lua`. Line breaks inside the text become spaces.
pub fn format(id: u64, op: Op, view: Option<&View>, text: &str) -> String {
    let clean = |s: &str| s.replace(['\r', '\n'], " ");
    let op_name = match op {
        Op::Show => "show",
        Op::Commit => "commit",
        Op::Clear => "clear",
    };
    let (cursor, preedit, candidates) = match view {
        // Weasel always highlights a row. Mark the deletion in the sentence, but keep
        // the options in place: the same number keys still restore the same words.
        Some(view) if view.cursor.is_none() && !view.candidates.is_empty() => (
            -1,
            view.aux.replace("〔〕", "〔已删〕"),
            view.candidates.as_slice(),
        ),
        Some(view) => {
            let cursor = view.cursor.map_or(-1, |c| c as i64);
            // The sentence with the current word marked, or else the highlighted candidate.
            let preedit = if view.aux.is_empty() {
                view.cursor
                    .and_then(|c| view.candidates.get(c))
                    .cloned()
                    .unwrap_or_default()
            } else {
                view.aux.clone()
            };
            (cursor, preedit, view.candidates.as_slice())
        }
        None => (-1, text.to_owned(), &[][..]),
    };
    let mut out = format!(
        "rime-flow-voice 1\n{id}\n{op_name}\n{cursor}\n{}\n",
        clean(&preedit)
    );
    for candidate in candidates {
        out.push_str(&clean(candidate));
        out.push('\n');
    }
    out.push_str("end\n");
    out
}

/// Replaces the view in one step, so the reader never sees half of it.
#[cfg(windows)]
pub fn write(dir: &Path, contents: &str) -> std::io::Result<()> {
    std::fs::create_dir_all(dir)?;
    let temporary = dir.join("view.tmp");
    let encrypted = windows_dpapi::protect(contents.as_bytes(), b"rime-flow-voice/view/v1")?;
    std::fs::write(&temporary, encrypted)?;
    let target = dir.join("view");
    let mut last = Ok(());
    // Rime may have the old view open for a moment.
    for _ in 0..20 {
        last = std::fs::rename(&temporary, &target);
        if last.is_ok() {
            break;
        }
        std::thread::sleep(std::time::Duration::from_millis(1));
    }
    let _ = std::fs::remove_file(temporary);
    last
}

pub fn acknowledged(dir: &Path, id: u64) -> bool {
    std::fs::read_to_string(dir.join("ack")).is_ok_and(|ack| ack.trim() == id.to_string())
}

/// Discard stale acknowledgements and any plaintext views left by an older frontend.
pub fn forget(dir: &Path) {
    for name in ["ack", "view", "view.tmp"] {
        let _ = std::fs::remove_file(dir.join(name));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(windows)]
    #[test]
    fn exchange_replaces_legacy_files_without_writing_plaintext() {
        let dir = std::env::temp_dir().join(format!("rfv-view-{}", std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        for name in ["view", "view.tmp", "ack"] {
            std::fs::write(dir.join(name), "old").unwrap();
        }
        forget(&dir);
        assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 0);
        let candidate = "synthetic private candidate";
        let view = View {
            candidates: vec![candidate.into()],
            cursor: Some(0),
            ..View::default()
        };
        let text = format(7, Op::Show, Some(&view), "");
        write(&dir, &text).unwrap();
        let blob = std::fs::read(dir.join("view")).unwrap();
        assert!(!blob.starts_with(b"rime-flow-voice 1"));
        assert!(!blob
            .windows(candidate.len())
            .any(|w| w == candidate.as_bytes()));
        assert_eq!(
            windows_dpapi::unprotect(&blob, b"rime-flow-voice/view/v1").unwrap(),
            text.as_bytes()
        );
        assert!(!dir.join("view.tmp").exists());
        forget(&dir);
        std::fs::remove_dir(dir).unwrap();
    }

    #[test]
    fn whole_sentence_shows_as_the_input_and_one_candidate() {
        let view = View {
            candidates: vec!["帮我 check 一下".into()],
            cursor: Some(0),
            ..View::default()
        };
        assert_eq!(
            format(3, Op::Show, Some(&view), ""),
            "rime-flow-voice 1\n3\nshow\n0\n帮我 check 一下\n帮我 check 一下\nend\n"
        );
    }

    #[test]
    fn a_word_in_focus_shows_the_marked_sentence_over_its_replacements() {
        let view = View {
            aux: "帮我〔check〕一下".into(),
            candidates: vec!["check".into(), "Check".into()],
            cursor: Some(1),
        };
        assert_eq!(
            format(4, Op::Show, Some(&view), ""),
            "rime-flow-voice 1\n4\nshow\n1\n帮我〔check〕一下\ncheck\nCheck\nend\n"
        );
    }

    #[test]
    fn a_dropped_word_keeps_the_numbered_choices() {
        let view = View {
            aux: "并且〔〕".into(),
            candidates: vec!["好像".into(), "好想".into()],
            cursor: None,
        };
        assert_eq!(
            format(6, Op::Show, Some(&view), ""),
            "rime-flow-voice 1\n6\nshow\n-1\n并且〔已删〕\n好像\n好想\nend\n"
        );
    }

    #[test]
    fn commit_carries_the_text_and_clear_nothing() {
        assert_eq!(
            format(7, Op::Clear, None, ""),
            "rime-flow-voice 1\n7\nclear\n-1\n\nend\n"
        );
        assert_eq!(
            format(5, Op::Commit, None, "一行\n两行"),
            "rime-flow-voice 1\n5\ncommit\n-1\n一行 两行\nend\n"
        );
    }
}
