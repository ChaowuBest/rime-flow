#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${ADB:-}" ]]; then
  if command -v adb >/dev/null 2>&1; then
    ADB=adb
  else
    ADB="$HOME/.local/share/android-platform-tools/platform-tools/adb"
  fi
fi
APK=${1:?usage: setup-device.sh APK RIME_DIR MODEL_DIR}
RIME_DIR=${2:?usage: setup-device.sh APK RIME_DIR MODEL_DIR}
MODEL_DIR=${3:?usage: setup-device.sh APK RIME_DIR MODEL_DIR}
PACKAGE=com.osfans.trime
FILES=/sdcard/Android/data/$PACKAGE/files

$ADB shell am force-stop $PACKAGE >/dev/null 2>&1 || true
$ADB install -r "$APK"
$ADB shell pm grant $PACKAGE android.permission.RECORD_AUDIO
$ADB shell pm grant $PACKAGE android.permission.POST_NOTIFICATIONS
$ADB shell ime enable $PACKAGE/.ime.core.TrimeInputMethodService
$ADB shell ime set $PACKAGE/.ime.core.TrimeInputMethodService
$ADB shell am force-stop $PACKAGE
$ADB shell rm -rf "$FILES/rime/*" 2>/dev/null || true
$ADB shell mkdir -p "$FILES/rime" "$FILES/voice-model"
$ADB push "$RIME_DIR/." "$FILES/rime/"
$ADB push "$MODEL_DIR/." "$FILES/voice-model/"
