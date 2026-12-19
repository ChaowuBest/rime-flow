//! Decides when recording may end after the key is released.
//!
//! People let go of the key while the last syllable is still sounding. A fixed wait costs that
//! time on every utterance, so recording only continues while the microphone still hears speech.

/// 20 ms at 16 kHz.
pub const FRAME: usize = 320;
const FRAME_MS: usize = 20;
/// This much quiet means the utterance is over.
const QUIET_FRAMES: usize = 80 / FRAME_MS;
/// Never wait longer than this after release, even in a noisy room.
const MAX_FRAMES: usize = 500 / FRAME_MS;

#[derive(Default)]
pub struct Tail {
    levels: Vec<f32>,
    after_release: usize,
}

impl Tail {
    pub fn push(&mut self, frame: &[f32]) {
        let power = frame.iter().map(|s| s * s).sum::<f32>() / frame.len().max(1) as f32;
        self.levels.push(power.sqrt());
    }

    /// Call once per frame received after release. The first such frame may have been captured
    /// before the release, so at least one is always taken.
    pub fn finished(&mut self) -> bool {
        self.after_release += 1;
        if self.after_release >= MAX_FRAMES {
            return true;
        }
        let limit = self.speech_level();
        let recent = self.levels.iter().rev().take(QUIET_FRAMES);
        recent.len() == QUIET_FRAMES && recent.into_iter().all(|level| *level < limit)
    }

    /// Between the room noise and the speaker's own level. When the two are close the limit
    /// stays low, so a noisy room waits for the maximum instead of cutting a word.
    fn speech_level(&self) -> f32 {
        let mut sorted = self.levels.clone();
        sorted.sort_by(f32::total_cmp);
        let at = |percent: usize| sorted[(sorted.len() - 1) * percent / 100];
        (at(10) * 3.0).min(at(95) * 0.1).max(0.002)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(before: &[f32], after: impl Fn(usize) -> f32) -> usize {
        let mut tail = Tail::default();
        before.iter().for_each(|l| tail.push(&[*l; FRAME]));
        for n in 0.. {
            tail.push(&[after(n); FRAME]);
            if tail.finished() {
                return n + 1;
            }
        }
        unreachable!()
    }

    #[test]
    fn already_quiet_ends_at_once() {
        let said = [vec![0.001; 10], vec![0.1; 50], vec![0.001; 10]].concat();
        assert_eq!(run(&said, |_| 0.001), 1);
    }

    #[test]
    fn waits_for_the_last_syllable() {
        let said = [vec![0.001; 10], vec![0.1; 50]].concat();
        assert_eq!(
            run(&said, |n| if n < 10 { 0.08 } else { 0.001 }),
            10 + QUIET_FRAMES
        );
    }

    #[test]
    fn speech_without_any_pause_is_still_speech() {
        assert_eq!(run(&[0.1; 50], |_| 0.05), MAX_FRAMES);
    }

    #[test]
    fn noisy_room_waits_for_the_limit() {
        assert_eq!(run(&[0.05; 50], |_| 0.04), MAX_FRAMES);
    }

    #[test]
    fn key_tapped_before_any_audio() {
        assert_eq!(run(&[], |_| 0.0), QUIET_FRAMES);
    }
}
