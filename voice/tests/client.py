"""Plays the part of an application: real Fcitx5 D-Bus frontend, real key events, virtual microphone."""
import glob, os, signal, subprocess, time
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)
bus, loop = dbus.SessionBus(), GLib.MainContext.default()
now = time.monotonic
CAPS = 1 << 1 | 1 << 4 | 1 << 6 | 1 << 39      # preedit, formatted preedit, surrounding text, client-side panel
PASSWORD = CAPS | 1 << 3
SHIFT, CTRL, ALT = 1, 4, 8
KEYS = dict(talk=(0xffea, 108), esc=(0xff1b, 9), space=(0x20, 65), enter=(0xff0d, 36), one=(0x31, 10),
            two=(0x32, 11), left=(0xff51, 113), right=(0xff53, 114), up=(0xff52, 111),
            down=(0xff54, 116), backspace=(0xff08, 22), shift_l=(0xffe1, 50), shift_r=(0xffe2, 62), ctrl_l=(0xffe3, 37))
KEYS.update({c: (ord(c), code) for row, first in (('qwertyuiop', 24), ('asdfghjkl', 38), ('zxcvbnm', 52))
             for code, c in enumerate(row, first)})


def pump(until=lambda: False, seconds=2.0):
    """Runs the event loop until the condition holds (True) or time is up (False)."""
    end = now() + seconds
    tick = GLib.timeout_add(2, lambda: True)
    try:
        while not until():
            if now() >= end:
                return False
            loop.iteration(True)
        return True
    finally:
        GLib.source_remove(tick)


def wait_fcitx():
    daemon = bus.get_object('org.freedesktop.DBus', '/org/freedesktop/DBus')
    assert pump(lambda: daemon.NameHasOwner('org.fcitx.Fcitx5'), 20), 'fcitx5 did not start'


def input_method():
    o = bus.get_object('org.fcitx.Fcitx5', '/controller')
    return str(o.CurrentInputMethod(dbus_interface='org.fcitx.Fcitx.Controller1'))


def voice_config(**values):
    controller = dbus.Interface(bus.get_object('org.fcitx.Fcitx5', '/controller'), 'org.fcitx.Fcitx.Controller1')
    if values:
        controller.SetConfig('fcitx://config/addon/rimeflowvoice', dbus.Dictionary(values, signature='sv'))
    else:
        controller.ReloadAddonConfig('rimeflowvoice')


class Box:
    """One input box. `text` is what the user would see in it."""

    def __init__(self, caps=CAPS, focus=True):
        self.text, self.commits, self.candidates, self.status, self.preedit, self.seen = '', [], [], '', '', []
        portal = bus.get_object('org.fcitx.Fcitx5', '/org/freedesktop/portal/inputmethod')
        path, _ = portal.CreateInputContext(dbus.Array([('program', 'test')], signature='(ss)'),
                                            dbus_interface='org.fcitx.Fcitx.InputMethod1')
        self.proxy = dbus.Interface(bus.get_object('org.fcitx.Fcitx5', path), 'org.fcitx.Fcitx.InputContext1')
        self.proxy.connect_to_signal('CommitString', self._commit)
        self.proxy.connect_to_signal('UpdateClientSideUI', self._panel)
        self.proxy.SetCapability(dbus.UInt64(caps))
        if focus:
            self.focus()

    def _commit(self, text):
        self.commits.append(str(text))
        self.text += str(text)

    def _panel(self, preedit, cursor, up, down, candidates, *rest):
        join = lambda parts: ''.join(str(p[0]) for p in parts)
        self.preedit, self.status, self.candidates = join(preedit), join(up), [str(c[1]) for c in candidates]
        self.seen.append((now(), self.status, len(candidates)))

    def focus(self):
        self.proxy.FocusIn()
        pump(seconds=.15)

    def leave(self):
        self.proxy.FocusOut()

    def close(self):
        self.proxy.DestroyIC()

    def key(self, name, state=0, release=False):
        symbol, code = KEYS[name]
        taken = bool(self.proxy.ProcessKeyEvent(dbus.UInt32(symbol), dbus.UInt32(code), dbus.UInt32(state),
                                                release, dbus.UInt32(int(now() * 1000) & 0xffffffff)))
        if not taken and not release and not state & (CTRL | ALT) and 0x20 <= symbol < 0x7f:
            self.text += chr(symbol)     # what an application does with a key nobody handled
        return taken

    def tap(self, name, state=0):
        taken = self.key(name, state)
        self.key(name, state, True)
        return taken

    def type(self, letters):
        for letter in letters:
            self.tap(letter)

    def press(self):
        self.key('talk')

    def release(self):
        self.key('talk', ALT, True)
        return now()

    @property
    def clean(self):
        return not (self.candidates or self.status or self.preedit)

    def talk(self, wav, early=0.0, tail=.1):
        """Holds the key, plays the recording in real time, lets go. Returns the release time."""
        self.press()
        assert pump(lambda: self.status, 8), 'never started recording'
        player = play(wav)
        if early:
            pump(seconds=early)
        else:
            pump(lambda: player.poll() is not None, 60)
            pump(seconds=tail)
        return self.release()

    def answer(self, seconds=8):
        return self.candidates[0] if pump(lambda: self.candidates, seconds) else ''


def play(wav):
    return subprocess.Popen(['paplay', '--device=vsink', f'/a/{wav}.wav'], stderr=subprocess.DEVNULL)


def recording():
    """Is anything holding the microphone open?"""
    out = subprocess.run(['pactl', 'list', 'short', 'source-outputs'], capture_output=True, text=True, check=True)
    return bool(out.stdout.strip())


def core():
    """Process id of the live speech core, or None."""
    for path in glob.glob('/proc/[0-9]*/status'):
        try:
            fields = dict(line.rstrip('\n').split(':\t', 1) for line in open(path) if ':\t' in line)
        except OSError:
            continue
        if fields['Name'] == 'rime-flow-voice' and not fields['State'].startswith('Z'):
            return int(fields['Pid'])


def freeze():
    """Stops the core so that the moment between release and result lasts as long as the test needs."""
    os.kill(core(), signal.SIGSTOP)


def thaw():
    os.kill(core(), signal.SIGCONT)


def letters(text):
    return ''.join(c for c in text.lower() if c.isalnum())
