"""Type into the Rime user directory of an installed Weasel with its own engine. Commits nothing.

    python windows/check.py [plain]

Quit WeaselServer first. `plain` expects the plugin to be gone. This drives the real rime.dll,
the real user directory and the real plugin, but no application window.
"""
import os
import sys
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from typo_rime import RimeLinux  # noqa: E402

EXPECTED = {'bangwocheckyixia': '帮我 check 一下', 'xiaomingzaigongyuanlipaobu': '小明在公园里跑步',
            'jintiantisnqihenhao': '今天天气很好', 'woxiangqubeijing': '我想去北京', 'nihao': '你好'}


def main():
    plain = sys.argv[1:] == ['plain']
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'Software\Rime\Weasel', 0,
                        winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as key:
        weasel = Path(winreg.QueryValueEx(key, 'WeaselRoot')[0])
    rime = RimeLinux(weasel / 'rime.dll', Path(os.environ['APPDATA']) / 'Rime', weasel / 'data', log_level=3)
    session, failed = rime.session(), 0
    for keys, text in EXPECTED.items():
        for ch in keys:
            rime.key(session, ord(ch))
        got = (rime.candidates(session, 1) or [''])[0]
        rime.clear(session)
        good = got == text if not plain or keys == 'nihao' else 'check' not in got
        failed += not good
        print('ok  ' if good else 'FAIL', keys, got)
    sys.stdout.flush()
    # librime with Lua does not always survive interpreter shutdown.
    os._exit(1 if failed else 0)


if __name__ == '__main__':
    main()
