# Inside the sandbox: a virtual microphone (vsink.monitor), then Fcitx5, then the test script.
wait_for() { for _ in $(seq 400); do "$@" >/dev/null 2>&1 && return; sleep .02; done; echo "timeout: $*" >&2; exit 3; }
# The sandbox has a private D-Bus and HOME. Never ask the desktop to unlock a real keyring.
if [[ ${KEEP:-} == 1 ]]; then
  mkdir -p "$HOME/.local/share/keyrings"
  head -c 32 /dev/urandom | base64 | gnome-keyring-daemon --unlock --components=secrets >/dev/null || exit 3
  gnome-keyring-daemon --start --components=secrets >/dev/null || exit 3
fi
pipewire >/t/log/pipewire.log 2>&1 &
wait_for test -S /run/u/pipewire-0
wireplumber >/t/log/wireplumber.log 2>&1 &
pipewire-pulse >/t/log/pulse.log 2>&1 &
wait_for pactl info
pactl load-module module-null-sink sink_name=vsink >/dev/null
wait_for pactl set-default-source vsink.monitor
pactl set-default-sink vsink
[ -n "${NO_FCITX:-}" ] || fcitx5 --disable=cloudpinyin,classicui,wayland,waylandim,xcb,xim,kimpanel,notificationitem >/t/log/fcitx.log 2>&1 &
python3 -u "/h/$@" 2>/t/log/error.log; rc=$?
[ $rc = 0 ] || tail -5 /t/log/error.log
kill $(jobs -p) 2>/dev/null; exit $rc
