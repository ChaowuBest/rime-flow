//! Push-to-talk speech input for Rime Flow on Windows.
//!
//! Weasel has no way for a plugin to show candidates on its own, so speech is a separate input
//! channel beside it, as the architecture plans for the desktop: this program owns the key, the
//! candidate window, confirmation and cancellation; `rime-flow-voice.exe` is the shared core,
//! a child process spoken to over the same line protocol as on Linux. A session belongs to the
//! window and control it started in. Once focus moves, whatever the core still sends is ignored.
#![cfg_attr(windows, windows_subsystem = "windows")]

mod config;
mod rime;
mod session;

#[cfg(windows)]
mod app;

#[cfg(windows)]
fn main() {
    app::run();
}

#[cfg(not(windows))]
fn main() {
    eprintln!("rime-flow-voice-win only runs on Windows");
    std::process::exit(2);
}
