//! Splits words into the model's own pieces, so that hotwords can be handed over ready-made.
//!
//! sherpa-onnx can do this itself, but it looks Chinese characters up without the word-start
//! mark this model uses, drops the whole list over one unknown character, and prints the
//! user's words to stderr when it fails.
use std::collections::{HashMap, HashSet};

const WORD_START: char = '\u{2581}';

pub struct Encoder {
    scores: HashMap<String, f32>,
    known: HashSet<String>,
}

impl Encoder {
    /// `model` is a SentencePiece unigram file, `tokens` the recognizer's `tokens.txt`.
    pub fn new(model: &[u8], tokens: &str) -> Option<Self> {
        Some(Self {
            scores: pieces(model)?,
            known: tokens
                .lines()
                .filter_map(|l| l.rsplit_once(' '))
                .map(|(token, _)| token.to_owned())
                .collect(),
        })
    }

    /// The pieces separated by spaces, or `None` if the model cannot write this word.
    pub fn encode(&self, phrase: &str) -> Option<String> {
        let mut spaced = String::new();
        for c in phrase.chars() {
            if is_han(c) {
                spaced.extend([' ', c, ' ']); // every character is a word of its own
            } else {
                spaced.push(c);
            }
        }
        let words = spaced.split_whitespace().map(|w| self.word(w));
        let pieces = words.collect::<Option<Vec<_>>>()?.concat();
        (!pieces.is_empty()).then(|| pieces.join(" "))
    }

    /// The split with the best total score. `best[i]` covers everything before byte `i`.
    fn word(&self, word: &str) -> Option<Vec<String>> {
        let text = format!("{WORD_START}{word}");
        let mut best: Vec<Option<(f32, usize)>> = vec![None; text.len() + 1];
        best[0] = Some((0.0, 0));
        for end in 1..=text.len() {
            for start in 0..end {
                let (Some((before, _)), Some(piece)) = (best[start], text.get(start..end)) else {
                    continue;
                };
                let Some(score) = self
                    .scores
                    .get(piece)
                    .filter(|_| self.known.contains(piece))
                else {
                    continue;
                };
                if best[end].is_none_or(|(now, _)| before + score > now) {
                    best[end] = Some((before + score, start));
                }
            }
        }
        let (mut pieces, mut end) = (Vec::new(), text.len());
        while end > 0 {
            let start = best[end]?.1;
            pieces.push(text[start..end].to_owned());
            end = start;
        }
        pieces.reverse();
        Some(pieces)
    }
}

pub fn is_han(c: char) -> bool {
    matches!(
        c as u32,
        0x3400..=0x4dbf
            | 0x4e00..=0x9fff
            | 0x20000..=0x2a6df
            | 0x2a700..=0x2ebef
            | 0x2f800..=0x2fa1f
            | 0x30000..=0x323af
    )
}

/// The file is a protobuf: repeated field 1 is a piece, with its text in field 1 and its score
/// in field 2. `None` if it is not what it should be.
fn pieces(mut model: &[u8]) -> Option<HashMap<String, f32>> {
    let mut out = HashMap::new();
    while !model.is_empty() {
        if let (1, Value::Bytes(mut piece)) = field(&mut model)? {
            let (mut text, mut score) = (None, 0.0);
            while !piece.is_empty() {
                match field(&mut piece)? {
                    (1, Value::Bytes(b)) => text = Some(std::str::from_utf8(b).ok()?),
                    (2, Value::Fixed32(b)) => score = f32::from_le_bytes(b),
                    _ => {}
                }
            }
            out.insert(text?.to_owned(), score);
        }
    }
    (!out.is_empty()).then_some(out)
}

enum Value<'a> {
    Bytes(&'a [u8]),
    Fixed32([u8; 4]),
    Other,
}

fn field<'a>(rest: &mut &'a [u8]) -> Option<(u64, Value<'a>)> {
    let tag = varint(rest)?;
    let value = match tag & 7 {
        0 => varint(rest).map(|_| Value::Other)?,
        1 => rest.split_off(..8).map(|_| Value::Other)?,
        2 => {
            let size = usize::try_from(varint(rest)?).ok()?;
            Value::Bytes(rest.split_off(..size)?)
        }
        5 => Value::Fixed32(rest.split_off(..4)?.try_into().ok()?),
        _ => return None,
    };
    Some((tag >> 3, value))
}

fn varint(rest: &mut &[u8]) -> Option<u64> {
    let mut value = 0;
    for shift in (0..64).step_by(7) {
        let byte = *rest.split_off_first()?;
        value |= u64::from(byte & 0x7f) << shift;
        if byte & 0x80 == 0 {
            return Some(value);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_pieces_and_skips_the_rest() {
        // piece {"ab", -1.5, type 2}, an unrelated field 3, piece {"c"}
        let file = [
            &[0x0a, 11, 0x0a, 2, b'a', b'b', 0x15][..],
            &(-1.5f32).to_le_bytes(),
            &[0x18, 2, 0x1a, 1, 0, 0x0a, 3, 0x0a, 1, b'c'],
        ]
        .concat();
        let want = HashMap::from([("ab".to_owned(), -1.5), ("c".to_owned(), 0.0)]);
        assert_eq!(pieces(&file), Some(want));
        assert_eq!(pieces(&file[..9]), None);
        assert_eq!(pieces(b""), None);
    }

    #[test]
    fn splits_like_the_model() {
        let scores = [
            ("▁内", -5.0),
            ("▁", -4.0),
            ("▁a", -4.0),
            ("b", -9.0),
            ("bc", -6.0),
            ("ab", -1.0),
            ("c", -1.0),
            ("▁abc", -1.0),
        ];
        let encoder = Encoder {
            scores: scores.map(|(text, score)| (text.to_owned(), score)).into(),
            known: ["▁内", "▁", "▁a", "b", "bc", "ab", "c"]
                .map(String::from)
                .into(),
        };
        // The best total wins, not the longest first piece; "▁abc" is no token of the recognizer.
        assert_eq!(encoder.encode("内abc").as_deref(), Some("▁内 ▁ ab c"));
        assert_eq!(encoder.encode("内靐"), None);
        assert_eq!(encoder.encode("abx"), None);
        assert_eq!(encoder.encode(" "), None);
    }
}
