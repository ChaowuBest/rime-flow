//! R3-B layer tracer. Reads tab-separated lines on stdin and prints one JSON line each.
//!
//! usage: r3-typo-diag <data dir> <fixes|trace|splits> [params]
//!   fixes:  `typed`            every window chinese_fixes offers, with the gate it passed
//!   trace:  `typed\tclean[\tgold]` the first stage where the clean reading is lost
//!   splits: `typed\tk`         the splits the host would get (k defaults to 3)
//! Experiment only: nothing is written to disk and no input is kept.
#[allow(dead_code)]
mod segment {
    include!(concat!(env!("OUT_DIR"), "/segment_copy.rs"));

    pub mod diag {
        use super::*;

        pub fn esc(s: &str) -> String {
            s.replace('\\', "\\\\").replace('"', "\\\"")
        }

        pub fn reading(input: &str, s: &Split) -> String {
            (0..s.pieces.len())
                .map(|i| match &s.pieces[i] {
                    Piece::Pinyin(..) => format!("[{}]", s.code(input, i)),
                    Piece::English(w) => w.clone(),
                })
                .collect::<Vec<_>>()
                .join(" ")
        }

        impl Segmenter {
            pub fn flat_cost(&self, flat: &str) -> Option<f32> {
                // Cheapest pinyin key with this spelling, ignoring zh_target_max.
                self.pinyin
                    .iter()
                    .filter(|(k, _)| k.len() >= flat.len() && k.replace('\'', "") == flat)
                    .map(|(_, &c)| c)
                    .min_by(|a, b| a.total_cmp(b))
            }

            pub fn dump_fixes(&self, input: &str) -> String {
                let whole = self.whole_syllables(input);
                let (mut hashes, mut out) = (Vec::new(), Vec::new());
                let mut rows = Vec::new();
                for i in 0..input.len() {
                    out.clear();
                    self.chinese_fixes(input, i, &whole, &mut hashes, &mut out);
                    for &(j, c, id, kind) in &out {
                        let typed = &input[i..j];
                        rows.push(format!(
                            "{{\"i\":{i},\"j\":{j},\"typed\":\"{typed}\",\"code\":\"{}\",\"slip\":\"{:?}\",\"cost\":{c:.2},\"readable\":{},\"typed_key\":{}}}",
                            self.zh_keys[id as usize].0,
                            kind,
                            whole[i] >> j & 1 == 1,
                            self.zh_key(typed).is_some()
                        ));
                    }
                }
                format!("[{}]", rows.join(","))
            }

            /// Why the window typed[a..b] cannot become the target `want`, or "ok".
            pub fn gate(&self, input: &str, a: usize, b: usize, want: &str) -> String {
                let p = &self.params;
                let typed = &input[a..b];
                if !(2..=10).contains(&typed.len()) {
                    return "typed_len".into();
                }
                if self.zh_key(want).is_none() {
                    return if self.flat_cost(want).is_some() {
                        "target_cost".into()
                    } else {
                        "target_missing".into()
                    };
                }
                let Some(kind) = slip(typed.as_bytes(), want.as_bytes()) else {
                    return "not_one_slip".into();
                };
                let whole = self.whole_syllables(input);
                if whole[a] >> b & 1 == 1 {
                    if !p.zh_real.is_finite() {
                        return "readable_off".into();
                    }
                    if self.zh_key(typed).is_some() {
                        return "readable_word".into();
                    }
                }
                if kind == Slip::Missing && b == input.len() && want.starts_with(typed) {
                    return "missing_at_end".into();
                }
                "ok".into()
            }
        }
    }
}

use segment::{diag, Params, Segmenter};
use std::io::{self, BufRead};

fn load(dir: &str, params: Params) -> Segmenter {
    let read = |name: &str| std::fs::read_to_string(format!("{dir}/{name}")).unwrap();
    let (en, py) = (read("english.tsv"), read("pinyin.tsv"));
    let rows = |t: &'static str| -> Vec<(&'static str, u64)> {
        t.lines()
            .map(|l| {
                let (w, n) = l.split_once('\t').unwrap();
                (w, n.parse().unwrap())
            })
            .collect()
    };
    let (en, py): (&'static str, &'static str) = (en.leak(), py.leak());
    Segmenter::new(rows(en), rows(py), params)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let spec = args.get(3).cloned().unwrap_or_default();
    let params = Params::default().parse(&spec).expect("bad params");
    let mut seg = load(&args[1], params);
    let mode = args[2].as_str();
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let f: Vec<&str> = line.split('\t').collect();
        match mode {
            "fixes" => println!("{}", seg.dump_fixes(f[0])),
            "splits" => {
                let k = f.get(1).and_then(|x| x.parse().ok()).unwrap_or(3);
                let all: Vec<String> = seg
                    .splits(f[0], k)
                    .iter()
                    .map(|s| {
                        format!(
                            "{{\"r\":\"{}\",\"m\":{:.2},\"p\":{},\"fix\":{}}}",
                            diag::esc(&diag::reading(f[0], s)),
                            s.margin,
                            s.primary,
                            s.fixes.len()
                        )
                    })
                    .collect();
                println!("[{}]", all.join(","));
            }
            "trace" => {
                let (typed, clean) = (f[0], f[1]);
                let gold = match f.get(2) {
                    Some(g) => g.to_string(),
                    None => seg
                        .split(clean)
                        .filter(|s| s.primary)
                        .map(|s| diag::reading(clean, &s))
                        .unwrap_or(format!("[{clean}]")),
                };
                // The edited region: common prefix and suffix.
                let (t, c) = (typed.as_bytes(), clean.as_bytes());
                let pre = t.iter().zip(c).take_while(|(x, y)| x == y).count();
                let suf = t
                    .iter()
                    .rev()
                    .zip(c.iter().rev())
                    .take_while(|(x, y)| x == y)
                    .count()
                    .min(t.len().min(c.len()) - pre);
                let delta = t.len() as isize - c.len() as isize;
                // Windows of the clean letters that cover the edit and are pinyin keys.
                let mut wins = Vec::new();
                for a in 0..=pre.min(c.len()) {
                    for b2 in (c.len() - suf).max(a + 1)..=c.len().min(a + 12) {
                        let want = &clean[a..b2];
                        if seg.flat_cost(want).is_none() {
                            continue;
                        }
                        let b = (b2 as isize + delta) as usize;
                        if b <= a || b > typed.len() {
                            continue;
                        }
                        let g = seg.gate(typed, a, b, want);
                        wins.push(format!(
                            "{{\"a\":{a},\"b\":{b},\"want\":\"{want}\",\"typed\":\"{}\",\"gate\":\"{g}\"}}",
                            &typed[a..b]
                        ));
                    }
                }
                let normal = seg.params;
                let rank = |seg: &Segmenter, k: usize| {
                    seg.splits(typed, k)
                        .iter()
                        .position(|s| diag::reading(typed, s) == gold)
                        .map_or(-1, |r| r as i64)
                };
                let returned = rank(&seg, 3);
                let top = seg
                    .splits(typed, 1)
                    .first()
                    .map(|s| diag::reading(typed, s))
                    .unwrap_or_default();
                seg.params.margin = -1e9;
                seg.params.secondary = 1e9;
                let dp3 = rank(&seg, 3);
                let relaxed = rank(&seg, 30);
                let gm = seg
                    .splits(typed, 30)
                    .iter()
                    .find(|s| diag::reading(typed, s) == gold)
                    .map_or(f32::NAN, |s| s.margin);
                let fm = seg
                    .splits(typed, 30)
                    .iter()
                    .find(|s| !s.fixes.is_empty())
                    .map_or(f32::NAN, |s| s.margin);
                seg.params = normal;
                println!(
                    "{{\"typed\":\"{typed}\",\"gold\":\"{}\",\"windows\":[{}],\"dp3\":{dp3},\"dp30\":{relaxed},\"gold_margin\":{},\"best_fix_margin\":{},\"returned_rank\":{returned},\"top\":\"{}\"}}",
                    diag::esc(&gold),
                    wins.join(","),
                    if gm.is_nan() { "null".into() } else { format!("{gm:.2}") },
                    if fm.is_nan() { "null".into() } else { format!("{fm:.2}") },
                    diag::esc(&top)
                );
            }
            _ => panic!("mode"),
        }
    }
}
