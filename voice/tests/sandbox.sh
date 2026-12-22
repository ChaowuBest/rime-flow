#!/usr/bin/env bash
# Runs a test script against a private Fcitx5, PipeWire and D-Bus. Offline; the real input
# method, microphone, home directory and session bus are not reachable from inside.
#   sandbox.sh RUN_DIR script.py [args...]
# env: MODEL  speech model directory        AUDIO  directory of public test recordings
#      PREFIX  /usr, or /t/home/.local to test the per-user installation
#      RIME   (optional) rime user directory to test next to
#      KEEP   (optional) 1 to turn on keeping recordings, for cases.py keep
set -euo pipefail; umask 077
here=$(cd "$(dirname "$0")" && pwd); run=$(realpath -m "$1"); shift
[ ! -e "$run" ] || { echo "already exists: $run" >&2; exit 2; }
mkdir -p "$run"/{stage,log,home/.config/fcitx5/conf,home/.local/share/fcitx5}
make -s -C "$here/../fcitx5" install DESTDIR="$run/stage" PREFIX="${PREFIX:=/usr}"
mkdir -p "$run/stage/usr" "$run/stage$PREFIX/share/rime-flow/voice-model"
[ "$PREFIX" = /usr ] || cp -r "$run/stage$PREFIX/." "$run/home/.local/"
cp "$here"/fcitx5/{profile,config} "$run/home/.config/fcitx5/"
if [[ ${KEEP:-} == 1 ]]; then
  echo 'Recordings=/t/kept' >> "$run/home/.config/fcitx5/conf/rimeflowvoice.conf"
  # Optional private installation of gnome-keyring for a host using another keyring.
  if [[ -n ${KEYRING_USR:-} ]]; then
    cp -a "$KEYRING_USR"/. "$run/stage/usr/"
  fi
fi
[ -z "${RIME:-}" ] || cp -r --reflink=auto "$RIME" "$run/home/.local/share/fcitx5/rime"
etc=(); for f in passwd group nsswitch.conf ld.so.cache ld.so.conf machine-id localtime locale.conf fonts dbus-1 ssl; do
  [ ! -e /etc/$f ] || etc+=(--ro-bind /etc/$f /etc/$f); done
exec bwrap --unshare-all --die-with-parent --new-session --clearenv \
  --overlay-src /usr --overlay-src "$run/stage/usr" --ro-overlay /usr \
  --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin "${etc[@]}" \
  --proc /proc --dev /dev --tmpfs /tmp --tmpfs /dev/shm --dir /run/u --chmod 0700 /run/u \
  --ro-bind-try /opt /opt --bind "$run" /t --ro-bind "$(realpath "$MODEL")" "$PREFIX/share/rime-flow/voice-model" --ro-bind "$here" /h --ro-bind "$(realpath "$AUDIO")" /a \
  --setenv HOME /t/home --setenv XDG_RUNTIME_DIR /run/u --setenv PATH /usr/bin --setenv LANG zh_CN.UTF-8 \
  --setenv PYTHONUTF8 1 --setenv PYTHONDONTWRITEBYTECODE 1 --setenv NO_FCITX "${NO_FCITX:-}" --setenv KEEP "${KEEP:-}" \
  --chdir /t dbus-run-session -- bash /h/session.sh "$@"
