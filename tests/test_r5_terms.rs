//! Round 5: the only segmenter switch kept, `max_len`, is inert at its default and only lets
//! longer inputs through when set.
use rime_mixed_input::segment::{Params, Piece, Segmenter};

const ENGLISH: &[(&str, u64)] = &[
    ("vite", 11),
    ("api", 2000),
    ("API", 2000),
    ("ingres", 3000),
    ("the", 4_000_000),
    ("check", 5000),
    ("csv", 900),
    ("MySQL", 3000),
    ("server", 50),
];
const PINYIN: &[(&str, u64)] = &[
    ("shi'yong", 900_000),
    ("gou'jian", 200_000),
    ("zhi'chi", 800_000),
    ("de", 9_000_000),
    ("re", 300_000),
    ("ti'huan", 100_000),
    ("luo'ding", 20_000),
    ("luo", 300_000),
    ("ding", 300_000),
    ("ni", 3_000_000),
    ("wo", 2_000_000),
    ("ying'gai", 900_000),
    ("bang", 400_000),
    ("wo'men", 900_000),
    ("hen", 2_000_000),
    ("hao", 2_000_000),
    ("chuang'jian", 400_000),
    ("yong'hu", 900_000),
    ("you", 3_000_000),
    ("qi", 900_000),
];

fn seg(spec: &str) -> Segmenter {
    let params = Params::default().parse(spec).expect("params");
    Segmenter::new(ENGLISH.iter().copied(), PINYIN.iter().copied(), params)
}

fn readings(s: &Segmenter, input: &str, k: usize) -> Vec<String> {
    s.splits(input, k)
        .into_iter()
        .map(|sp| {
            sp.pieces
                .iter()
                .map(|p| match p {
                    Piece::Pinyin(a, b) => format!("[{}]", &input[*a..*b]),
                    Piece::English(w) => w.clone(),
                })
                .collect::<Vec<_>>()
                .join(" ")
        })
        .collect()
}

const INPUTS: &[&str] = &[
    "shiyongvitegoujian",
    "zhichihmrderetihuan",
    "luodingreqsni",
    "bwcx",
    "hmrapi",
    "womenhenhaocheck",
];

#[test]
fn defaults_change_nothing() {
    let a = seg("");
    let b = seg("max_len=64");
    for input in INPUTS {
        let x: Vec<_> = a
            .splits(input, 5)
            .into_iter()
            .map(|s| format!("{s:?}"))
            .collect();
        let y: Vec<_> = b
            .splits(input, 5)
            .into_iter()
            .map(|s| format!("{s:?}"))
            .collect();
        assert_eq!(x, y, "{input}");
    }
    assert_eq!(Params::default().max_len, 64.0);
}

#[test]
fn max_len_lets_longer_inputs_through() {
    let input = "womenhenhao".repeat(7); // 77 letters
    assert!(seg("").splits(&input, 3).is_empty());
    let long = format!("{input}check");
    let r = readings(&seg("max_len=120"), &long, 3);
    assert!(r.iter().any(|x| x.ends_with("check")), "{r:?}");
    let boundary = format!("{}check", "a".repeat(115));
    assert!(!seg("max_len=120").splits(&boundary, 3).is_empty());
    // The cap stays at 120 letters whatever the file says.
    assert!(seg("max_len=500").splits(&"wo".repeat(61), 3).is_empty());
    // Inputs within the default cap read the same with a longer one.
    for input in INPUTS {
        assert_eq!(
            readings(&seg(""), input, 5),
            readings(&seg("max_len=120"), input, 5),
            "{input}"
        );
    }
}
