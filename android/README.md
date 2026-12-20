# Rime Flow for Android

Rime Flow uses Trime as its Android frontend. The current source is [trime.patch](trime.patch)
against Trime v3.3.13. Run [`build-trime.sh`](build-trime.sh) to recreate the exact downstream
checkout; the lock file records the upstream commit and patch hash. The [maintenance plan](../docs/architecture.md#android-前端维护)
calls for an independent fork with upstream history. Until that migration, the patch is the
durable source of the downstream changes.

The keyboard provides:

- a bundled `librime_mixed_input.so` loaded by the existing Lua translator;
- a light 26-key layout with secondary symbols, a centered space bar and toolbar shortcuts
  for clipboard, saved phrases and voice;
- voice input with the offline Rust engine (`voice/android`, backed by the reusable `voice/core`
  session API) and X-ASR model: tapping the
  microphone starts listening until you tap 结束 or pause for 0.8 seconds. Tap the space bar
  for a space or hold it until the keyboard says 正在听, then release to finish. The toolbar
  shows the elapsed time and a transcription preview. Both modes commit the final sentence
  directly; 取消 discards it. Leaving the editor cancels the recording.

The APK does not include Wanxiang dictionaries or the X-ASR model. First-time setup requires
prepared data. `android/starter/public-starter.dict.yaml` is a small public starter dictionary;
pass it explicitly to the first-install or upgrade script when desired. Personal files are never
part of the APK or starter dictionary.

## Build

Environment used for the port: Android SDK 37, NDK 30.0.16248370, JDK 21, Rust with
`aarch64-linux-android`. Build Lua 5.4.9 as a static library for Android first (the Rime plugin
links it internally so Android's linker namespace cannot hide the host's Lua symbols), then pass
`MIXED_LUA54_LIB` when building the root crate:

```bash
# from the repository root; Lua source/static build is in the Android workspace
cargo build --locked --release --target aarch64-linux-android
(cd voice/android && cargo build --locked --release --target aarch64-linux-android)

# recreate the exact Trime checkout and apply the downstream patch
android/build-trime.sh --source-dir .work/android/trime-src
cd .work/android/trime-src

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

## User-customizable skins

Trime themes are ordinary user-owned YAML files. Put a file named `<id>.trime.yaml` in the
app-specific Rime directory, for example:

```text
/sdcard/Android/data/com.osfans.trime/files/rime/my-skin.trime.yaml
```

The theme picker lists user themes before bundled themes. A user file with the same id overrides
the bundled theme. The YAML can define the keyboard rows, key widths, colors, toolbar, candidate
area and background using the normal Trime theme schema. Select it from Trime's theme settings;
no Kotlin or APK change is required. Invalid YAML falls back to the deployed/default theme and
is reported through the theme diagnostics instead of breaking the keyboard.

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

**Do not run `android/setup-device.sh` on a daily-use installation.** It attempts to remove
existing files under the app's `rime` directory before copying new ones. It also sets the default
IME and grants permissions. Use it only on an empty target with a single adb device connected.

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
android/setup-device.sh <apk> <rime-dir> <model-dir> [starter-dict]
```

For an existing installation, use the non-destructive upgrade path instead:

```bash
android/upgrade-device.sh <apk> <rime-dir> <model-dir> [starter-dict]
```

The first-install script refuses populated Rime/model directories. `--allow-existing` is an
explicit overlay mode and still never deletes files. The upgrade script never performs a
recursive delete and preserves personal terms, user databases, custom themes and models.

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
- The current patch-based source layout is transitional; the lock/bootstrap script is the
  reproducible path until the downstream Trime Fork exists.
- Keyboard and voice haptics use Trime's vibration preference and Android view/global settings;
  different device vendors still need a real-device vibration regression.
