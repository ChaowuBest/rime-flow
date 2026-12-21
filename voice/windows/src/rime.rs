//! Showing a session in Rime's own candidate window. `lua/mixed_voice.lua` reads the view this
//! writes when it sees F24 in the input context, and acknowledges a shown view with its id.
//! When no acknowledgement comes, Weasel is not the input method there and the frontend draws
//! its own window instead.
use crate::session::View;
use std::path::{Path, PathBuf};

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

/// Shown in place of a dropped word's replacements: Rime always highlights a candidate, so the
/// unhighlighted list the other frontends show would look as if Backspace did nothing.
const DROPPED: &str = "（已删，退格恢复）";

/// The view file for `lua/mixed_voice.lua`. Line breaks inside the text become spaces.
pub fn format(id: u64, op: Op, view: Option<&View>, text: &str) -> String {
    let clean = |s: &str| s.replace(['\r', '\n'], " ");
    let op_name = match op {
        Op::Show => "show",
        Op::Commit => "commit",
        Op::Clear => "clear",
    };
    let dropped = [DROPPED.to_owned()];
    let (cursor, preedit, candidates) = match view {
        Some(view) if view.cursor.is_none() && !view.candidates.is_empty() => {
            (0, view.aux.replace("〔〕", "〔已删〕"), &dropped[..])
        }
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
pub fn write(dir: &Path, contents: &str) -> std::io::Result<()> {
    std::fs::create_dir_all(dir)?;
    let temporary = dir.join("view.tmp");
    std::fs::write(&temporary, contents)?;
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
    last
}

pub fn acknowledged(dir: &Path, id: u64) -> bool {
    std::fs::read_to_string(dir.join("ack")).is_ok_and(|ack| ack.trim() == id.to_string())
}

/// A stale acknowledgement from an earlier run could match a new session number.
pub fn forget(dir: &Path) {
    let _ = std::fs::remove_file(dir.join("ack"));
}

#[cfg(test)]
mod tests {
    use super::*;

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
            ..View::default()
        };
        assert_eq!(
            format(4, Op::Show, Some(&view), ""),
            "rime-flow-voice 1\n4\nshow\n1\n帮我〔check〕一下\ncheck\nCheck\nend\n"
        );
    }

    #[test]
    fn a_dropped_word_says_so_instead_of_highlighting_a_replacement() {
        let view = View {
            aux: "并且〔〕".into(),
            candidates: vec!["好像".into(), "好想".into()],
            cursor: None,
            ..View::default()
        };
        assert_eq!(
            format(6, Op::Show, Some(&view), ""),
            format!("rime-flow-voice 1\n6\nshow\n0\n并且〔已删〕\n{DROPPED}\nend\n")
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
