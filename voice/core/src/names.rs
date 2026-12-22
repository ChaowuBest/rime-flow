//! Writes names the way they are spelled, whatever pieces the recognizer heard them in:
//! `C P U` becomes `CPU`, `git hub` becomes `GitHub`.
//!
//! Only an exact match (ignoring spaces, case and punctuation) is rewritten, so this can fix the
//! spelling of a name but never guess one. Guesses are offered by [`crate::revise`] instead.

use std::collections::HashMap;
use std::sync::OnceLock;

const LIST: &str = include_str!("../../../data/tech_names.txt");
/// Longest name in recognized words; a spelled-out abbreviation counts one word per letter.
const MAX_WORDS: usize = 8;

/// Built-in names by their squeezed form.
fn builtin() -> &'static HashMap<String, &'static str> {
    static NAMES: OnceLock<HashMap<String, &'static str>> = OnceLock::new();
    NAMES.get_or_init(|| {
        let mut names = HashMap::new();
        for line in LIST
            .lines()
            .filter(|l| !l.is_empty() && !l.starts_with('#'))
        {
            let name = line.split('\t').next().unwrap_or_default();
            for form in line.split('\t') {
                names.insert(squeeze(form), name);
            }
        }
        names
    })
}

fn squeeze(text: &str) -> String {
    text.chars()
        .filter(|c| c.is_alphanumeric())
        .flat_map(char::to_lowercase)
        .collect()
}

/// `terms` is the user's own list and wins over the built-in one. Only its entries with a capital
/// letter say something about spelling; the others are left to the recognizer.
pub fn write(text: &str, terms: &[String]) -> String {
    let own: HashMap<String, &str> = terms
        .iter()
        .filter(|t| t.is_ascii() && t.contains(|c: char| c.is_ascii_uppercase()))
        .map(|t| (squeeze(t), t.as_str()))
        .filter(|(plain, _)| plain.len() >= 2)
        .collect();
    let find = |words: &[&str]| {
        let heard = words.concat();
        let plain = squeeze(&heard);
        let name = own
            .get(&plain)
            .copied()
            .or_else(|| builtin().get(&plain).copied())?;
        // "led" is not LED: an abbreviation is heard in capitals or letter by letter
        let abbreviation = !name.contains(|c: char| c.is_lowercase());
        let spelled = words.len() > 1 && words.iter().all(|w| w.len() == 1);
        (!abbreviation || spelled || !heard.contains(|c: char| c.is_ascii_lowercase()))
            .then_some(name)
    };

    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(start) = rest.find(|c: char| c.is_ascii_alphanumeric()) {
        out.push_str(&rest[..start]);
        rest = &rest[start..];
        let end = rest.find(|c| !in_run(c)).unwrap_or(rest.len());
        // a full stop or a space after the last word belongs to the sentence
        let end = rest[..end].trim_end_matches(|c: char| !in_word(c)).len();
        rewrite(&rest[..end], &find, &mut out);
        rest = &rest[end..];
    }
    out.push_str(rest);
    out
}

fn in_word(c: char) -> bool {
    c.is_ascii_alphanumeric() || "'+#_&".contains(c)
}

fn in_run(c: char) -> bool {
    in_word(c) || " -./".contains(c)
}

fn rewrite<'a>(run: &str, find: &impl Fn(&[&str]) -> Option<&'a str>, out: &mut String) {
    let words: Vec<&str> = run.split(' ').collect();
    let known = |at: usize| {
        (1..=MAX_WORDS.min(words.len() - at))
            .rev()
            .find_map(|n| find(&words[at..at + n]).map(|name| (n, name)))
    };
    let letter = |at: usize| words[at].len() == 1 && words[at].as_bytes()[0].is_ascii_uppercase();
    let mut at = 0;
    while at < words.len() {
        if at > 0 {
            out.push(' ');
        }
        let end = (at..words.len())
            .find(|&i| !letter(i))
            .unwrap_or(words.len())
            .max(at + 1);
        // Letters that are names from first to last: "C P U G P U", or "V S Code".
        let mut names = Vec::new();
        let mut next = at;
        while next < end {
            let Some((n, name)) = known(next) else { break };
            names.push(name);
            next += n;
        }
        if next >= end {
            out.push_str(&names.join(" "));
            at = next;
            continue;
        }
        // Other single capitals are still most likely one abbreviation, unless they count up
        // like the options "A B C".
        let counting = words[at..end]
            .windows(2)
            .all(|w| w[0].as_bytes()[0] + 1 == w[1].as_bytes()[0]);
        out.push_str(&words[at..end].join(if counting { " " } else { "" }));
        at = end;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plain(text: &str) -> String {
        write(text, &[])
    }

    #[test]
    fn writes_known_names_the_usual_way() {
        for (heard, expected) in [
            ("我在说 C P U 的时候", "我在说 CPU 的时候"),
            ("C P U G P U 都很热。", "CPU GPU 都很热。"),
            ("用 git hub 和 py torch", "用 GitHub 和 PyTorch"),
            ("GITHUB actions 挂了", "GitHub Actions 挂了"),
            ("open ai 的 chat gpt", "OpenAI 的 ChatGPT"),
            ("node js, vs code.", "Node.js, VS Code."),
            ("i phone 和 mac book pro", "iPhone 和 MacBook Pro"),
            ("P C I E 接口", "PCIe 接口"),
            ("启用 v a d，再导出 g g u f", "启用 VAD，再导出 GGUF"),
            ("检查 A B I F F I 和 L S P R P C", "检查 ABI FFI 和 LSP RPC"),
            ("配置 v l a n 和 c i d r", "配置 VLAN 和 CIDR"),
            ("y y d s，x s w l！", "YYDS，XSWL！"),
        ] {
            assert_eq!(plain(heard), expected);
        }
    }

    #[test]
    fn joins_unknown_abbreviations_but_not_options() {
        assert_eq!(plain("这个 S W E P 项目"), "这个 SWEP 项目");
        assert_eq!(plain("S C R I P T 文件"), "SCRIPT 文件"); // not "SCR IP T"
        assert_eq!(plain("选 A B C 都行"), "选 A B C 都行");
        assert_eq!(plain("X Y Z 三个轴"), "X Y Z 三个轴");
        assert_eq!(plain("plan B 不行"), "plan B 不行");
    }

    #[test]
    fn leaves_ordinary_text_alone() {
        for text in [
            "",
            "今天天气不错。",
            "he led the raid, I think.",
            "I'm not sure, it's a rag",
            "用 C++ 和 C# 写",
            "3.14 和 10-20",
            "安卓原生的 material science",
            "go home and read a word",
            "Abi wrote a script for the server.",
            " 前后有空格 a ",
        ] {
            assert_eq!(plain(text), text);
        }
    }

    #[test]
    fn personal_spelling_wins() {
        let terms = [
            "Github".to_owned(),
            "Foo Bar".to_owned(),
            "herdr".to_owned(),
            "Gguf".to_owned(),
        ];
        assert_eq!(
            write("git hub foobar HERDR G G U F", &terms),
            "Github Foo Bar HERDR Gguf"
        );
    }

    #[test]
    fn the_list_is_clean() {
        let lines = || {
            LIST.lines()
                .filter(|l| !l.is_empty() && !l.starts_with('#'))
        };
        let forms: Vec<_> = lines().flat_map(|l| l.split('\t')).map(squeeze).collect();
        assert!(
            forms.iter().all(|f| f.len() >= 2),
            "a name needs two letters"
        );
        assert_eq!(
            forms.len(),
            builtin().len(),
            "the same name is listed twice"
        );
        assert!(lines().all(|l| l.trim() == l && l.split(' ').count() <= MAX_WORDS));
    }
}
