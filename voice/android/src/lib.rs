//! Android JNI bridge for the offline Rime Flow voice engine.
//! The Kotlin frontend feeds 16 kHz mono PCM chunks and owns the microphone.
#![allow(non_snake_case)]

use rime_flow_voice::{Asr, Lexicon, Options, Piece, Session as CoreSession};
use rime_flow_voice::clean;
use jni::objects::{JClass, JShortArray, JString};
use jni::sys::{jboolean, jfloat, jint, jlong, jstring};
use jni::JNIEnv;
use std::path::PathBuf;
use std::sync::{Mutex, OnceLock};

static ASR: OnceLock<Asr> = OnceLock::new();
static LEXICON: OnceLock<Lexicon> = OnceLock::new();
static SESSION: Mutex<Option<Session>> = Mutex::new(None);

struct Session {
    core: CoreSession<'static>,
    partial: String,
}

fn get_string(env: &mut JNIEnv, s: &JString) -> Option<String> {
    env.get_string(s).ok().map(|s| s.into())
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_engineInit(
    mut env: JNIEnv,
    _class: JClass,
    model_dir: JString,
    rime_dir: JString,
    threads: jint,
    hotword_score: jfloat,
) -> jstring {
    let Some(model) = get_string(&mut env, &model_dir) else {
        return env
            .new_string("invalid model path")
            .map(|s| s.into_raw())
            .unwrap_or(std::ptr::null_mut());
    };
    let rime = get_string(&mut env, &rime_dir).map(PathBuf::from);
    if ASR.get().is_some() {
        return std::ptr::null_mut();
    }
    let options = Options {
        threads: threads.max(1),
        rime: rime.clone(),
        hotword_score,
    };
    match Asr::load(&PathBuf::from(&model), &options) {
        Ok(asr) => {
            let _ = ASR.set(asr);
            if let Some(rime) = rime {
                let _ = LEXICON.set(Lexicon::load(&rime));
            }
            std::ptr::null_mut()
        }
        Err(error) => {
            let message = env
                .new_string(error)
                .map(|s| s.into_raw())
                .unwrap_or(std::ptr::null_mut());
            message
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_start(
    _env: JNIEnv,
    _class: JClass,
    _id: jlong,
) -> jboolean {
    let Some(asr) = ASR.get() else { return 0 };
    let mut slot = SESSION.lock().unwrap();
    *slot = Some(Session {
        core: CoreSession::start(asr),
        partial: String::new(),
    });
    1
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_accept(
    env: JNIEnv,
    _class: JClass,
    _id: jlong,
    samples: JShortArray,
) -> jstring {
    let mut slot = SESSION.lock().unwrap();
    let Some(session) = slot.as_mut() else {
        return std::ptr::null_mut();
    };
    let len = env.get_array_length(&samples).unwrap_or(0);
    if len <= 0 {
        return std::ptr::null_mut();
    }
    let mut pcm = vec![0i16; len as usize];
    if env.get_short_array_region(&samples, 0, &mut pcm).is_err() {
        return std::ptr::null_mut();
    }
    let frame: Vec<f32> = pcm.into_iter().map(|s| f32::from(s) / 32768.0).collect();
    let text = match session.core.accept(&frame) {
        Ok(Some(text)) => text,
        _ => return std::ptr::null_mut(),
    };
    if text != session.partial {
        session.partial = text.clone();
        return env
            .new_string(text)
            .map(|s| s.into_raw())
            .unwrap_or(std::ptr::null_mut());
    }
    std::ptr::null_mut()
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_release(
    _env: JNIEnv,
    _class: JClass,
    _id: jlong,
) -> jboolean {
    let mut slot = SESSION.lock().unwrap();
    let Some(session) = slot.as_mut() else { return 1 };
    session.core.release().map(|_| 1).unwrap_or(0)
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_afterRelease(
    _env: JNIEnv,
    _class: JClass,
    _id: jlong,
) -> jboolean {
    let mut slot = SESSION.lock().unwrap();
    let Some(session) = slot.as_mut() else {
        return 1;
    };
    session.core.poll_tail(&[]).map(|done| if done { 1 } else { 0 }).unwrap_or(1)
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_finish(
    env: JNIEnv,
    _class: JClass,
    _id: jlong,
) -> jstring {
    let Some(session) = SESSION.lock().unwrap().take() else {
        return std::ptr::null_mut();
    };
    let recognized = session.core.finish().unwrap_or_default();
    let text = clean::candidate(&recognized);
    let pieces = match LEXICON.get() {
        Some(lexicon) => lexicon.pieces(&text, &ASR.get().map(|a| a.terms()).unwrap_or_default()),
        None => Vec::new(),
    };
    let encoded: Vec<String> = pieces.iter().map(Piece::to_field).collect();
    let payload = format!("{text}\u{1e}{}", encoded.join("\u{1e}"));
    env.new_string(payload)
        .map(|s| s.into_raw())
        .unwrap_or(std::ptr::null_mut())
}

#[no_mangle]
pub extern "system" fn Java_com_osfans_trime_voice_NativeVoice_cancel(
    _env: JNIEnv,
    _class: JClass,
    _id: jlong,
) {
    *SESSION.lock().unwrap() = None;
}
