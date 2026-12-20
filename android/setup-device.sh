#!/usr/bin/env bash
# First-install provisioning. Never deletes the user's Rime or model data.
set -euo pipefail

if [[ -z "${ADB:-}" ]]; then
  if command -v adb >/dev/null 2>&1; then ADB=adb
  else ADB="$HOME/.local/share/android-platform-tools/platform-tools/adb"; fi
fi

ALLOW_EXISTING=0
if [[ "${1:-}" == "--allow-existing" ]]; then ALLOW_EXISTING=1; shift; fi
APK=${1:?usage: setup-device.sh [--allow-existing] APK RIME_DIR MODEL_DIR [STARTER_FILE]}
RIME_DIR=${2:?usage: setup-device.sh [--allow-existing] APK RIME_DIR MODEL_DIR [STARTER_FILE]}
MODEL_DIR=${3:?usage: setup-device.sh [--allow-existing] APK RIME_DIR MODEL_DIR [STARTER_FILE]}
STARTER=${4:-}
PACKAGE=com.osfans.trime
FILES=/sdcard/Android/data/$PACKAGE/files
REMOTE_RIME=$FILES/rime
REMOTE_MODEL=$FILES/voice-model
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=public-rime-files.sh
source "$SCRIPT_DIR/public-rime-files.sh"

[[ -f "$APK" && -d "$RIME_DIR" && -d "$MODEL_DIR" ]] || { echo 'APK, RIME_DIR and MODEL_DIR must exist' >&2; exit 2; }

remote_nonempty() {
  [[ -n "$($ADB shell "find '$1' -mindepth 1 -print -quit" 2>/dev/null | tr -d '\r')" ]]
}
$ADB shell mkdir -p "$REMOTE_RIME" "$REMOTE_MODEL"
if (( ! ALLOW_EXISTING )) && { remote_nonempty "$REMOTE_RIME" || remote_nonempty "$REMOTE_MODEL"; }; then
  echo 'Refusing first install: existing Rime/model data found. Use --allow-existing to overlay without deleting it.' >&2
  exit 3
fi

$ADB shell am force-stop "$PACKAGE" >/dev/null 2>&1 || true
$ADB install -r "$APK"
$ADB shell pm grant "$PACKAGE" android.permission.RECORD_AUDIO || true
$ADB shell pm grant "$PACKAGE" android.permission.POST_NOTIFICATIONS || true
$ADB shell ime enable "$PACKAGE/.ime.core.TrimeInputMethodService"
$ADB shell ime set "$PACKAGE/.ime.core.TrimeInputMethodService"
$ADB shell mkdir -p "$REMOTE_RIME" "$REMOTE_MODEL"
if [[ -n "$STARTER" ]]; then
  [[ -f "$STARTER" ]] || { echo "starter file not found: $STARTER" >&2; exit 2; }
  # The target was checked above, so this cannot overwrite an existing personal file.
  if (( ! ALLOW_EXISTING )) && ! remote_nonempty "$REMOTE_RIME"; then
    $ADB push "$STARTER" "$REMOTE_RIME/"
  fi
fi
if (( ALLOW_EXISTING )); then
  push_public_rime "$ADB" "$RIME_DIR" "$REMOTE_RIME"
else
  $ADB push "$RIME_DIR/." "$REMOTE_RIME/"
fi
$ADB push "$MODEL_DIR/." "$REMOTE_MODEL/"
$ADB shell am force-stop "$PACKAGE"
