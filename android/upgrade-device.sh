#!/usr/bin/env bash
# Daily upgrade: update the APK and public files, preserving all app data.
set -euo pipefail
if [[ -z "${ADB:-}" ]]; then
  if command -v adb >/dev/null 2>&1; then ADB=adb
  else ADB="$HOME/.local/share/android-platform-tools/platform-tools/adb"; fi
fi
APK=${1:?usage: upgrade-device.sh APK RIME_DIR MODEL_DIR [STARTER_FILE]}
RIME_DIR=${2:?usage: upgrade-device.sh APK RIME_DIR MODEL_DIR [STARTER_FILE]}
MODEL_DIR=${3:?usage: upgrade-device.sh APK RIME_DIR MODEL_DIR [STARTER_FILE]}
STARTER=${4:-}
PACKAGE=com.osfans.trime
FILES=/sdcard/Android/data/$PACKAGE/files
REMOTE_RIME=$FILES/rime
REMOTE_MODEL=$FILES/voice-model
[[ -f "$APK" && -d "$RIME_DIR" && -d "$MODEL_DIR" ]] || { echo 'APK, RIME_DIR and MODEL_DIR must exist' >&2; exit 2; }
remote_has_personal_terms() {
  [[ -n "$($ADB shell "find '$REMOTE_RIME' -type f \( -name 'user.yaml' -o -name '*.userdb' -o -name 'custom_phrase*' -o -name '*.custom.yaml' \) -print -quit" 2>/dev/null | tr -d '\r')" ]]
}
$ADB shell am force-stop "$PACKAGE" >/dev/null 2>&1 || true
$ADB install -r "$APK"
$ADB shell mkdir -p "$REMOTE_RIME" "$REMOTE_MODEL"
# Public files overlay existing files; this path never performs destructive deletion.
$ADB push "$RIME_DIR/." "$REMOTE_RIME/"
$ADB push "$MODEL_DIR/." "$REMOTE_MODEL/"
if [[ -n "$STARTER" && -f "$STARTER" ]] && ! remote_has_personal_terms; then
  $ADB push "$STARTER" "$REMOTE_RIME/"
fi
$ADB shell am force-stop "$PACKAGE"
