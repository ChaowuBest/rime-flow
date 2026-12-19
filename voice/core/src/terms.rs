//! Reads the `terms.tsv` that typed input already uses (word, reading, weight).

use crate::bpe::is_han;

/// Same limits as the Lua side: a broken or oversized list is ignored as a whole.
const MAX_BYTES: usize = 1 << 20;
const MAX_LINES: usize = 2000;

pub fn words(tsv: &[u8]) -> Vec<String> {
    let Ok(text) = std::str::from_utf8(tsv) else {
        return Vec::new();
    };
    let lines = || text.lines().filter(|l| !l.trim().is_empty());
    if tsv.len() > MAX_BYTES || lines().count() > MAX_LINES {
        return Vec::new();
    }
    let mut words: Vec<&str> = lines()
        .filter_map(|l| l.split('\t').next())
        .map(str::trim)
        .filter(|w| usable(w))
        .collect();
    words.sort_unstable();
    words.dedup();
    words.into_iter().map(String::from).collect()
}

/// `:`, `#` and `@` carry scores and labels in sherpa-onnx's hotword syntax. Very short words
/// would pull ordinary speech towards them.
fn usable(word: &str) -> bool {
    let long_enough = if word.chars().any(is_han) { 2 } else { 3 };
    word.chars().count() >= long_enough
        && word
            .chars()
            .all(|c| is_han(c) || c.is_ascii_alphanumeric() || c == ' ')
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_words_and_drops_readings() {
        let got = words("Kubernetes\tkubernetes\t5\n万象\twan xiang\t9\n\nKubernetes\n".as_bytes());
        assert_eq!(got, ["Kubernetes", "万象"]);
    }

    #[test]
    fn drops_what_the_hotword_syntax_would_misread() {
        assert!(words("a:b\tx\n#tag\n@at\nC++\nGo\n我\n".as_bytes()).is_empty());
    }

    #[test]
    fn ignores_broken_lists() {
        assert!(words(b"\xff\xfe").is_empty());
        assert!(words("word\n".repeat(2001).as_bytes()).is_empty());
    }
}
