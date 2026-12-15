use rime_mixed_input::Mixed;
use std::{
    io::{self, BufRead},
    path::Path,
};
fn main() -> io::Result<()> {
    let data = std::env::args_os().nth(1).ok_or_else(|| {
        io::Error::new(
            io::ErrorKind::InvalidInput,
            "usage: mixed-query <data-directory>",
        )
    })?;
    let engine = Mixed::load(Path::new(&data))?;
    for line in io::stdin().lock().lines() {
        println!("{}", engine.query(&line?).unwrap_or_default());
    }
    Ok(())
}
