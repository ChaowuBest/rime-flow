"""Drives the installed Windows frontend in a real window with a scripted core. Takes the focus.

    python -B -X utf8 voice/windows/tests/gui.py [path\\to\\rime-flow-voice-win.exe]

It types into its own Tk windows with SendInput for about half a minute, so do not use the
keyboard meanwhile. A running frontend is stopped for the test and started again afterwards.

First the frontend runs with LOCALAPPDATA pointing elsewhere, so Rime never answers its F24 and
it draws its own window:
hold, release, confirm with Space puts the sentence in; moving the focus away while the
candidate shows puts nothing in and tells the core `reject`; Escape cancels while recognizing.
Then it runs as installed with the Chinese layout and Weasel (lua/mixed_voice.lua installed),
and the live preview stays out of the input until the final candidate goes to Weasel.
Space commits through Rime, the arrows replace a word, Backspace drops one,
and typing on drops the candidate.
"""
import ctypes, ctypes.wintypes as wt, os, pathlib, subprocess, sys, tempfile, textwrap, time, tkinter as tk

user32 = ctypes.WinDLL('user32', use_last_error=True)
EXE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                   pathlib.Path(os.environ['LOCALAPPDATA']) / 'rime-flow' / 'voice' / 'rime-flow-voice-win.exe')
SENTENCE = '帮我 check 一下'

CORE = r'''
import sys, time
log = open(sys.argv[-1], 'a', encoding='utf-8')
def say(*fields):
    sys.stdout.write('\t'.join(fields) + '\n'); sys.stdout.flush()
say('ready', '0', '')
for line in sys.stdin:
    log.write(line); log.flush()
    verb, sid = line.rstrip('\n').split('\t')[:2]
    if verb == 'start':
        say('recording', sid, ''); say('partial', sid, '帮我')
    elif verb == 'stop':
        time.sleep(0.2)
        say('final', sid, 'SENTENCE')
        say('choices', sid, '帮我\t \tcheck\x1fCheck\t \t一下')
'''.replace('SENTENCE', SENTENCE)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD), ('time', wt.DWORD),
                ('dwExtraInfo', ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [('ki', KEYBDINPUT), ('pad', ctypes.c_byte * 32)]
    _anonymous_ = ('u',)
    _fields_ = [('type', wt.DWORD), ('u', _U)]


def key(vk, up=False, extended=False, extra=0):
    if not up:
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
        if pid.value != os.getpid():
            raise RuntimeError('test lost focus; refusing to type into another application')
    flags = (2 if up else 0) | (1 if extended else 0)
    event = INPUT(type=1, ki=KEYBDINPUT(wVk=vk, dwFlags=flags, dwExtraInfo=extra))
    assert user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) == 1


def tap(vk):
    key(vk); key(vk, up=True)


class GUID(ctypes.Structure):
    _fields_ = [('a', wt.DWORD), ('b', wt.WORD), ('c', wt.WORD), ('d', ctypes.c_ubyte * 8)]

    def __init__(self, text=None):
        super().__init__()
        if text:
            ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(self))


WEASEL = ('{A3F4CDED-B1E9-41EE-9CA6-7B4D0DE6CB0A}', '{3D02CAB6-2B8E-4781-BA20-1C9267529467}')


def input_method(weasel):
    """Picks this process's input method through the Text Services Framework: Weasel, or the
    plain US layout. Switching the keyboard layout alone leaves an active text service in place."""
    ctypes.oledll.ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED; S_FALSE when done
    manager = ctypes.c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(
        ctypes.byref(GUID('{33C53A50-F456-4884-B049-85FD643ECFED}')), None, 1,  # TF_InputProcessorProfiles
        ctypes.byref(GUID('{71C6E74C-0F28-11D8-A82A-00065B84435C}')), ctypes.byref(manager))  # ITfInputProcessorProfileMgr
    vtable = ctypes.cast(ctypes.cast(manager, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    activate = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.DWORD, wt.WORD, ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.c_void_p, wt.DWORD)(vtable[3])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
    for_process = 0x10000000
    if weasel:
        clsid, profile = GUID(WEASEL[0]), GUID(WEASEL[1])
        result = activate(manager, 1, 0x0804, ctypes.byref(clsid), ctypes.byref(profile), None, for_process)
    else:
        none = GUID()
        result = activate(manager, 2, 0x0409, ctypes.byref(none), ctypes.byref(none), 0x04090409, for_process)
    release(manager)
    return result >= 0


def acknowledged():
    """The last session lua/mixed_voice.lua showed in Rime."""
    path = pathlib.Path(os.environ['LOCALAPPDATA']) / 'rime-flow' / 'voice' / 'ack'
    return path.read_text(encoding='utf-8') if path.is_file() else ''


def panel_visible():
    panel = user32.FindWindowW('RimeFlowVoicePanel', None)
    return bool(panel) and bool(user32.IsWindowVisible(panel))


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix='rfv-gui-'))
    (work / 'core.py').write_text(CORE, encoding='utf-8')
    log = work / 'core.log'
    wrapper = work / 'core.cmd'
    wrapper.write_text(f'@"{sys.executable}" -X utf8 "{work / "core.py"}" %* "{log}"\r\n', encoding='utf-8')
    appdata = work / 'appdata'
    (appdata / 'rime-flow').mkdir(parents=True)
    settings = appdata / 'rime-flow' / 'voice.ini'
    settings.write_text(f'# test\nTriggerKey=RAlt\nCore={wrapper}\n', encoding='utf-8')

    was_running = EXE.name.lower() in subprocess.run(['tasklist'], capture_output=True, text=True).stdout.lower()
    subprocess.run(['taskkill', '/F', '/IM', EXE.name], capture_output=True)

    def start(**env):
        return subprocess.Popen([str(EXE)], env=dict(os.environ, APPDATA=str(appdata), **env))

    frontend = start(LOCALAPPDATA=str(work / 'local'))
    root = tk.Tk(); root.title('rfv-gui'); root.geometry('500x120+200+200')
    entry = tk.Entry(root, font=('Segoe UI', 14)); entry.pack(fill='x', padx=10, pady=10)
    # Tk moves focus between its entries without telling Windows, so the second field lives in
    # a window of its own: that move is one every application reports.
    other_window = tk.Toplevel(root); other_window.geometry('300x60+200+380')
    other = tk.Entry(other_window); other.pack(fill='x', padx=10, pady=10)
    failures = []

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            root.update(); time.sleep(0.02)

    def focus(widget):
        window = widget.winfo_toplevel()
        window.lift(); window.attributes('-topmost', True); pump(0.1)
        # Windows refuses the foreground to a process the user has not just typed into; sharing
        # the input state with the current foreground thread lifts that for this one call.
        current = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        me = ctypes.windll.kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(me, current, True)
        user32.SetForegroundWindow(int(window.wm_frame(), 16))
        user32.AttachThreadInput(me, current, False)
        window.focus_force(); widget.focus_set(); pump(0.4)

    def check(name, ok, detail=''):
        if not ok:
            detail = f'{detail} ack={acknowledged()!r} log={log.read_text(encoding="utf-8").splitlines()[-4:]!r}'
        print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if not ok else ''))
        if not ok:
            failures.append(name)

    def session(*between, wait=0.8):
        key(0xA5, extended=True); pump(0.3)
        for vk in between:
            tap(vk); pump(0.1)
        key(0xA5, up=True, extended=True); pump(wait)

    def exposed_alt(name):
        # OWN_INPUT bypasses the hook, just as a press before hook installation would.
        # Always undo the press even when testing an older, broken executable.
        own = 0x52465643
        assert not user32.GetAsyncKeyState(0xA5) & 0x8000
        try:
            key(0xA5, extended=True, extra=own); time.sleep(0.1)
            assert user32.GetAsyncKeyState(0xA5) & 0x8000
            key(0xA5, up=True, extended=True); time.sleep(0.1)
            check(name, not user32.GetAsyncKeyState(0xA5) & 0x8000)
        finally:
            if user32.GetAsyncKeyState(0xA5) & 0x8000:
                key(0xA5, up=True, extended=True, extra=own); time.sleep(0.1)
            # Discard WM_SYSKEYDOWN/UP in this test thread before Tk opens its system menu.
            msg = wt.MSG()
            while user32.PeekMessageW(ctypes.byref(msg), None, 0x104, 0x105, 1):
                pass

    try:
        pump(1.5)  # frontend starts its core
        if not input_method(weasel=False):
            check('US layout available', False)
            return 1
        focus(entry)
        key(0xA5, extended=True); pump(1.0)
        check('partial shows while held', panel_visible())
        key(0xA5, up=True, extended=True); pump(0.8)
        check('candidate shows after release', panel_visible())
        tap(0x20); pump(0.5)
        check('space commits the sentence', entry.get() == SENTENCE, repr(entry.get()))
        check('panel hidden after commit', not panel_visible())

        entry.delete(0, 'end'); focus(entry)
        session(wait=1.0)
        focus(other)  # focus moves to another window
        tap(0x20); pump(0.4)
        check('focus change drops the candidate', entry.get() == '' and other.get() == ' ',
              repr((entry.get(), other.get())))
        lines = log.read_text(encoding='utf-8').splitlines()
        check('core told reject', 'reject\t2' in lines, repr(lines))

        other.delete(0, 'end'); focus(entry)
        session(0x1B, wait=0.6)
        lines = log.read_text(encoding='utf-8').splitlines()
        check('escape cancels while recording', 'cancel\t3' in lines and not panel_visible(), repr(lines))
        check('escape kept from the application', entry.get() == '')

        session(wait=1.0)
        for vk in (0x27, 0x27, 0x08, 0x32):  # drop check and select Check by number
            tap(vk); pump(0.2)
        tap(0x0D); pump(0.5)
        check('number restores dropped word', entry.get() == '帮我 Check 一下')
        entry.delete(0, 'end')
        session(wait=1.0)
        try:
            key(0xA2); tap(0x31)
        finally:
            key(0xA2, up=True)
        pump(0.4)
        check('Ctrl+1 is not a voice commit', not panel_visible() and entry.get() == '')

        exposed_alt('unmatched right Alt release reaches Windows')
        key(0xA5, extended=True); pump(0.6)
        check('recording starts after unmatched release', panel_visible())
        exposed_alt('right Alt release clears a leaked repeat while recording')

        def toggle():
            hwnd = user32.FindWindowW('RimeFlowVoice', '行云语音')
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            assert pid.value == frontend.pid
            user32.SendMessageW(hwnd, 0x111, 3, 0)  # WM_COMMAND, MENU_ENABLED

        session()
        toggle()
        pump(0.2)
        tap(0x20); pump(0.2)
        check('disable drops candidate and passes space', not panel_visible() and entry.get() == ' ')
        entry.delete(0, 'end')
        check('disable preserves settings', settings.read_text(encoding='utf-8') ==
              f'# test\nTriggerKey=RAlt\nCore={wrapper}\nEnabled=False\n')
        frontend.kill(); frontend.wait()
        frontend = start(LOCALAPPDATA=str(work / 'local'))
        pump(1.5)
        focus(entry)
        try:
            key(0xA5, extended=True); time.sleep(0.1)
            check('disabled after restart passes trigger', bool(user32.GetAsyncKeyState(0xA5) & 0x8000))
        finally:
            key(0xA5, up=True, extended=True)
        toggle()
        focus(entry)
        key(0xA5, extended=True); pump(0.6)
        try:
            check('enable starts speech without restart', panel_visible())
            toggle()
            key(0xA5, extended=True); pump(0.1)
            check('disable drops recording and keeps held repeat', not panel_visible() and
                  not user32.GetAsyncKeyState(0xA5) & 0x8000)
        finally:
            key(0xA5, up=True, extended=True)
        toggle()

        frontend.kill(); frontend.wait()
        log.write_text('', encoding='utf-8')
        frontend = start()
        pump(1.5)
        if not input_method(weasel=True):
            check('Weasel available', False)
            return 1
        entry.delete(0, 'end'); focus(entry)
        key(0xA5, extended=True); pump(0.6)
        check('live preview is not a Rime candidate', panel_visible() and acknowledged() != '1'
              and entry.get() == '')
        key(0xA5, up=True, extended=True)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and (acknowledged() != '1' or panel_visible()):
            pump(0.02)
        check('Rime shows the candidate', acknowledged() == '1' and not panel_visible(),
              repr(panel_visible()))
        tap(0x20); pump(0.6)
        check('space commits through Rime', entry.get() == SENTENCE, repr(entry.get()))

        entry.delete(0, 'end'); focus(entry)
        session()
        for vk in (0x27, 0x27, 0x28):  # Right to 帮我, Right to check, Down to Check
            tap(vk); pump(0.2)
        tap(0x0D); pump(0.6)
        check('a word replaced in Weasel', entry.get() == '帮我 Check 一下', repr(entry.get()))

        entry.delete(0, 'end'); focus(entry)
        session()
        for vk in (0x27, 0x27, 0x08):  # Right to 帮我, Right to check, Backspace drops it
            tap(vk); pump(0.2)
        tap(0x0D); pump(0.6)
        check('backspace drops a word in Weasel', entry.get() == '帮我  一下', repr(entry.get()))

        entry.delete(0, 'end'); focus(entry)
        session()
        tap(0x4E); pump(0.4)  # n: the user types on
        lines = log.read_text(encoding='utf-8').splitlines()
        check('typing drops the candidate', SENTENCE not in entry.get() and 'reject\t4' in lines,
              repr((entry.get(), lines[-2:])))
        tap(0x1B); pump(0.3)
    finally:
        root.destroy()
        frontend.kill()
        if was_running:
            subprocess.Popen([str(EXE)], creationflags=subprocess.DETACHED_PROCESS)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
