"""Drives the installed Windows frontend in a real window with a scripted core. Takes the focus.

    python -B -X utf8 voice/windows/tests/gui.py [path\\to\\rime-flow-voice-win.exe]

It types into its own Tk window with SendInput for about ten seconds, so do not use the
keyboard meanwhile. A running frontend is stopped for the test and started again afterwards.
Cases: hold, release, confirm with Space puts the sentence in; moving the focus away while the
candidate shows puts nothing in and tells the core `reject`; Escape cancels while recognizing.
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


def key(vk, up=False, extended=False):
    flags = (2 if up else 0) | (1 if extended else 0)
    event = INPUT(type=1, ki=KEYBDINPUT(wVk=vk, dwFlags=flags))
    assert user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) == 1


def tap(vk):
    key(vk); key(vk, up=True)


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
    (appdata / 'rime-flow' / 'voice.ini').write_text(f'TriggerKey=RAlt\nCore={wrapper}\n', encoding='utf-8')

    was_running = EXE.name.lower() in subprocess.run(['tasklist'], capture_output=True, text=True).stdout.lower()
    subprocess.run(['taskkill', '/F', '/IM', EXE.name], capture_output=True)
    frontend = subprocess.Popen([str(EXE)], env=dict(os.environ, APPDATA=str(appdata)))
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
        window.lift(); window.attributes('-topmost', True); window.focus_force(); widget.focus_set(); pump(0.4)

    def check(name, ok, detail=''):
        print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
        if not ok:
            failures.append(name)

    try:
        pump(1.5)  # frontend starts its core
        focus(entry)
        key(0xA5, extended=True); pump(0.4)
        check('partial shows while held', panel_visible())
        key(0xA5, up=True, extended=True); pump(0.8)
        check('candidate shows after release', panel_visible())
        tap(0x20); pump(0.5)
        check('space commits the sentence', entry.get() == SENTENCE, repr(entry.get()))
        check('panel hidden after commit', not panel_visible())

        entry.delete(0, 'end'); focus(entry)
        key(0xA5, extended=True); pump(0.3); key(0xA5, up=True, extended=True); pump(0.8)
        focus(other)  # focus moves to another window
        tap(0x20); pump(0.4)
        check('focus change drops the candidate', entry.get() == '' and other.get() == ' ',
              repr((entry.get(), other.get())))
        lines = log.read_text(encoding='utf-8').splitlines()
        check('core told reject', 'reject\t2' in lines, repr(lines))

        other.delete(0, 'end'); focus(entry)
        key(0xA5, extended=True); pump(0.2); tap(0x1B); key(0xA5, up=True, extended=True); pump(0.6)
        lines = log.read_text(encoding='utf-8').splitlines()
        check('escape cancels while recording', 'cancel\t3' in lines and not panel_visible(), repr(lines))
        check('escape kept from the application', entry.get() == '')
    finally:
        root.destroy()
        frontend.kill()
        if was_running:
            subprocess.Popen([str(EXE)], creationflags=subprocess.DETACHED_PROCESS)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
