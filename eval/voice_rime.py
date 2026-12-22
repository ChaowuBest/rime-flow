"""Checks lua/mixed_voice.lua in a real Rime engine: the views the Windows voice frontend writes,
the F24 that asks Rime to read them, and keys typed meanwhile.

    python -B -X utf8 eval/voice_rime.py [--user %APPDATA%\\Rime] [--library rime.dll]

Works on a copy of a deployed Wanxiang user directory with this checkout's Lua files; the live
directory, its learning records and Weasel are not touched.
"""
import argparse
import ctypes as c
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
from revision_rime import RELEASE, Rime, default_library  # noqa: E402

F24, SHIFT_L = 0xffd5, 0xffe1


def view(id, op, cursor, preedit, *candidates):
    return '\n'.join(['rime-flow-voice 1', str(id), op, str(cursor), preedit, *candidates, 'end', ''])


def protect(text, purpose=b'rime-flow-voice/view/v1'):
    """Produce the Windows frontend's current-user envelope for this synthetic view."""
    class Blob(c.Structure):
        _fields_ = [('size', c.c_uint32), ('data', c.c_void_p)]

    raw = text.encode('utf-8')
    data = Blob(len(raw), c.cast(c.c_char_p(raw), c.c_void_p))
    entropy = Blob(len(purpose), c.cast(c.c_char_p(purpose), c.c_void_p))
    out = Blob()
    if not c.windll.crypt32.CryptProtectData(c.byref(data), None, c.byref(entropy), None, None,
                                            1, c.byref(out)):
        raise c.WinError()
    try:
        return c.string_at(out.data, out.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(out.data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', type=Path, default=Path(os.environ.get('APPDATA', '')) / 'Rime')
    parser.add_argument('--library', type=Path, default=default_library())
    parser.add_argument('--plugin', type=Path, help='test this rime_mixed_input.dll instead of the installed copy')
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix='voice-rime-'))
    shadow = work / 'user'
    for name in ('build', 'lua', 'opencc', 'mixed-input', 'dicts'):
        if (args.user / name).is_dir():
            shutil.copytree(args.user / name, shadow / name, ignore=shutil.ignore_patterns('*.userdb'))
    for path in args.user.glob('*.gram'):
        shutil.copyfile(path, shadow / path.name)
    for name in ('mixed_hooks.lua', 'mixed_voice.lua'):
        shutil.copyfile(ROOT / 'lua' / name, shadow / 'lua' / name)
    if args.plugin:
        shutil.copyfile(args.plugin, shadow / 'mixed-input' / 'rime_mixed_input.dll')
    exchange = work / 'local' / 'rime-flow' / 'voice'
    exchange.mkdir(parents=True)
    os.environ['LOCALAPPDATA'] = str(work / 'local')  # read by the Lua module when it loads

    failures = []

    def check(name, ok, detail=''):
        print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  {detail}'))
        if not ok:
            failures.append(name)

    rime = Rime(args.library, shadow)
    try:
        sid = rime.session()

        def deliver(payload):
            (exchange / 'view').write_bytes(payload)
            accepted = rime.key(sid, F24)
            rime.api.process_key(sid, F24, RELEASE)
            return accepted

        def show(text):
            return deliver(protect(text))

        sample = view(9, 'show', 0, '拒绝', '拒绝')
        for name, payload in [('legacy plaintext', sample.encode()),
                              ('wrong purpose', protect(sample, b'other')),
                              ('truncated envelope', protect(sample)[:-8]),
                              ('wrong format', protect('unrelated data'))]:
            deliver(payload)
            check(f'{name} ignored', not rime.context(sid)['input'] and not (exchange / 'ack').exists())

        check('F24 is taken', show(view(1, 'show', -1, '正在听…')))
        ctx = rime.context(sid)
        check('status shows as the input', ctx['preedit'].startswith('正在听…') and not ctx['candidates'], ctx)
        check('the view is acknowledged', (exchange / 'ack').read_text() == '1')

        show(view(1, 'show', 0, '帮我 check 一下', '帮我 check 一下'))
        ctx = rime.context(sid)
        check('sentence is the one candidate', ctx['candidates'] == ['帮我 check 一下'] and ctx['highlighted'] == 0, ctx)

        show(view(1, 'show', 1, '帮我〔check〕一下', 'check', 'Check', 'cheque'))
        ctx = rime.context(sid)
        check('a word shows its replacements', ctx['candidates'] == ['check', 'Check', 'cheque']
              and ctx['highlighted'] == 1 and ctx['preedit'].startswith('帮我〔check〕一下'), ctx)

        show(view(1, 'commit', -1, '帮我 Check 一下'))
        check('commit puts the text in', rime.commit(sid) == '帮我 Check 一下')
        check('and ends the composition', not rime.context(sid)['input'])
        show(view(1, 'commit', -1, '帮我 Check 一下'))
        check('a second F24 commits nothing more', rime.commit(sid) is None)

        show(view(2, 'show', 0, '你好', '你好'))
        rime.key(sid, SHIFT_L)
        rime.api.process_key(sid, SHIFT_L, RELEASE)
        check('a modifier leaves the view', rime.context(sid)['candidates'] == ['你好'])
        rime.key(sid, 'n')
        ctx = rime.context(sid)
        check('typing ends the view and types', ctx['input'] == 'n' and '你好' not in ctx['preedit'], ctx)
        rime.clear(sid)

        show(view(3, 'show', 0, '早上好', '早上好'))
        show(view(3, 'clear', -1, ''))
        check('clear ends the view', not rime.context(sid)['input'])
        show(view(4, 'commit', -1, '不该上屏'))
        check('commit of a session not shown does nothing', rime.commit(sid) is None)

        for k in 'nihao':
            rime.key(sid, k)
        rime.key(sid, 'space')
        check('pinyin still works', rime.commit(sid) == '你好')
    finally:
        rime.finalize()
        shutil.rmtree(work, ignore_errors=True)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
