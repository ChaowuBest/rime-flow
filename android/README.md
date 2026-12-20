# Android port

This directory carries the Android frontend changes for Rime Flow. The keyboard is a fork of
Trime v3.3.13 with:

- a bundled `librime_mixed_input.so` loaded by the existing Lua translator;
- a light 26-key layout with secondary symbols, a centered space bar and toolbar shortcuts
  for clipboard, saved phrases and voice;
- voice input with the offline Rust engine (`voice/android`) and X-ASR model: tapping the
  microphone starts listening until you tap 结束 or pause for 0.8 seconds. Tap the space bar
  for a space or hold it until the keyboard says 正在听, then release to finish. The toolbar
  shows the elapsed time and a transcription preview. Both modes commit the final sentence
  directly; 取消 discards it. Leaving the editor cancels the recording.

The upstream Rime dictionaries and the X-ASR model are not stored in this repository. The helper
`android/setup-device.sh` pushes the prepared Rime directory and model to an app-specific Trime
data directory over adb; it does not click or focus the phone UI.

## Build

Environment used for the port: Android SDK 37, NDK 30.0.16248370, JDK 21, Rust with
`aarch64-linux-android`. Build Lua 5.4.9 as a static library for Android first (the Rime plugin
links it internally so Android's linker namespace cannot hide the host's Lua symbols), then pass
`MIXED_LUA54_LIB` when building the root crate:

```bash
# from the repository root; Lua source/static build is in the Android workspace
cargo build --locked --release --target aarch64-linux-android
(cd voice/android && cargo build --locked --release --target aarch64-linux-android)

# clone Trime v3.3.13, initialise submodules and apply the patch
git clone --depth 1 --branch v3.3.13 https://github.com/osfans/trime.git
cd trime
git submodule update --init --recursive
git apply /path/to/rime-mixed-input/android/trime.patch

# copy arm64 libraries into app/src/main/jniLibs/arm64-v8a
#   librime_mixed_input.so
#   librime_flow_voice_android.so
#   libsherpa-onnx-c-api.so
#   libonnxruntime.so
# and build:
BUILD_ABI=arm64-v8a ./gradlew :app:assembleRelease
```

The release build is signed with the local debug keystore by the patch, keeps R8 minification
off so the JNI class names are stable, and defaults to app-specific storage so the pushed data is
used without an external-folder picker. The resulting APK is
`app/build/outputs/apk/release/*.apk`.

## Device setup

Required Rime data in the app-specific `rime` directory:

- Wanxiang 18.4.0 schema and dictionaries, its Lua directory and `lua/data`;
- `custom_phrase.dict.yaml` (an empty/minimal file is enough);
- this repository's `lua/mixed_*.lua`, `mixed_terms.dict.yaml` and `mixed-input/{english.tsv,pinyin.tsv,terms.tsv}`;
- `wanxiang.custom.yaml` with the `lua_translator@*mixed_split` / `mixed_hooks` block and
  `default.custom.yaml` selecting `wanxiang`.

The voice model is the six X-ASR files at `<app files>/voice-model/` (encoder/decoder/joiner,
`tokens.txt`, `bpe.model`, README). The app asks for `RECORD_AUDIO` on first use if it was not
granted with adb.

```bash
android/setup-device.sh <apk> <rime-dir> <model-dir>
```

The package is `com.osfans.trime`; if an official Trime with a different signature is installed,
uninstall it first or keep a debug build (`applicationIdSuffix .debug`) for separate data.

## Known limits

- Android voice commits the whole recognized sentence; the desktop per-word
  selection UI has not been ported yet. Cleanup and the `terms.tsv` hotword/choice pipeline are
  shared with the desktop core.
- Only the emulator (Android 15 API 35, x86_64) was exercised while building; the arm64 APK was
  built but needs a real-phone microphone check.
- Wanxiang files are not packaged into the APK. The setup script copies them from a local
  Wanxiang installation.
