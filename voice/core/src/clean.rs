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
        if !matches!(filler, '嗯' | '呃' | '啊' | '哎' | '诶') {
            at += 1;
            continue;
        }
        let end = (at + 1..=chars.len())
            .find(|&next| chars.get(next).copied() != Some(filler))
            .unwrap_or(chars.len());
        let repeated = end - at > 1;
        let remove = has_spoken_content(&chars)
            && match filler {
                // Trailing off: `先这样，呃。`
                '呃' if at > 0
                    && SOFT_SEPARATOR.contains(&chars[at - 1])
                    && chars.get(end).is_none_or(|c| SENTENCE_END.contains(c)) =>
                {
                    true
                }
                '嗯' | '呃' => clear_pause(&chars, at, end, repeated),
                // A standalone or repeated "啊" is a filler. An attached `好啊` or an
                // interjection before punctuation is retained because it can carry meaning.
                '啊' => repeated || standalone_a(&chars, at, end),
                '哎' | '诶' => idle_call(&chars, at, end),
                _ => false,
            };
        if !remove && drawn_out(&chars, at, end) {
            removed[at..end].fill(true); // the comma after it still separates two clauses
        }
        if remove {
            removed[at..end].fill(true);
            // A comma that only separates a removed filler should not become a leading or
            // doubled comma. Do not touch sentence-ending punctuation.
            if filler != '啊' || repeated {
                if chars.get(end).is_some_and(|c| SOFT_SEPARATOR.contains(c)) {
                    removed[end] = true;
                } else if chars.get(end).is_none_or(|c| SENTENCE_END.contains(c))
                    && at > 0
                    && SOFT_SEPARATOR.contains(&chars[at - 1])
                {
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
        // Preserve the recognizer's English word boundary after an ASCII comma.
        after_separator = matches!(c, '，' | '、');
    }
    out
}

/// Use the cleaned text when it has content; otherwise keep the recognizer result intact.
pub fn candidate(input: &str) -> String {
    let cleaned = numbers(&text(input));
    if cleaned.is_empty() && !input.is_empty() {
        input.to_owned()
    } else {
        cleaned
    }
}

/// Writes numbers read digit by digit as digits: 二幺六 is 216. `幺` is only said for a one in such
/// numbers, and the recognizer often writes it `夭`. Without it a run stays as it is, because
/// 二三十 or 一二三 may be ordinary words.
fn numbers(input: &str) -> String {
    let digit = |c: char| "零一二三四五六七八九".chars().position(|d| d == c);
    let one = |c: char| matches!(c, '幺' | '夭');
    let mut out = String::with_capacity(input.len());
    let mut rest = input;
    while let Some(first) = rest.chars().next() {
        let spoken = |c: char| digit(c).is_some() || one(c);
        let end = rest.find(|c| spoken(c) != spoken(first));
        let (run, after) = rest.split_at(end.unwrap_or(rest.len()));
        rest = after;
        // 二幺六万 would be neither, so leave it alone.
        let amount = after.starts_with(['十', '百', '千', '万', '亿', '点']);
        if run.chars().any(one) && run.chars().nth(2).is_some() && !amount {
            out.extend(run.chars().map(|c| digit(c).unwrap_or(1).to_string()));
        } else {
            out.push_str(run);
        }
    }
    out
}

/// A pause filler must be separated from the following words. Punctuation immediately after it
/// is intentionally retained: `嗯？` and `嗯。` can be complete answers, not hesitation.
fn clear_pause(chars: &[char], start: usize, end: usize, repeated: bool) -> bool {
    let before = start.checked_sub(1).and_then(|i| chars.get(i)).copied();
    let after = chars.get(end).copied();
    if after.is_some_and(|c| SOFT_SEPARATOR.contains(&c)) {
        // A comma after a single "嗯" is often an answer ("嗯，我知道了"); keep short
        // acknowledgements, but remove a pause before a full clause ("嗯，我想要...").
        if chars[start] == '嗯' && !repeated && short_clause_after(chars, end + 1) {
            return false;
        }
    } else if after.is_some_and(is_punctuation) {
        return false;
    }
    let next_is_separated = after.is_none_or(|c| c.is_whitespace() || SOFT_SEPARATOR.contains(&c));
    let starts_pause = before.is_none_or(|c| {
        c.is_whitespace() || SENTENCE_END.contains(&c) || SOFT_SEPARATOR.contains(&c)
    });
    // The recognizer often writes "呃你觉得" without a separator. "呃" is almost always a
    // hesitation there; only the word "呃逆" keeps it.
    let direct_pause = chars[start] == '呃'
        && starts_pause
        && after.is_some_and(|c| c != '逆' && !c.is_whitespace() && !is_punctuation(c));
    repeated && next_is_separated
        || !repeated
            && starts_pause
            && (after.is_some_and(|c| c.is_whitespace() || SOFT_SEPARATOR.contains(&c))
                || direct_pause)
}

/// A filler said in one breath with the words around it: `我呃觉得`, `就是嗯这个`, `这个东西啊，`.
fn drawn_out(chars: &[char], start: usize, end: usize) -> bool {
    let word = |c: &char| !c.is_whitespace() && !is_punctuation(*c);
    let after = chars.get(end);
    let clause = chars[..start].iter().rev().take_while(|c| word(c)).count();
    let Some(before) = chars[..start].last().filter(|c| word(c)) else {
        return false;
    };
    match chars[start] {
        // 打呃 and 呃逆 are the hiccup.
        '呃' => *before != '打' && after != Some(&'逆'),
        '嗯' => after.is_some_and(|c| word(c) && *c != '哼'),
        // `好啊，` and `是啊，` answer something. After a longer clause it only fills the pause.
        '啊' => {
            clause > 2
                && !matches!(before, '好' | '是' | '对' | '行')
                && after.is_some_and(|c| SOFT_SEPARATOR.contains(c))
        }
        _ => false,
    }
}

/// `哎，` or `诶，` in front of a full clause. `哎呀` and a short exclamation stay.
fn idle_call(chars: &[char], start: usize, end: usize) -> bool {
    let starts = chars[..start]
        .last()
        .is_none_or(|c| c.is_whitespace() || is_punctuation(*c));
    starts
        && chars.get(end).is_some_and(|c| SOFT_SEPARATOR.contains(c))
        && !short_clause_after(chars, end + 1)
}

/// A short clause right after "嗯，" (e.g. "我知道了") can be an answer rather than a pause.
fn short_clause_after(chars: &[char], from: usize) -> bool {
    let mut count = 0;
    let mut at = from;
    while at < chars.len() {
        let c = chars[at];
        if c.is_whitespace() {
            at += 1;
            continue;
        }
        if is_punctuation(c) {
            break;
        }
        count += 1;
        if count > 5 {
            return false;
        }
        at += 1;
    }
    count > 0 && count <= 5
}

fn has_spoken_content(chars: &[char]) -> bool {
    chars
        .iter()
        .any(|c| !c.is_whitespace() && !matches!(c, '嗯' | '呃' | '啊') && !is_punctuation(*c))
}

fn is_punctuation(c: char) -> bool {
    c.is_ascii_punctuation()
        || matches!(
            c,
            '，' | '。' | '、' | '！' | '？' | '；' | '：' | '「' | '」' | '（' | '）'
        )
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

/// Whether the raw result has fewer letters than the last preview: the final decoding step gave
/// up words that had already been shown. Reported in the diagnostic logs as `shrunk`.
pub fn shrunk(preview: &str, recognized: &str) -> bool {
    let count = |s: &str| s.chars().filter(|c| c.is_alphanumeric()).count();
    count(recognized) < count(preview)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn removes_clear_fillers_and_repeated_pauses() {
        assert_eq!(
            text("嗯 你想要这个吧，呃 你觉得呢？"),
            "你想要这个吧，你觉得呢？"
        );
        assert_eq!(
            text("嗯， 我想要这个吧， 呃， 你觉得呢"),
            "我想要这个吧，你觉得呢"
        );
        assert_eq!(
            text("嗯， 我想要这个吧， 呃你觉得呢？"),
            "我想要这个吧，你觉得呢？"
        );
        assert_eq!(text("呃你觉得呢"), "你觉得呢");
        assert_eq!(text("嗯嗯 继续"), "继续");
    }

    #[test]
    fn removes_fillers_said_in_one_breath() {
        for (input, want) in [
            ("我呃觉得可以", "我觉得可以"),
            ("我觉得呃，可以", "我觉得，可以"),
            ("先这样，呃。", "先这样。"),
            ("就是嗯这个方案", "就是这个方案"),
            ("这个东西啊，我觉得不错", "这个东西，我觉得不错"),
            ("哎，你帮我看看这个问题", "你帮我看看这个问题"),
        ] {
            assert_eq!(text(input), want);
        }
        for input in [
            "他打呃了",
            "他一直呃逆",
            "好啊，走吧",
            "说的也是啊，走吧",
            "多大的事啊！",
            "你说啊？",
            "哎呀，忘了带钥匙出门",
            "哎，算了",
        ] {
            assert_eq!(text(input), input);
        }
    }

    #[test]
    fn preserves_english_spacing_after_a_comma() {
        assert_eq!(candidate("The boy, and his dog."), "The boy, and his dog.");
        assert_eq!(
            candidate("Hello, world. 然后， 我知道了"),
            "Hello, world. 然后，我知道了"
        );
    }

    #[test]
    fn keeps_short_acknowledgements_after_a_comma() {
        assert_eq!(text("嗯， 我知道了"), "嗯，我知道了");
        assert_eq!(text("嗯，我知道了"), "嗯，我知道了");
        assert_eq!(text("嗯， 好的，就这样"), "嗯，好的，就这样");
    }

    #[test]
    fn keeps_standalone_answers_and_words_containing_fillers() {
        for input in ["嗯", "嗯？", "嗯。", "嗯！", "嗯，我知道了", "嗯嗯"] {
            assert_eq!(text(input), input);
        }
        for input in ["呃逆", "嗯哼", "嗯我知道了"] {
            assert_eq!(text(input), input);
        }
        assert_eq!(text("嗯 你好"), "你好");
        assert_eq!(text("呃呃 你好"), "你好");
    }

    #[test]
    fn falls_back_to_raw_text_when_cleanup_would_be_empty() {
        assert_eq!(candidate("嗯"), "嗯");
        assert_eq!(candidate("嗯？"), "嗯？");
        assert_eq!(candidate("   "), "   ");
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

    #[test]
    fn writes_numbers_read_digit_by_digit() {
        assert_eq!(candidate("房间是二夭六。"), "房间是216。");
        assert_eq!(candidate("打幺二零，再打幺幺零"), "打120，再打110");
        for input in [
            "二三十个",
            "一二三开始",
            "老幺来了",
            "夭折",
            "二幺六万",
            "五点六",
        ] {
            assert_eq!(candidate(input), input);
        }
    }

    #[test]
    fn notices_words_lost_after_the_preview() {
        assert!(shrunk("Hello world, this is a", "Hello world, this is."));
        assert!(!shrunk("Hello world", "Hello world, this is a test."));
        assert!(!shrunk("你好，", "你好"));
    }
}
