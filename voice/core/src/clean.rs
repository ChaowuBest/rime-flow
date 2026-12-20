//! Conservative cleanup for the final speech candidate.
//!
//! This is deliberately local and deterministic. It removes clear fillers, but does not rewrite
//! ordinary words or the semantic particles `吗`, `呢`, and `吧`. The raw recognizer result stays
//! separate from this display/commit text so cleanup is never recorded as a user's correction.

const SENTENCE_END: &[char] = &['。', '！', '？', '!', '?', '.', ';', '；'];
const SOFT_SEPARATOR: &[char] = &['，', ',', '、'];

pub fn text(input: &str) -> String {
    let chars: Vec<char> = input.chars().collect();
    let mut removed = vec![false; chars.len()];
    let mut at = 0;
    while at < chars.len() {
        let filler = chars[at];
        if !matches!(filler, '嗯' | '呃' | '啊') {
            at += 1;
            continue;
        }
        let end = (at + 1..=chars.len())
            .find(|&next| chars.get(next).copied() != Some(filler))
            .unwrap_or(chars.len());
        let repeated = end - at > 1;
        let remove = match filler {
            '嗯' | '呃' => true,
            // A standalone or repeated "啊" is a filler. An attached `好啊` or an
            // interjection before punctuation is retained because it can carry meaning.
            '啊' => repeated || standalone_a(&chars, at, end),
            _ => false,
        };
        if remove {
            removed[at..end].fill(true);
            // A comma that only separates a removed filler should not become a leading or
            // doubled comma. Do not touch sentence-ending punctuation.
            if filler != '啊' || repeated {
                if chars.get(end).is_some_and(|c| SOFT_SEPARATOR.contains(c)) {
                    removed[end] = true;
                } else if end == chars.len() && at > 0 && SOFT_SEPARATOR.contains(&chars[at - 1]) {
                    removed[at - 1] = true;
                }
            }
        }
        at = end;
    }

    let compact: String = chars
        .into_iter()
        .enumerate()
        .filter_map(|(i, c)| (!removed[i]).then_some(c))
        .collect();
    let normalized = compact.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut out = String::with_capacity(normalized.len());
    let mut after_separator = false;
    for c in normalized.chars() {
        if !(after_separator && c.is_whitespace()) {
            out.push(c);
        }
        after_separator = SOFT_SEPARATOR.contains(&c);
    }
    out
}

fn standalone_a(chars: &[char], start: usize, end: usize) -> bool {
    let before = start.checked_sub(1).and_then(|i| chars.get(i)).copied();
    let after = chars.get(end).copied();
    if after.is_some_and(|c| {
        SENTENCE_END.contains(&c) || SOFT_SEPARATOR.contains(&c) || c.is_ascii_punctuation()
    }) {
        return false;
    }
    let separated = before.is_none_or(char::is_whitespace) && after.is_none_or(char::is_whitespace);
    let sentence_start = before.is_none() || before.is_some_and(|c| SENTENCE_END.contains(&c));
    separated || (sentence_start && after.is_some_and(|c| !c.is_whitespace()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn removes_clear_fillers_and_repeated_pauses() {
        assert_eq!(
            text("嗯，我想要这个吧，呃 你觉得呢？"),
            "我想要这个吧，你觉得呢？"
        );
        assert_eq!(text("嗯嗯，呃呃 我们开始"), "我们开始");
    }

    #[test]
    fn keeps_semantic_particles_and_attached_a() {
        for input in [
            "这个吗",
            "你呢",
            "这样吧",
            "好啊",
            "你说啊？",
            "啊，我明白了",
        ] {
            assert_eq!(text(input), input);
        }
        assert_eq!(text("我 啊 你"), "我 你");
        assert_eq!(text("啊 我们开始"), "我们开始");
    }

    #[test]
    fn does_not_remove_repeated_content_words() {
        assert_eq!(text("这个这个真的好"), "这个这个真的好");
    }
}
