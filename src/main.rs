use rime_mixed_input::{load_segmenter, segment::Piece, Mixed};
use std::{
    io::{self, BufRead},
    path::Path,
};
fn main() -> io::Result<()> {
    let mut args = std::env::args_os().skip(1);
    let data = args.next().ok_or_else(|| {
        io::Error::new(
            io::ErrorKind::InvalidInput,
            "usage: mixed-query <data-directory> [--split [name=value,...]]",
        )
    })?;
    if args.next().is_some_and(|a| a == "--split") {
        // Route B: print the split with pinyin chunks in brackets, then primary flag and margin.
        // An optional argument overrides parameters, e.g. "switch=2.5,typo=6".
        let spec = args
            .next()
            .map(|a| a.to_string_lossy().into_owned())
            .unwrap_or_default();
        let params = rime_mixed_input::segment::Params::default()
            .parse(&spec)
            .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "bad parameter list"))?;
        let seg = load_segmenter(Path::new(&data), params)?;
        for line in io::stdin().lock().lines() {
            let line = line?;
            let Some(s) = seg.split(&line) else {
                println!();
                continue;
            };
            let parts: Vec<String> = s
                .pieces
                .iter()
                .map(|p| match p {
                    Piece::Pinyin(a, b) => format!("[{}]", &line[*a..*b]),
                    Piece::English(w) => w.clone(),
                })
                .collect();
            println!("{}\t{}\t{:.2}", parts.join(" "), s.primary as u8, s.margin);
        }
        return Ok(());
    }
    let engine = Mixed::load(Path::new(&data))?;
    for line in io::stdin().lock().lines() {
        println!("{}", engine.query(&line?).unwrap_or_default());
    }
    Ok(())
}
