//! The microphone as 16 kHz mono frames. Open only while a session records: dropping it closes
//! the device. PulseAudio on Linux, WASAPI in shared mode on Windows.
use crate::tail::FRAME;

fn to_f32(bytes: &[u8], frame: &mut [f32; FRAME]) {
    for (sample, b) in frame.iter_mut().zip(bytes.as_chunks::<2>().0) {
        *sample = f32::from(i16::from_le_bytes(*b)) / 32768.0;
    }
}

#[cfg(all(unix, not(target_os = "android")))]
pub struct Mic(libpulse_simple_binding::Simple);

#[cfg(all(unix, not(target_os = "android")))]
impl Mic {
    pub fn open() -> Result<Self, String> {
        use libpulse_binding::{def::BufferAttr, sample, stream::Direction};
        let spec = sample::Spec {
            format: sample::Format::S16le,
            channels: 1,
            rate: 16_000,
        };
        let latency = BufferAttr {
            maxlength: u32::MAX,
            tlength: u32::MAX,
            prebuf: u32::MAX,
            minreq: u32::MAX,
            fragsize: (FRAME * 2) as u32,
        };
        libpulse_simple_binding::Simple::new(
            None,
            "Rime Flow",
            Direction::Record,
            None,
            "speech input",
            &spec,
            None,
            Some(&latency),
        )
        .map(Self)
        .map_err(|e| e.to_string().unwrap_or_else(|| "no microphone".into()))
    }

    pub fn read(&mut self, frame: &mut [f32; FRAME]) -> Result<(), String> {
        let mut buffer = [0u8; FRAME * 2];
        self.0
            .read(&mut buffer)
            .map_err(|e| e.to_string().unwrap_or_else(|| "recording failed".into()))?;
        to_f32(&buffer, frame);
        Ok(())
    }
}

/// Initializing a WASAPI client with format conversion takes about a second, longer than people
/// wait before they speak. So the client is set up once, kept initialized but stopped between
/// sessions, and only started while a session records: Windows reports the microphone in use
/// only while the stream runs. A change of the default microphone sets it up again.
#[cfg(windows)]
struct Prepared {
    device: String,
    client: wasapi::AudioClient,
    capture: wasapi::AudioCaptureClient,
    event: wasapi::Handle,
}

// COM objects created in the multithreaded apartment may be used from any thread in it, and
// every thread that touches them joins it first.
#[cfg(windows)]
unsafe impl Send for Prepared {}

#[cfg(windows)]
static PREPARED: std::sync::Mutex<Option<Prepared>> = std::sync::Mutex::new(None);

#[cfg(windows)]
fn fail(what: &'static str) -> impl Fn(Box<dyn std::error::Error>) -> String {
    move |e| format!("{what}: {e}")
}

#[cfg(windows)]
fn default_device() -> Result<(wasapi::Device, String), String> {
    let _ = wasapi::initialize_mta();
    let device =
        wasapi::get_default_device(&wasapi::Direction::Capture).map_err(fail("no microphone"))?;
    let id = device.get_id().map_err(fail("no microphone"))?;
    Ok((device, id))
}

#[cfg(windows)]
fn set_up(device: wasapi::Device, id: String) -> Result<Prepared, String> {
    use wasapi::{Direction, SampleType, ShareMode, WaveFormat};
    let mut client = device.get_iaudioclient().map_err(fail("no microphone"))?;
    // The audio engine converts whatever the device delivers to 16 kHz mono 16-bit.
    let format = WaveFormat::new(16, 16, &SampleType::Int, 16_000, 1, None);
    let (period, _) = client.get_periods().map_err(fail("microphone"))?;
    client
        .initialize_client(
            &format,
            period,
            &Direction::Capture,
            &ShareMode::Shared,
            true,
        )
        .map_err(fail("microphone"))?;
    let event = client.set_get_eventhandle().map_err(fail("microphone"))?;
    let capture = client
        .get_audiocaptureclient()
        .map_err(fail("microphone"))?;
    Ok(Prepared {
        device: id,
        client,
        capture,
        event,
    })
}

/// Sets the microphone up ahead of the first session. Failure is reported by that session.
#[cfg(windows)]
pub fn prepare() {
    if let Ok((device, id)) = default_device() {
        let mut slot = PREPARED.lock().unwrap_or_else(|e| e.into_inner());
        if slot.as_ref().is_none_or(|p| p.device != id) {
            *slot = set_up(device, id).ok();
        }
    }
}

#[cfg(not(windows))]
pub fn prepare() {}

#[cfg(windows)]
pub struct Mic {
    prepared: Option<Prepared>,
    queue: std::collections::VecDeque<u8>,
}

#[cfg(windows)]
impl Mic {
    pub fn open() -> Result<Self, String> {
        let (device, id) = default_device()?;
        let ready = PREPARED.lock().unwrap_or_else(|e| e.into_inner()).take();
        let prepared = match ready {
            Some(p) if p.device == id => p,
            _ => set_up(device, id)?,
        };
        prepared.client.start_stream().map_err(fail("microphone"))?;
        Ok(Self {
            prepared: Some(prepared),
            queue: std::collections::VecDeque::with_capacity(FRAME * 8),
        })
    }

    pub fn read(&mut self, frame: &mut [f32; FRAME]) -> Result<(), String> {
        let prepared = self.prepared.as_ref().ok_or("microphone closed")?;
        while self.queue.len() < FRAME * 2 {
            prepared
                .event
                .wait_for_event(2000)
                .map_err(|_| "the microphone stopped delivering audio".to_string())?;
            // One event may stand for several packets.
            loop {
                let before = self.queue.len();
                prepared
                    .capture
                    .read_from_device_to_deque(2, &mut self.queue)
                    .map_err(|e| format!("recording failed: {e}"))?;
                if self.queue.len() == before {
                    break;
                }
            }
        }
        let bytes: Vec<u8> = self.queue.drain(..FRAME * 2).collect();
        to_f32(&bytes, frame);
        Ok(())
    }
}

#[cfg(windows)]
impl Drop for Mic {
    fn drop(&mut self) {
        let Some(prepared) = self.prepared.take() else {
            return;
        };
        let _ = wasapi::initialize_mta();
        // Stopped and emptied, so the next session starts with fresh audio. A client that
        // fails either is dropped and set up again next time.
        if prepared.client.stop_stream().is_ok() && prepared.client.reset_stream().is_ok() {
            *PREPARED.lock().unwrap_or_else(|e| e.into_inner()) = Some(prepared);
        }
    }
}
