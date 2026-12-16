"""Install, upgrade, break, repair and remove the plugin in one private copy, with the real engine.

Steps: install the baseline checkout's plugin; try to upgrade while the engine holds its DLL;
upgrade after the engine stops; edit one row of the installed list and restart; restore the
list and restart; uninstall while the DLL is held, then again; uninstall once more. After each
step it prints file digests and what typing gives, and stops at the first unexpected result.
Only synthetic words are used.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path

from personal_common import STOCK, WEASEL, User
from rime import RETURN, SPACE, Rime
from workspace import PROJECT, private_copy

TERMS = 'herdr\therdr\t2\nQivora\tqivora\t2\n云翎\tyunling\t2\n'
CUSTOM = 'patch:\n  mixed_input/remember: true\n'
FILES = ('wanxiang.custom.yaml', 'mixed-input/installed.tsv', 'mixed-input/terms.tsv', 'mixed_terms.dict.yaml',
         'mixed-input/rime_mixed_input.dll', 'mixed-input/learned.tsv', 'build/mixed_terms.table.bin')


def installer(project):
    spec = importlib.util.spec_from_file_location(f'install_{abs(hash(project))}', project / 'tools/install.py')
    sys.path.insert(0, str(project / 'tools'))
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod


def run(f, *args):
    """(exit code or message, output) of an installer call."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = f(*args)
        except SystemExit as e:
            code = str(e.code)
    return code, out.getvalue().strip()


def digests(root):
    return {n: hashlib.sha256((root / n).read_bytes()).hexdigest()[:12] if (root / n).is_file() else None
            for n in FILES}


def typing(rime, learn=False):
    user = User(rime)
    first = {k: user.look(k)[0] for k in ('bangwocheckyixia', 'wozaiyongherdr', 'dakaiqivorashishi', 'nihao',
                                         'dakaiyunling', 'gpubugouyong')}
    first['Return'] = user.press('bangwocheckyixia', RETURN)
    rime.api.RimeSetOption(user.sid, b'mixed_input_off', 1)
    first['switched off'] = user.look('bangwocheckyixia')[0]
    rime.api.RimeSetOption(user.sid, b'mixed_input_off', 0)
    if learn:
        first['picked'] = user.press('gpubugouyong', '2')
    return first


class Steps:
    def __init__(self, root, weasel):
        self.root, self.weasel, self.rime = root, weasel, None

    def start(self, deploy=False):
        self.rime = Rime(self.weasel, self.root)
        if deploy:
            self.rime.deploy()
        return self.rime

    def stop(self):
        if self.rime:
            self.rime.finalize()
            self.rime = None

    def show(self, name, **seen):
        print(json.dumps({'step': name, **seen, 'files': digests(self.root)}, ensure_ascii=False))


def expect(what, got, want):
    if got != want:
        raise SystemExit(f'{what}: got {got!r}, expected {want!r}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--weasel', type=Path, default=WEASEL)
    p.add_argument('--base', type=Path, default=PROJECT / '.work/runs/r3-base',
                   help='baseline checkout with tools/, lua/, private/ and a release build')
    args = p.parse_args()
    old, new = installer(args.base), installer(PROJECT)
    with private_copy(args.env) as root:
        (root / 'wanxiang.custom.yaml').write_text(CUSTOM, encoding='utf-8', newline='\n')
        terms = root.parent / 'terms.tsv'
        terms.write_text(TERMS, encoding='utf-8', newline='\n')
        s = Steps(root, args.weasel)
        s.start(deploy=True)
        before = typing(s.rime)
        s.stop()
        s.show('stock', typing=before)

        s.show('install baseline', result=run(old.install, root, terms))
        held = s.start(deploy=True)
        old_typing = typing(held, learn=True)
        s.show('baseline running', typing=old_typing)
        expect('learned', (root / 'mixed-input/learned.tsv').read_text(encoding='utf-8'), 'gpu\t1\n')
        busy = run(new.install, root, None)
        s.show('upgrade while DLL held', result=busy)
        expect('upgrade while held', 'in use' in str(busy[0]), True)
        s.stop()
        s.show('upgrade after stop', result=run(new.install, root, None))
        s.start(deploy=True)
        good = typing(s.rime)
        s.stop()
        s.show('upgraded', typing=good)
        expect('herdr', good['wozaiyongherdr'], '我在用 herdr')
        expect('pack', good['dakaiyunling'], '打开云翎')
        expect('learning kept', good['gpubugouyong'], 'GPU 不够用')

        installed = root / 'mixed-input/terms.tsv'
        original = installed.read_bytes()
        installed.write_bytes(original.replace(b'herdr\therdr\t2', b'herdr\therdr\t2x'))
        s.show('one row edited', check=run(new.check, root), upgrade=run(new.install, root, None))
        s.start()
        edited = typing(s.rime)
        s.stop()
        s.show('restart after edit', typing=edited)
        expect('edit keeps base mixed input', edited['bangwocheckyixia'], '帮我 check 一下')
        # Without its row, herdr splits the way it does with no list at all.
        expect('edited row skipped', edited['wozaiyongherdr'], '我在用 her Dr')
        expect('other rows kept', edited['dakaiqivorashishi'], good['dakaiqivorashishi'])

        installed.write_bytes(original)
        s.show('list restored', check=run(new.check, root))
        s.start()
        restored = typing(s.rime)
        s.stop()
        s.show('restart after restore', typing=restored)
        expect('restored', restored, good)

        held = s.start()
        typing(held)
        s.show('uninstall while DLL held', result=run(new.uninstall, root))
        s.stop()
        s.show('uninstall again', result=run(new.uninstall, root))
        s.show('uninstall a third time', result=run(new.uninstall, root))
        s.start(deploy=True)
        after = typing(s.rime)
        s.stop()
        s.show('after uninstall', typing=after)
        expect('configuration restored', (root / 'wanxiang.custom.yaml').read_text(encoding='utf-8'), CUSTOM)
        expect('typing restored', {k: v for k, v in after.items() if k != 'gpubugouyong'},
               {k: v for k, v in before.items() if k != 'gpubugouyong'})
    print('lifecycle passed')


if __name__ == '__main__':
    main()
