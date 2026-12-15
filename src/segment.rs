//! Split a run of lowercase letters into pinyin chunks and English words.
//!
//! Chinese text is not produced here: the host converts each pinyin chunk with its own
//! translator, so the user's dictionary, grammar model and learning keep applying.
//! English tokens are dictionary words, corrected dictionary words, or unknown words kept
//! as typed. All costs are scaled negative log probabilities, so they compare directly.
use std::collections::{HashMap, HashSet};

const SYLLABLES: &str = "a ai an ang ao ba bai ban bang bao bei ben beng bi bian biao bie bin bing bo bu \
ca cai can cang cao ce cen ceng cha chai chan chang chao che chen cheng chi chong chou chu chua chuai chuan \
chuang chui chun chuo ci cong cou cu cuan cui cun cuo da dai dan dang dao de dei den deng di dia dian diao die \
ding diu dong dou du duan dui dun duo e ei en eng er fa fan fang fei fen feng fo fou fu ga gai gan gang gao ge \
gei gen geng gong gou gu gua guai guan guang gui gun guo ha hai han hang hao he hei hen heng hong hou hu hua \
huai huan huang hui hun huo ji jia jian jiang jiao jie jin jing jiong jiu ju juan jue jun ka kai kan kang kao \
ke kei ken keng kong kou ku kua kuai kuan kuang kui kun kuo la lai lan lang lao le lei leng li lia lian liang \
liao lie lin ling liu lo long lou lu luan lun luo lv lve lue ma mai man mang mao me mei men meng mi mian miao \
mie min ming miu mo mou mu na nai nan nang nao ne nei nen neng ni nian niang niao nie nin ning niu nong nou nu \
nuan nun nuo nv nve nue o ou pa pai pan pang pao pei pen peng pi pian piao pie pin ping po pou pu qi qia qian \
qiang qiao qie qin qing qiong qiu qu quan que qun ran rang rao re ren reng ri rong rou ru rua ruan rui run ruo \
sa sai san sang sao se sen seng sha shai shan shang shao she shei shen sheng shi shou shu shua shuai shuan \
shuang shui shun shuo si song sou su suan sui sun suo ta tai tan tang tao te tei teng ti tian tiao tie ting tong \
tou tu tuan tui tun tuo wa wai wan wang wei wen weng wo wu xi xia xian xiang xiao xie xin xing xiong xiu xu xuan \
xue xun ya yan yang yao ye yi yin ying yo yong you yu yuan yue yun za zai zan zang zao ze zei zen zeng zha zhai \
zhan zhang zhao zhe zhei zhen zheng zhi zhong zhou zhu zhua zhuai zhuan zhuang zhui zhun zhuo zi zong zou zu \
zuan zui zun zuo";

/// Tunable costs; lower is more likely.
#[derive(Clone, Copy, Debug)]
pub struct Params {
    pub zh_scale: f32,
    /// A lone initial used as an abbreviation inside a pinyin chunk.
    pub initial: f32,
    /// A slipped key: a letter that can be neither a syllable nor an initial.
    pub stray: f32,
    pub en_scale: f32,
    /// Extra cost of two-letter words that are not acronyms.
    pub short_word: f32,
    /// Extra cost of English words that are also one pinyin syllable, such as "wan".
    pub syllable_word: f32,
    /// Cost of each change between Chinese and English.
    pub switch: f32,
    /// Cost of a personal term of weight 1; heavier terms cost up to 3 less.
    pub term: f32,
    /// Cost per edit when a typed word is corrected to a dictionary word.
    pub typo: f32,
    /// Only words cheaper than this are correction targets.
    pub correct_max_cost: f32,
    /// Unknown English word kept as typed: base plus scaled letter-sequence cost.
    pub oov_base: f32,
    pub oov_scale: f32,
    /// The mixed reading becomes the first candidate when it beats all-pinyin by this much.
    pub margin: f32,
    /// Above this margin the mixed reading is not offered at all.
    pub secondary: f32,
}

impl Default for Params {
    fn default() -> Self {
        Self {
            zh_scale: 1.0,
            initial: 6.0,
            stray: 10.0,
            en_scale: 1.0,
            short_word: 4.0,
            syllable_word: 2.0,
            switch: 3.0,
            term: 10.0,
            typo: 12.0,
            correct_max_cost: 14.5,
            oov_base: 8.0,
            oov_scale: 1.0,
            margin: 1.0,
            secondary: 4.0,
        }
    }
}

impl Params {
    /// Override fields from "name=value,name=value" (used by the evaluation tools).
    pub fn parse(mut self, spec: &str) -> Option<Self> {
        for kv in spec.split(',').filter(|s| !s.is_empty()) {
            let (k, v) = kv.split_once('=')?;
            let v: f32 = v.parse().ok()?;
            *match k {
                "zh_scale" => &mut self.zh_scale,
                "initial" => &mut self.initial,
                "stray" => &mut self.stray,
                "en_scale" => &mut self.en_scale,
                "short_word" => &mut self.short_word,
                "syllable_word" => &mut self.syllable_word,
                "switch" => &mut self.switch,
                "term" => &mut self.term,
                "typo" => &mut self.typo,
                "correct_max_cost" => &mut self.correct_max_cost,
                "oov_base" => &mut self.oov_base,
                "oov_scale" => &mut self.oov_scale,
                "margin" => &mut self.margin,
                "secondary" => &mut self.secondary,
                _ => return None,
            } = v;
        }
        Some(self)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Piece {
    /// Byte range of a pinyin chunk inside the input.
    Pinyin(usize, usize),
    English(String),
}

#[derive(Debug)]
pub struct Split {
    pub pieces: Vec<Piece>,
    /// Mixed cost minus the best all-pinyin cost; negative means mixed is preferred.
    pub margin: f32,
    /// Cost of the English words and language changes alone.
    pub english: f32,
    pub primary: bool,
    /// Whether any English word differs from what was typed.
    pub corrected: bool,
}

struct Word {
    text: Box<str>,
    cost: f32,
}

pub struct Segmenter {
    syllables: HashSet<&'static str>,
    /// Toneless pinyin keys such as "wo'men" with their negative log probability.
    pinyin: HashMap<Box<str>, f32>,
    words: Vec<Word>,
    /// Lowercase key to index in `words`.
    index: HashMap<Box<str>, u32>,
    keys: Vec<Box<str>>,
    /// Symmetric delete index: hash of a word or of the word minus one letter, word id.
    deletes: Vec<(u64, u32)>,
    /// Letter trigram costs learned from the spelling of `words`, index 0 being the word edge.
    letters: Vec<f32>,
    pub params: Params,
}

/// What produced the token that ends at a DP cell.
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Pinyin,
    Word(u32, bool),
    Raw,
}

#[derive(Clone, Copy)]
struct Cell {
    cost: f32,
    /// The part of `cost` that does not come from pinyin.
    english: f32,
    /// Identifies the English tokens so far; paths that only divide pinyin differently share it.
    sig: u64,
    /// Position, state and rank of the previous cell.
    back: (u8, u8, u8),
    len: u8,
    kind: Kind,
}

/// Keep the `k` cheapest cells with different signatures, sorted by cost.
fn keep(cells: &mut Vec<Cell>, new: Cell, k: usize) {
    if cells.len() == k && new.cost >= cells[k - 1].cost {
        return;
    }
    if let Some(i) = cells.iter().position(|c| c.sig == new.sig) {
        if cells[i].cost <= new.cost {
            return;
        }
        cells.remove(i);
    }
    let at = cells.partition_point(|c| c.cost <= new.cost);
    cells.insert(at, new);
    cells.truncate(k);
}

fn neg_log_probs<'a>(rows: impl IntoIterator<Item = (&'a str, u64)>) -> Vec<(&'a str, f32)> {
    let rows: Vec<_> = rows.into_iter().collect();
    let total: f64 = rows.iter().map(|r| r.1 as f64).sum::<f64>().max(1.0);
    rows.into_iter()
        .map(|(k, n)| (k, -((n as f64 + 1.0) / total).ln() as f32))
        .collect()
}

fn fnv(parts: &[&[u8]]) -> u64 {
    let mut h = 0xcbf29ce484222325u64;
    for b in parts.iter().flat_map(|p| p.iter()) {
        h = (h ^ *b as u64).wrapping_mul(0x100000001b3);
    }
    h
}

/// Hashes of `s` and of every string obtained by deleting one byte of `s`.
fn delete_hashes(s: &[u8], out: &mut Vec<u64>) {
    out.push(fnv(&[s]));
    for i in 0..s.len() {
        out.push(fnv(&[&s[..i], &s[i + 1..]]));
    }
}

/// Optimal string alignment distance (Damerau-Levenshtein with adjacent transpositions).
fn osa(a: &[u8], b: &[u8]) -> usize {
    let (n, m) = (a.len(), b.len());
    let mut d = vec![vec![0usize; m + 1]; n + 1];
    for (i, row) in d.iter_mut().enumerate() {
        row[0] = i;
    }
    for (j, cell) in d[0].iter_mut().enumerate() {
        *cell = j;
    }
    for i in 1..=n {
        for j in 1..=m {
            let sub = d[i - 1][j - 1] + (a[i - 1] != b[j - 1]) as usize;
            d[i][j] = sub.min(d[i - 1][j] + 1).min(d[i][j - 1] + 1);
            if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
                d[i][j] = d[i][j].min(d[i - 2][j - 2] + 1);
            }
        }
    }
    d[n][m]
}

/// Costs of a letter given the two before it, from word types so that rare names count as
/// much as frequent words. Trigram counts back off to bigrams.
fn letter_costs<'a>(words: impl Iterator<Item = &'a str>) -> Vec<f32> {
    let mut tri = vec![0f32; 27 * 27 * 27];
    let mut bi = vec![0f32; 27 * 27];
    for w in words {
        let (mut a, mut b) = (0, 0);
        for c in w.bytes().map(letter).chain([0]) {
            tri[(a * 27 + b) * 27 + c] += 1.0;
            bi[b * 27 + c] += 1.0;
            (a, b) = (b, c);
        }
    }
    let bi_sum: Vec<f32> = bi.chunks(27).map(|r| r.iter().sum()).collect();
    for (ab, row) in tri.chunks_mut(27).enumerate() {
        let (b, sum) = (ab % 27, row.iter().sum::<f32>());
        for (c, cell) in row.iter_mut().enumerate() {
            let backoff = (bi[b * 27 + c] + 0.1) / (bi_sum[b] + 2.7);
            *cell = -((*cell + 5.0 * backoff) / (sum + 5.0)).ln();
        }
    }
    tri
}

fn letter(b: u8) -> usize {
    (b - b'a') as usize + 1
}

impl Segmenter {
    /// `english` rows are (word, count); case variants of one key compete by count and ties
    /// keep lowercase. `pinyin` rows are (toneless key with apostrophes, count).
    pub fn new<'a>(
        english: impl IntoIterator<Item = (&'a str, u64)>,
        pinyin: impl IntoIterator<Item = (&'a str, u64)>,
        params: Params,
    ) -> Self {
        let mut best: HashMap<String, (&'a str, u64, u64)> = HashMap::new();
        for (word, count) in english {
            let e = best
                .entry(word.to_ascii_lowercase())
                .or_insert((word, 0, 0));
            e.2 += count;
            let lower = word.bytes().all(|b| b.is_ascii_lowercase());
            if count > e.1 || (count == e.1 && lower) {
                e.0 = word;
                e.1 = count;
            }
        }
        let mut rows: Vec<(String, &str, u64)> =
            best.into_iter().map(|(k, (t, _, n))| (k, t, n)).collect();
        rows.sort_unstable();
        let costs = neg_log_probs(rows.iter().map(|(_, t, n)| (*t, *n)));
        let mut words = Vec::with_capacity(rows.len());
        let mut index = HashMap::with_capacity(rows.len());
        let mut keys: Vec<Box<str>> = Vec::with_capacity(rows.len());
        let mut deletes = Vec::new();
        let mut hashes = Vec::new();
        for (id, ((key, text, _), (_, cost))) in rows.iter().zip(costs).enumerate() {
            if key.len() >= 4 && cost < params.correct_max_cost {
                hashes.clear();
                delete_hashes(key.as_bytes(), &mut hashes);
                deletes.extend(hashes.iter().map(|&h| (h, id as u32)));
            }
            words.push(Word {
                text: (*text).into(),
                cost,
            });
            index.insert(key.as_str().into(), id as u32);
            keys.push(key.as_str().into());
        }
        let letters = letter_costs(
            keys.iter()
                .map(|k| &**k)
                .filter(|k| k.bytes().all(|b| b.is_ascii_lowercase())),
        );
        deletes.sort_unstable();
        deletes.dedup();
        let pinyin = neg_log_probs(pinyin)
            .into_iter()
            .map(|(k, c)| (k.into(), c))
            .collect();
        Self {
            syllables: SYLLABLES.split(' ').collect(),
            pinyin,
            words,
            index,
            keys,
            deletes,
            letters,
            params,
        }
    }

    /// Reviewed personal names: they set the spelling and are at least as likely as a common
    /// word. They also become correction targets.
    pub fn add_terms<'a>(&mut self, terms: impl IntoIterator<Item = (&'a str, u32)>) {
        let mut hashes = Vec::new();
        for (text, weight) in terms {
            let key = text.to_ascii_lowercase();
            let cost = self.params.term - (weight as f32).ln().min(3.0);
            let id = *self.index.entry(key.as_str().into()).or_insert_with(|| {
                self.keys.push(key.as_str().into());
                self.words.push(Word {
                    text: text.into(),
                    cost,
                });
                self.words.len() as u32 - 1
            });
            let word = &mut self.words[id as usize];
            word.text = text.into();
            word.cost = word.cost.min(cost);
            if key.len() >= 4 {
                hashes.clear();
                delete_hashes(key.as_bytes(), &mut hashes);
                self.deletes.extend(hashes.iter().map(|&h| (h, id)));
            }
        }
        self.deletes.sort_unstable();
        self.deletes.dedup();
    }

    fn is_syllable(&self, s: &str) -> bool {
        self.syllables.contains(s)
    }

    fn word_cost(&self, id: u32, typed_len: usize) -> f32 {
        let w = &self.words[id as usize];
        let p = &self.params;
        let mut cost = p.en_scale * w.cost;
        if typed_len <= 2 && !w.text.bytes().all(|b| b.is_ascii_uppercase()) {
            cost += p.short_word;
        }
        if self.is_syllable(&self.keys[id as usize]) {
            cost += p.syllable_word;
        }
        cost
    }

    /// Dictionary words within edit distance 2 of `s` (1 for short strings), with their cost.
    fn corrections(&self, s: &str, hashes: &mut Vec<u64>, out: &mut Vec<(u32, f32)>) {
        let max = if s.len() >= 7 { 2 } else { 1 };
        hashes.clear();
        delete_hashes(s.as_bytes(), hashes);
        let start = out.len();
        for &h in hashes.iter() {
            let lo = self.deletes.partition_point(|e| e.0 < h);
            for &(eh, id) in &self.deletes[lo..] {
                if eh != h {
                    break;
                }
                if out[start..].iter().any(|c| c.0 == id) {
                    continue;
                }
                let key = &self.keys[id as usize];
                let d = osa(s.as_bytes(), key.as_bytes());
                if d >= 1 && d <= max {
                    out.push((
                        id,
                        self.word_cost(id, s.len()) + self.params.typo * d as f32,
                    ));
                }
            }
        }
    }

    /// Chinese word tokens starting at `i`: (end, cost) for 1 to 4 syllable dictionary keys,
    /// plus a lone initial as an expensive abbreviation.
    fn chinese_tokens(&self, input: &str, i: usize, out: &mut Vec<(usize, f32)>) {
        let p = &self.params;
        let mut stack = vec![(i, String::new(), 0usize)];
        while let Some((pos, key, depth)) = stack.pop() {
            for j in pos + 1..=input.len().min(pos + 6) {
                let syl = &input[pos..j];
                if !self.is_syllable(syl) {
                    continue;
                }
                let mut k = key.clone();
                if depth > 0 {
                    k.push('\'');
                }
                k.push_str(syl);
                if let Some(&c) = self.pinyin.get(k.as_str()) {
                    out.push((j, p.zh_scale * c));
                }
                if depth < 3 {
                    stack.push((j, k, depth + 1));
                }
            }
        }
        let first = &input[i..i + 1];
        if matches!(first, "i" | "u" | "v") {
            out.push((i + 1, p.stray));
        } else if !self.is_syllable(first) {
            out.push((i + 1, p.initial));
            if matches!(input.get(i..i + 2), Some("zh" | "ch" | "sh")) {
                out.push((i + 2, p.initial));
            }
        }
    }

    /// English tokens starting at `i`: exact words, corrected words and unknown words.
    fn english_tokens(
        &self,
        input: &str,
        i: usize,
        hashes: &mut Vec<u64>,
        out: &mut Vec<(usize, f32, Kind)>,
    ) {
        let p = &self.params;
        let n = input.len();
        let mut fixes = Vec::new();
        // "I" is the only one-letter word kept: no pinyin syllable starts with i.
        if input.as_bytes()[i] == b'i' {
            if let Some(&id) = self.index.get("i") {
                out.push((i + 1, self.word_cost(id, 1), Kind::Word(id, false)));
            }
        }
        let (mut a, mut b, mut spelling) = (0, letter(input.as_bytes()[i]), 0.0);
        spelling += self.letters[b];
        for j in i + 2..=n.min(i + 24) {
            let s = &input[i..j];
            let c = letter(input.as_bytes()[j - 1]);
            spelling += self.letters[(a * 27 + b) * 27 + c];
            (a, b) = (b, c);
            if let Some(&id) = self.index.get(s) {
                out.push((j, self.word_cost(id, s.len()), Kind::Word(id, false)));
            } else if s.len() >= 4 {
                fixes.clear();
                self.corrections(s, hashes, &mut fixes);
                if let Some(&(id, c)) = fixes.iter().min_by(|a, b| a.1.total_cmp(&b.1)) {
                    out.push((j, c, Kind::Word(id, true)));
                }
            }
            if s.len() >= 3 {
                let end = self.letters[(a * 27 + b) * 27];
                out.push((j, p.oov_base + p.oov_scale * (spelling + end), Kind::Raw));
            }
        }
    }

    /// Best split that contains English, compared with the best all-pinyin reading.
    pub fn split(&self, input: &str) -> Option<Split> {
        self.splits(input, 1).into_iter().next()
    }

    /// Up to `k` different splits that contain English, best first.
    pub fn splits(&self, input: &str, k: usize) -> Vec<Split> {
        let n = input.len();
        if n == 0 || n > 64 || k == 0 || !input.bytes().all(|b| b.is_ascii_lowercase()) {
            return Vec::new();
        }
        let p = self.params;
        // State per position: [all pinyin so far, pinyin after some English, last token English].
        let mut dp: Vec<[Vec<Cell>; 3]> = vec![Default::default(); n + 1];
        dp[0][0].push(Cell {
            cost: 0.0,
            english: 0.0,
            sig: 0,
            back: (0, 0, 0),
            len: 0,
            kind: Kind::Pinyin,
        });
        let (mut zh, mut en, mut hashes) = (Vec::new(), Vec::new(), Vec::new());
        for i in 0..n {
            if dp[i].iter().all(|c| c.is_empty()) {
                continue;
            }
            zh.clear();
            en.clear();
            self.chinese_tokens(input, i, &mut zh);
            self.english_tokens(input, i, &mut hashes, &mut en);
            let (done, rest) = dp.split_at_mut(i + 1);
            for (state, cells) in done[i].iter().enumerate() {
                for (rank, from) in cells.iter().enumerate() {
                    let back = (i as u8, state as u8, rank as u8);
                    let switch = if state == 2 { p.switch } else { 0.0 };
                    for &(j, step) in &zh {
                        let cell = Cell {
                            cost: from.cost + step + switch,
                            english: from.english + switch,
                            sig: from.sig,
                            back,
                            len: (j - i) as u8,
                            kind: Kind::Pinyin,
                        };
                        keep(&mut rest[j - i - 1][(state > 0) as usize], cell, k);
                    }
                    let switch = if state < 2 && i > 0 { p.switch } else { 0.0 };
                    for &(j, step, kind) in &en {
                        let id = match kind {
                            Kind::Word(id, _) => id,
                            _ => u32::MAX,
                        };
                        let cell = Cell {
                            cost: from.cost + step + switch,
                            english: from.english + step + switch,
                            sig: fnv(&[
                                &from.sig.to_le_bytes(),
                                &[i as u8, j as u8],
                                &id.to_le_bytes(),
                            ]),
                            back,
                            len: (j - i) as u8,
                            kind,
                        };
                        keep(&mut rest[j - i - 1][2], cell, k);
                    }
                }
            }
        }
        let pinyin = dp[n][0].first().map_or(f32::INFINITY, |c| c.cost);
        let mut ends: Vec<(usize, usize, Cell)> = (1..3)
            .flat_map(|st| dp[n][st].iter().enumerate().map(move |(r, c)| (st, r, *c)))
            .filter(|(_, _, c)| c.cost - pinyin < p.secondary)
            .collect();
        ends.sort_by(|a, b| a.2.cost.total_cmp(&b.2.cost));
        ends.truncate(k);
        ends.into_iter()
            .map(|(state, rank, end)| {
                let mut tokens = Vec::new();
                let (mut pos, mut st, mut rank) = (n, state, rank);
                while pos > 0 {
                    let cell = dp[pos][st][rank];
                    tokens.push((pos - cell.len as usize, pos, cell.kind));
                    let back = cell.back;
                    (pos, st, rank) = (back.0 as usize, back.1 as usize, back.2 as usize);
                }
                tokens.reverse();
                let (pieces, corrected) = self.pieces(input, &tokens);
                let margin = end.cost - pinyin;
                Split {
                    pieces,
                    margin,
                    english: end.english,
                    primary: margin < -p.margin,
                    corrected,
                }
            })
            .collect()
    }

    fn pieces(&self, input: &str, tokens: &[(usize, usize, Kind)]) -> (Vec<Piece>, bool) {
        let mut pieces = Vec::new();
        let mut corrected = false;
        for &(a, b, kind) in tokens {
            match kind {
                Kind::Word(id, fixed) => {
                    corrected |= fixed;
                    pieces.push(Piece::English(self.words[id as usize].text.to_string()));
                }
                Kind::Raw => pieces.push(Piece::English(input[a..b].to_string())),
                Kind::Pinyin => {
                    if let Some(Piece::Pinyin(_, end)) = pieces.last_mut() {
                        *end = b;
                    } else {
                        pieces.push(Piece::Pinyin(a, b));
                    }
                }
            }
        }
        (pieces, corrected)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn seg() -> Segmenter {
        let rows = [
            ("check", 5000u64),
            ("test", 8000),
            ("run", 16000),
            ("the", 4_000_000),
            ("Python", 5),
            ("python", 3),
            ("women", 9000),
            ("data", 13000),
            ("configuration", 800),
            ("herd", 500),
            ("I", 600_000),
            ("think", 30_000),
        ];
        let pinyin = [
            ("bang'wo", 50_000u64),
            ("yi'xia", 200_000),
            ("yong", 300_000),
            ("xie", 100_000),
            ("ge", 900_000),
            ("jiao'ben", 20_000),
            ("wo'men", 1_500_000),
            ("qu", 500_000),
            ("chi'fan", 80_000),
            ("zhe'ge", 1_700_000),
            ("you", 1_000_000),
            ("wen'ti", 400_000),
            ("wo", 2_000_000),
            ("chi", 200_000),
            ("fan", 200_000),
            ("zai", 900_000),
        ];
        Segmenter::new(rows, pinyin, Params::default())
    }

    fn english(s: &Split) -> Vec<&str> {
        s.pieces
            .iter()
            .filter_map(|p| {
                if let Piece::English(w) = p {
                    Some(w.as_str())
                } else {
                    None
                }
            })
            .collect()
    }

    #[test]
    fn splits_mixed_and_keeps_pinyin() {
        let s = seg().split("bangwocheckyixia").unwrap();
        assert_eq!(
            s.pieces,
            vec![
                Piece::Pinyin(0, 6),
                Piece::English("check".into()),
                Piece::Pinyin(11, 16)
            ]
        );
        assert!(s.primary);
        assert_eq!(
            english(&seg().split("yongpythonxiegejiaoben").unwrap()),
            ["Python"]
        );
        // `women` is valid pinyin, so the English reading may only be a fallback.
        assert!(!seg().split("womenquchifan").is_some_and(|s| s.primary));
    }

    #[test]
    fn corrects_typos_but_leaves_abbreviations_to_pinyin() {
        let s = seg().split("zhegeconfigrationyouwenti").unwrap();
        assert_eq!(english(&s), ["configuration"]);
        assert!(s.corrected && s.primary);
        // Initials must stay with the host's own pinyin candidates.
        for keys in ["wxjf", "womjf"] {
            assert!(!seg().split(keys).is_some_and(|s| s.primary), "{keys}");
        }
        // The typed "i" must not be swallowed by correcting "ithink" to "think".
        assert_eq!(
            english(&seg().split("ithinkwomen").unwrap())[..2],
            ["I", "think"]
        );
        assert_eq!(osa(b"recieve", b"receive"), 1);
        assert_eq!(osa(b"funciton", b"function"), 1);
    }

    #[test]
    fn personal_terms_generalise_and_set_casing() {
        let mut s = seg();
        s.add_terms([("herdr", 2), ("Qivora", 2)]);
        for (keys, want) in [
            ("wozaiyongherdr", "herdr"),
            ("bangwoqivorayixia", "Qivora"),
            ("zhegeqivroayouwenti", "Qivora"),
        ] {
            assert_eq!(english(&s.split(keys).unwrap()), [want], "{keys}");
        }
        assert!(!s.split("womenquchifan").is_some_and(|s| s.primary));
    }
}
