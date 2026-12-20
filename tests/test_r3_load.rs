//! A broken optional terms.tsv must not switch off the base mixed input (round 3).
use rime_mixed_input::{
    load_host_segmenter, load_segmenter,
    segment::{Params, Piece, Segmenter},
};
use std::{
    fs,
    path::{Path, PathBuf},
    sync::atomic::{AtomicU32, Ordering},
};

/// A fresh directory under the system temp folder, removed on drop.
struct Dir(PathBuf);
impl Dir {
    fn new() -> Self {
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::Relaxed);
        let p = std::env::temp_dir().join(format!("r3-load-{}-{n}", std::process::id()));
        fs::create_dir(&p).unwrap();
        Self(p)
    }
    fn path(&self) -> &Path {
        &self.0
    }
}
impl Drop for Dir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

const GOOD: &str = "herdr\therdr\t2\n";

fn base(dir: &Path) {
    fs::write(
        dir.join("english.tsv"),
        "check\t5000\ntest\t8000\nherd\t500\nthe\t4000000\n",
    )
    .unwrap();
    fs::write(
        dir.join("pinyin.tsv"),
        "bang'wo\t50000\nyi'xia\t200000\nyong\t300000\nwo\t2000000\nzai\t900000\nni'hao\t900000\n",
    )
    .unwrap();
}

fn with_terms(terms: Option<&[u8]>) -> Dir {
    let dir = Dir::new();
    base(dir.path());
    if let Some(t) = terms {
        fs::write(dir.path().join("terms.tsv"), t).unwrap();
    }
    dir
}

fn english(seg: &Segmenter, keys: &str) -> Vec<String> {
    seg.split(keys)
        .map(|s| {
            s.pieces
                .into_iter()
                .filter_map(|p| match p {
                    Piece::English(w) => Some(w),
                    Piece::Pinyin(..) => None,
                })
                .collect()
        })
        .unwrap_or_default()
}

fn load(terms: Option<&[u8]>) -> Segmenter {
    load_host_segmenter(with_terms(terms).path()).expect("base lexicons load")
}

#[test]
fn bad_row_keeps_base_mixed_input_and_valid_terms() {
    let bad = format!("{GOOD}bad\n");
    let seg = load(Some(bad.as_bytes()));
    assert_eq!(english(&seg, "bangwocheckyixia"), ["check"]);
    assert_eq!(english(&seg, "wozaiyongherdr"), ["herdr"]);
    assert!(english(&seg, "nihao").is_empty());
}

#[test]
fn row_errors_skip_only_that_row() {
    let rows = [
        "bad",
        "x\tx\t2",
        "Long\tlong\t0",
        "Long\tlong\t1000001",
        "Long\tlong\tmany",
        "Long\tlong\t-1",
        "Long\tLONG\t2",
        "a\tb\tc\td",
        &format!("w\t{}\t2", "w".repeat(25)),
        &"x".repeat(100_000),
    ];
    let text = format!("\u{feff}\n{GOOD}\n{}\n", rows.join("\n"));
    let seg = load(Some(text.as_bytes()));
    assert_eq!(english(&seg, "wozaiyongherdr"), ["herdr"]);
    assert_eq!(english(&seg, "bangwocheckyixia"), ["check"]);
}

#[test]
fn unreadable_list_is_ignored_whole() {
    let none = load(None);
    let mut big = GOOD.repeat(2001).into_bytes();
    let cases: Vec<(&str, Vec<u8>)> = vec![
        ("not utf-8", [GOOD.as_bytes(), b"\xff\xfe\n"].concat()),
        ("over 2000 rows", big.clone()),
        ("over 1 MiB", {
            big.resize(1024 * 1024 + 1, b'\n');
            big
        }),
    ];
    for (name, bytes) in cases {
        let seg = load(Some(&bytes));
        // No partial list: the term is gone, the base split is the one without a list.
        assert_eq!(
            english(&seg, "wozaiyongherdr"),
            english(&none, "wozaiyongherdr"),
            "{name}"
        );
        assert_eq!(english(&seg, "bangwocheckyixia"), ["check"], "{name}");
    }
}

#[test]
fn extended_display_terms_use_their_code_key() {
    let terms = "Claude Code\tclaudecode\t2\nC++\tcpp\t2\n";
    let seg = load(Some(terms.as_bytes()));
    assert_eq!(english(&seg, "yongclaudecode"), ["Claude Code"]);
    assert_eq!(english(&seg, "yongcpp"), ["C++"]);
}

#[test]
fn a_directory_in_place_of_the_list_is_ignored() {
    let dir = with_terms(None);
    fs::create_dir(dir.path().join("terms.tsv")).unwrap();
    let seg = load_host_segmenter(dir.path()).unwrap();
    assert_eq!(english(&seg, "bangwocheckyixia"), ["check"]);
}

#[test]
fn base_and_params_errors_still_fail() {
    let dir = with_terms(Some(GOOD.as_bytes()));
    fs::write(dir.path().join("segment.params"), "nosuch=1").unwrap();
    assert!(load_host_segmenter(dir.path()).is_err());
    let dir = with_terms(Some(GOOD.as_bytes()));
    fs::write(dir.path().join("english.tsv"), "check 5000\n").unwrap();
    assert!(load_segmenter(dir.path(), Params::default()).is_err());
    let dir = with_terms(Some(GOOD.as_bytes()));
    fs::remove_file(dir.path().join("pinyin.tsv")).unwrap();
    assert!(load_segmenter(dir.path(), Params::default()).is_err());
}
