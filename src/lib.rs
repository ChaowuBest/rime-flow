//! Offline bilingual candidate generation for Rime. No persistent user database.
use ime_core::{AppScene, ImeCoreEngine};
use ime_lexicon::{CompiledLexicon, DomainTag, LexiconEntry};
use sha2::{Digest, Sha256};
use std::{fs, io, path::Path};
#[cfg(all(windows, not(test)))]
mod lua;
pub mod segment;

const LEX_HASH: &str = "a227f454b54f5876e3a87c9f4bbbcb5010efdf988355b78043e615d8452650c1";
fn invalid() -> io::Error {
    io::Error::new(
        io::ErrorKind::InvalidData,
        "invalid lexicon or personal terms",
    )
}

pub struct Mixed(ImeCoreEngine);
impl Mixed {
    pub fn load(dir: &Path) -> io::Result<Self> {
        let path = dir.join("merged_lexicon.bin");
        let mut file = fs::File::open(&path)?;
        if file.metadata()?.len() != 68863301 {
            return Err(invalid());
        }
        let mut h = Sha256::new();
        io::copy(&mut file, &mut h)?;
        if format!("{:x}", h.finalize()) != LEX_HASH {
            return Err(invalid());
        }
        let lex = CompiledLexicon::load_mmap(path).map_err(|_| invalid())?;
        let mut engine = ImeCoreEngine::new(lex);
        let user = dir.join("terms.tsv");
        if user.try_exists()? {
            if user.metadata()?.len() > 1024 * 1024 {
                return Err(invalid());
            }
            let contents = fs::read_to_string(user)?;
            for (n, row) in contents.lines().enumerate() {
                if n >= 2000 {
                    return Err(invalid());
                }
                let mut parts = row.split('\t');
                let (Some(word), Some(code), Some(weight), None) =
                    (parts.next(), parts.next(), parts.next(), parts.next())
                else {
                    return Err(invalid());
                };
                let count = weight.parse::<u32>().map_err(|_| invalid())?;
                if !(1..=1000000).contains(&count)
                    || !(3..=24).contains(&code.len())
                    || !code.bytes().all(|b| b.is_ascii_lowercase())
                {
                    return Err(invalid());
                }
                if word.is_ascii() && word.eq_ignore_ascii_case(code) && code.len() >= 4 {
                    // Upstream filters out verbatim lowercase user commits. Add reviewed
                    // technical names directly to the private in-memory English trie.
                    let lex = &mut engine.lexicon;
                    let cost = 10.0 - (count as f32).ln().min(4.0);
                    if let Some(&id) = lex
                        .english_trie
                        .exact_lookup(code)
                        .iter()
                        .find(|&&i| lex.entries[i as usize].text == word)
                    {
                        let entry = &mut lex.entries[id as usize];
                        entry.cost = entry.cost.min(cost);
                    } else {
                        let id = lex.entries.len() as u32;
                        lex.entries.push(LexiconEntry {
                            text: word.into(),
                            pinyin_syllables: vec![],
                            syllable_key: code.into(),
                            flat_key: code.into(),
                            abbrev_key: String::new(),
                            cost,
                            raw_weight: count.into(),
                            is_english: true,
                            domain: DomainTag::Tech,
                            tones: None,
                        });
                        lex.english_trie.insert_with_limit(code, id, false, 0, 24);
                    }
                } else if (2..=4).contains(&word.chars().count()) && word.chars().all(is_han) {
                    // Keep counts bounded and preserve the upstream single-syllable guard.
                    for _ in 0..(2 + count.ilog2().min(2)) {
                        engine.commit_candidate_ex(code, word, None, false);
                    }
                } else {
                    return Err(invalid());
                }
            }
        }
        Ok(Self(engine))
    }
    pub fn query(&self, input: &str) -> Option<String> {
        if !(6..=64).contains(&input.len()) || !input.bytes().all(|b| b.is_ascii_lowercase()) {
            return None;
        }
        let result = self.0.decode(input, AppScene::CodeEditor, "");
        let best = result.candidates.first()?;
        if best.consumed_len != input.len() || !best.text.chars().any(is_han) {
            return None;
        }
        // Raw unmatched ASCII and unfinished prefix suggestions are not evidence of English.
        let mut english = false;
        for s in &best.segment_spans {
            if s.text.is_ascii() {
                let code = input.get(s.start..s.end)?;
                if code.len() < 3
                    || !s.text.eq_ignore_ascii_case(code)
                    || self.0.lexicon.english_trie.exact_lookup(code).is_empty()
                {
                    return None;
                }
                english = true;
            }
        }
        english.then(|| best.text.clone())
    }
}
fn read_counts(text: &str) -> io::Result<Vec<(&str, u64)>> {
    text.lines()
        .map(|line| {
            let (w, n) = line.split_once('\t').ok_or_else(invalid)?;
            Ok((w, n.parse::<u64>().map_err(|_| invalid())?))
        })
        .collect()
}

/// Load `english.tsv` and `pinyin.tsv` (key, count) from `dir` for the route B segmenter.
pub fn load_segmenter(dir: &Path, params: segment::Params) -> io::Result<segment::Segmenter> {
    let english = fs::read_to_string(dir.join("english.tsv"))?;
    let pinyin = fs::read_to_string(dir.join("pinyin.tsv"))?;
    Ok(segment::Segmenter::new(
        read_counts(&english)?,
        read_counts(&pinyin)?,
        params,
    ))
}
fn is_han(c: char) -> bool {
    matches!(c, '\u{4e00}'..='\u{9fff}')
}
