"""Checks lua/mixed_voice.lua in a real Rime engine: the views the Windows voice frontend writes,
the F24 that asks Rime to read them, and keys typed meanwhile.

    python -B -X utf8 eval/voice_rime.py [--user %APPDATA%\\Rime] [--library rime.dll]

Works on a copy of a deployed Wanxiang user directory with this checkout's Lua files; the live
directory, its learning records and Weasel are not touched.
"""
import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', type=Path, default=Path(os.environ.get('APPDATA', '')) / 'Rime')
    parser.add_argument('--library', type=Path, default=default_library())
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

        def show(text):
            (exchange / 'view').write_text(text, encoding='utf-8', newline='\n')
            accepted = rime.key(sid, F24)
            rime.api.process_key(sid, F24, RELEASE)
            return accepted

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
