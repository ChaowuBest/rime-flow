# Paused Trime build

This Trime-based build is paused since 2026-12-21 and is no longer built by CI. The current app is
described in [README.md](README.md). The JNI library in `voice/android` now serves that app; check
out commit `78b56c8` to build this one.

Rime Flow uses Trime as its Android frontend. The source is tracked as [trime.patch](trime.patch)
against Trime v3.3.13, generated from the local downstream branch in `.work/android/trime-fork`.
Run [`build-trime.sh`](build-trime.sh) to recreate the exact patched checkout; the lock files
record the upstream commit, patch hash and local fork commit. The remote fork has not been
published yet.

The keyboard provides:

- a bundled `librime_mixed_input.so` loaded by the existing Lua translator;
- a light 26-key layout with secondary symbols, a centered space bar and toolbar shortcuts
  for clipboard, saved phrases and voice;
- a bottom bar places the keyboard/input-method switcher at the left and the clipboard panel at the right;
- voice input with the offline Rust engine (`voice/android`, backed by the reusable `voice/core`
  session API) and X-ASR model: tapping the
  microphone starts listening until you tap 结束 or pause for 0.8 seconds. Tap the space bar
  for a space or hold it until the keyboard says 正在听, then release to finish. The toolbar
  shows the elapsed time and a transcription preview. Both modes commit the final sentence
  directly; 取消 discards it. Leaving the editor cancels the recording.

The APK does not include Wanxiang dictionaries or the X-ASR model. First-time setup requires
prepared data. `android/starter/public-starter.dict.yaml` is only a four-entry placeholder and is
not wired into a schema yet; it is not a usable software/AI/engineering starter vocabulary.
Pass it explicitly to the first-install script only as a placeholder. Personal files are never
part of the APK or starter dictionary.

## Automated APK builds

`.github/workflows/android-apk.yml` builds the arm64 release APK on every push to `main`,
pull request and tag. It installs Android SDK 37, NDK 30.0.16248370 and JDK 21, builds Lua
5.4.9 and the two Rust libraries for Android, recreates the pinned Trime checkout with
`android/build-trime.sh`, and runs `android/build-apk.sh`. The APK and its `.sha256` file are
uploaded as the `rime-flow-android-arm64` artifact; tagged builds attach them to the GitHub
Release.

A tag build requires the repository Actions secrets `SIGNING_KEY` (base64 of the release
keystore), `KEY_STORE_PASSWORD`, `ALIAS`, and `KEY_PASSWORD`. Without them, pull request builds
fall back to debug signing and cannot be used as upgradeable releases. The keystore itself is
never stored in the repository or printed by the workflow.

## Build

Environment used for the port: Android SDK 37, NDK 30.0.16248370, JDK 21, Rust with
`aarch64-linux-android`. Build Lua 5.4.9 as a static library for Android first (the Rime plugin
links it internally so Android's linker namespace cannot hide the host's Lua symbols), then pass
`MIXED_LUA54_LIB` when building the root crate.

The CI workflow performs the steps in one command from the repository root:

```bash
android/build-apk.sh
```

It downloads and verifies Lua 5.4.9, builds `librime_mixed_input.so` and
`librime_flow_voice_android.so` for `aarch64-linux-android`, obtains the sherpa-onnx Android
libraries, applies `android/trime.patch`, copies the four JNI libraries into
`app/src/main/jniLibs/arm64-v8a`, and runs Gradle with `BUILD_ABI=arm64-v8a`. The result is
`.work/android-out/rime-flow-android-arm64.apk`.

The individual steps are:

```bash
cargo build --locked --release --target aarch64-linux-android
(cd voice/android && cargo build --locked --release --target aarch64-linux-android)
android/build-trime.sh --source-dir .work/android/trime-src
cd .work/android/trime-src
# copy arm64 libraries into app/src/main/jniLibs/arm64-v8a
BUILD_ABI=arm64-v8a ./gradlew :app:assembleRelease
```

The release build uses release signing when `keystore.properties` or `KEYSTORE_PROPERTIES` is
available, and otherwise falls back to local debug signing for development. R8 minification stays
off so JNI class names are stable. The resulting APK is
`app/build/outputs/apk/release/*.apk`.

## User-customizable skins

Trime themes are ordinary user-owned YAML files. Put a file named `<id>.trime.yaml` in the
app-specific Rime directory, for example:

```text
/sdcard/Android/data/com.osfans.trime/files/rime/my-skin.trime.yaml
```

The theme picker lists user themes before bundled themes. A user file with the same id overrides
the bundled theme. The YAML can define the keyboard rows, key widths, colors, toolbar, candidate
area and background using the normal Trime theme schema. Select it from Trime's theme settings;
no Kotlin or APK change is required. Invalid YAML falls back to the deployed/default theme; the
load error is logged and does not break the keyboard.

Keep custom themes separate from `public-starter.dict.yaml` and personal Rime dictionaries.
APK upgrades do not replace user theme files.

## Update an existing installation

For the same package and signing key, update only the APK. Select the intended device explicitly:

```bash
adb -s <serial> install -r <apk>
```

Check that the default input method, microphone permission and personal vocabulary are intact.
If Android rejects the signature, stop. Do not uninstall or clear app data to get past the error.
This build uses `com.osfans.trime`, so it conflicts with the official app. Back up and verify
an export of personal data before any package or signing-key migration.

## First installation on an empty profile

**Do not run `android/setup-device.sh` on a daily-use installation.** It refuses a populated
Rime or model directory, sets the default IME and grants permissions. Use it only on an empty
target with a single adb device connected.

Required Rime data in the app-specific `rime` directory:

- Wanxiang 18.4.0 schema and dictionaries, its Lua directory and `lua/data`;
- `custom_phrase.dict.yaml` with about 20 or more entries (a one-entry dictionary can crash librime while it is
  being rebuilt; 20 entries rebuilt safely in testing);
- this repository's `lua/mixed_*.lua`, `mixed_terms.dict.yaml` and `mixed-input/{english.tsv,pinyin.tsv,terms.tsv}`;
- `wanxiang.custom.yaml` with the `lua_translator@*mixed_split` / `mixed_hooks` block and
  `default.custom.yaml` selecting `wanxiang`.

The voice model is the six X-ASR files at `<app files>/voice-model/` (encoder/decoder/joiner,
`tokens.txt`, `bpe.model`, README). The app asks for `RECORD_AUDIO` on first use if it was not
granted with adb.

```bash
android/setup-device.sh <apk> <rime-dir> <model-dir> [starter-dict]
```

For an existing installation, use the non-destructive upgrade path instead:

```bash
android/upgrade-device.sh <apk> <rime-dir> <model-dir> [starter-dict]
```

The first-install script refuses populated Rime/model directories. `--allow-existing` is an
explicit public-file overlay mode and never deletes or overwrites personal terms, user
databases, custom patches or themes. The upgrade script updates only project-owned public
files (`lua/mixed_*.lua`, `mixed-input/{english.tsv,pinyin.tsv,librime_mixed_input.so}`) and the
model directory; it never performs a recursive delete and preserves `mixed-input/terms.tsv`,
user dictionaries, custom patches and user themes.

A debug build uses the `.debug` suffix and separate storage. The setup script targets the
release package only.

## Known limits

- Android voice commits the whole recognized sentence; the desktop per-word
  selection UI has not been ported yet. Cleanup and the `terms.tsv` hotword/choice pipeline are
  shared with the desktop core.
- Baseline `e29d35b07f` was installed and tried on an Android 17 arm64 phone. On an Android 15
  x86_64 emulator, public speech samples exercised hold, tap, silence detection and direct commit.
  This does not measure microphone accuracy or haptic feedback on other phones.
- Wanxiang files are not packaged into the APK. The setup script copies them from a local
  Wanxiang installation.
- The local downstream fork exists in `.work/android/trime-fork`; the remote fork has not been
  published. The patch and lock files remain the build path.
- Keyboard and voice haptics preserve explicit vibration duration/amplitude preferences and use
  Android view/global settings when the default duration is selected; different device vendors
  still need a real-device vibration regression.
