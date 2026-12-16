// Copy src/segment.rs without its inner doc comments so main.rs can include it as a child
// module and read its private stages. The plugin itself is not touched.
use std::{env, fs, path::Path};
fn main() {
    let src = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../src/segment.rs");
    println!("cargo:rerun-if-changed={}", src.display());
    let text = fs::read_to_string(&src).unwrap();
    let body: String = text
        .lines()
        .filter(|l| !l.starts_with("//!"))
        .map(|l| format!("{l}\n"))
        .collect();
    fs::write(
        Path::new(&env::var("OUT_DIR").unwrap()).join("segment_copy.rs"),
        body,
    )
    .unwrap();
}
