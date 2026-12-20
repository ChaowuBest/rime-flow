//! UI- and audio-device-free streaming voice API.
//! Frontends own microphone capture and feed normalized 16 kHz mono samples.
mod asr;
mod bpe;
pub mod clean;
mod revise;
mod tail;
mod terms;

pub use asr::{Asr, Options, Utterance};
pub use revise::{Lexicon, Piece};
pub use tail::{Tail, FRAME};

/// One deterministic push-to-talk session. Audio is accepted until release; after release,
/// callers may continue feeding frames while [`poll_tail`] decides when the utterance is done.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Lifecycle {
    Idle,
    Recording,
    Released,
    Cancelled,
}

impl Lifecycle {
    pub fn start(&mut self) -> Result<(), &'static str> {
        if *self != Self::Idle { return Err("session already started"); }
        *self = Self::Recording;
        Ok(())
    }
    pub fn release(&mut self) -> Result<(), &'static str> {
        if *self != Self::Recording { return Err("session is not recording"); }
        *self = Self::Released;
        Ok(())
    }
    pub fn cancel(&mut self) { *self = Self::Cancelled; }
}

pub struct Session<'a> {
    utterance: Utterance<'a>,
    tail: Tail,
    released: bool,
}

impl<'a> Session<'a> {
    pub fn start(asr: &'a Asr) -> Self {
        Self { utterance: asr.start(), tail: Tail::default(), released: false }
    }

    pub fn accept(&mut self, samples: &[f32]) -> Result<Option<String>, &'static str> {
        if self.released { return Err("session already released"); }
        if samples.is_empty() { return Ok(None); }
        self.tail.push(samples);
        self.utterance.accept(samples);
        Ok(Some(self.utterance.text()))
    }

    pub fn release(&mut self) -> Result<(), &'static str> {
        if self.released { return Err("session already released"); }
        self.released = true;
        Ok(())
    }

    /// Feed a post-release frame and report whether the tail is complete.
    pub fn poll_tail(&mut self, samples: &[f32]) -> Result<bool, &'static str> {
        if !self.released { return Err("session has not been released"); }
        if !samples.is_empty() { self.tail.push(samples); self.utterance.accept(samples); }
        Ok(self.tail.finished())
    }

    pub fn finish(self) -> Result<String, &'static str> {
        if !self.released { return Err("session has not been released"); }
        self.utterance.finish(|| false).ok_or("session cancelled")
    }
}

#[cfg(test)]
mod lifecycle_tests {
    use super::Lifecycle;

    #[test]
    fn rejects_release_before_start() {
        let mut state = Lifecycle::Idle;
        assert_eq!(state.release(), Err("session is not recording"));
    }

    #[test]
    fn accepts_release_and_cancel() {
        let mut state = Lifecycle::Idle;
        state.start().unwrap();
        state.release().unwrap();
        assert_eq!(state, Lifecycle::Released);
        state.cancel();
        assert_eq!(state, Lifecycle::Cancelled);
    }
}

