"""Check what route B really commits, in private copies of a deployed Wanxiang directory.

Covers space, digit selection, backspace, Return, both switches, remembering a choice, and
adding and removing personal terms. All words are public or invented.
"""
import argparse
import sys
import re
import tempfile
from pathlib import Path

from rime import BACKSPACE, RETURN, SPACE
from revision_rime import Rime
from workspace import PROJECT, SCHEMA, add_pack, install, private_copy

sys.path.insert(0, str(PROJECT))
from tools.build_pack import build  # noqa: E402
from tools.install import plan  # noqa: E402

TERMS = 'herdr\therdr\t2\nQivora\tqivora\t2\n云翎\tyunling\t2\n析木台\tximutai\t2\n'
GRAMMAR = 'wanxiang-lts-zh-hans.gram'
KEPT = {'nihao': '你好', 'womenquchifan': '我们去吃饭', 'jintiantianqibucuo': '今天天气不错',
        'woaini': '我爱你', 'xianshiqi': '显示器'}


class Typist:
    def __init__(self, rime):
        self.rime, self.sid = rime, rime.session()

    def first(self, keys, n=1):
        for ch in keys:
            self.rime.key(self.sid, ord(ch))
        top = self.rime.candidates(self.sid, n)
        self.rime.clear(self.sid)
        return top

    def commit(self, keys, *last):
        for ch in keys:
            self.rime.key(self.sid, ord(ch))
        for code in last:
            self.rime.key(self.sid, code)
        text = self.rime.commit(self.sid)
        self.rime.clear(self.sid)
        return text

    def pick_then_commit(self, keys, *parts):
        """Choose each of `parts` in turn, then take the first candidate for the rest."""
        for ch in keys:
            self.rime.key(self.sid, ord(ch))
        for part in parts:
            self.rime.key(self.sid, ord(str(self.rime.candidates(self.sid, 6).index(part) + 1)))
        self.rime.key(self.sid, SPACE)
        text = self.rime.commit(self.sid)
        self.rime.clear(self.sid)
        return text

    def option(self, name, value):
        self.rime.option(self.sid, name, value)


def same(what, got, want):
    if got != want:
        raise SystemExit(f'{what}: got {got!r}, expected {want!r}')


def basics(rime, root):
    t = Typist(rime)
    for keys, text in KEPT.items():
        same(keys, t.commit(keys, SPACE), text)
    same('space', t.commit('bangwocheckyixia', SPACE), '帮我 check 一下')
    same('backspace and retype', t.commit('bangwochekkyixia', *[BACKSPACE] * 6, *map(ord, 'ckyixia'), SPACE),
         '帮我 check 一下')
    same('Return keeps the letters', t.commit('bangwocheckyixia', RETURN), 'bangwocheckyixia')
    for keys, part, text in (
            ('qishiyebushibuxingverygoodwanquanshinengyongde', '其实也不是不行', '其实也不是不行 very good 完全是能用的' if (root / GRAMMAR).exists() else
            '其实也不是不行 very good 完全失能用的'),
            ('womenqukanyixia', '我们', '我们去看一下')):
        same(f'rest after picking {part}', t.pick_then_commit(keys, part), text)
    # English and Chinese can be picked separately, in either order.
    same('English first', t.pick_then_commit('wellwoshishiruguokeyi', 'well ', '我试试'), 'well 我试试如果可以')
    same('Chinese first', t.pick_then_commit('bangwocheckyixiadaima', '帮我', ' check ', '一下'), '帮我 check 一下代码')
    for option, off in (('english', 0), ('mixed_input_off', 1), ('ascii_mode', 1)):
        t.option(option, off)
        if any('check' in c for c in t.first('bangwocheckyixia', 10)):
            raise SystemExit(f'{option} does not switch mixed input off')
        t.option(option, 1 - off)
        same(f'{option} switched back', t.first('bangwocheckyixia'), ['帮我 check 一下'])

    # A fallback that is picked leads other sentences next time, also in another session.
    same('before learning', t.first('gpubugouyong', 2), ['光谱不够用', 'GPU 不够用'])
    same('second candidate', t.commit('gpubugouyong', ord('2')), 'GPU 不够用')
    other = Typist(rime)
    same('learned elsewhere', other.first('gpubugouyong'), ['GPU 不够用'])
    # Turning a first candidate down takes it back.
    for _ in range(2):
        rows = other.first('gpubugouyong', 5)
        other.commit('gpubugouyong', ord(str(rows.index('光谱不够用') + 1)))
    same('turned down', other.first('gpubugouyong'), ['光谱不够用'])
    for keys, text in KEPT.items():
        same(keys + ' after learning', other.first(keys), [text])
    if (root / 'mixed-input/learned.tsv').exists():
        raise SystemExit('choices were written to disk without being asked to')


def remembered(rime, root):
    t = Typist(rime)
    t.commit('gpubugouyong', ord('2'))
    same('stored choice', (root / 'mixed-input/learned.tsv').read_text(encoding='utf-8'), 'gpu\t1\n')


def personal(rime, root):
    t = Typist(rime)
    for keys, text in {'wozaiyongherdr': '我在用 herdr', 'qivorayouwenti': 'Qivora 有问题',
                       'dakaiyunling': '打开云翎', 'dakaiyunlingapi': '打开云翎 API',
                       'qingzaiximutaijihe': '请在析木台集合', **KEPT}.items():
        same(keys, t.first(keys), [text])


def without_personal(rime, root):
    t = Typist(rime)
    for keys in ('wozaiyongherdr', 'dakaiyunling', 'dakaiyunlingapi'):
        if any(w in c for c in t.first(keys, 10) for w in ('herdr', '云翎')):
            raise SystemExit(f'{keys}: a removed personal term still appears')


def sentences(rime, root):
    # Sentences only the model puts first, and one with a mistyped key (s for a).
    t = Typist(rime)
    expected = {'xiaomingzaigongyuanlipaobu': '小明在公园里跑步', 'jintiantisnqihenhao': '今天天气很好', **KEPT}
    for keys, text in expected.items():
        same(keys, t.first(keys), [text])
    t.option('sentence_rank_off', 1)
    same('model switched off', len(t.first('xiaomingzaigongyuanlipaobu')), 1)


def run(args, check, terms=None, pack=None, settings='', several=False):
    def engine(lib, root):
        return Rime(lib, root, args.shared)

    with private_copy(args.env) as root:
        if pack:
            add_pack(engine, args.lib, root, pack)
        install(root, 'lua_translator@*mixed_split', plan(terms))
        if several:
            path = root / SCHEMA
            text = path.read_text(encoding='utf-8')
            path.write_text(re.sub(r'(?m)^translator:\n', 'translator:\n  max_sentences: 8\n', text, count=1),
                            encoding='utf-8', newline='\n')
        with (root / SCHEMA).open('a', encoding='utf-8', newline='\n') as f:
            f.write(settings)
        rime = engine(args.lib, root)
        try:
            check(rime, root)
        finally:
            rime.finalize()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--lib', type=Path, help='librime.so or rime.dll; defaults to the DLL under --weasel')
    p.add_argument('--shared', type=Path, help='Rime shared data directory')
    p.add_argument('--env', type=Path, default=Path('.work/env/stock'))
    args = p.parse_args()
    if not args.lib:
        args.lib = args.weasel / 'rime.dll'
    with tempfile.TemporaryDirectory() as tmp:
        terms, pack = Path(tmp) / 'terms.tsv', Path(tmp) / 'mixed_terms.dict.yaml'
        terms.write_text(TERMS, encoding='utf-8', newline='\n')
        pack.write_text(build(TERMS.splitlines())[0], encoding='utf-8', newline='\n')
        run(args, basics)
        run(args, remembered, settings='\nmixed_input:\n  remember: true\n')
        run(args, personal, terms, pack)
        # The sentence model must not trade the user's own names for common words.
        run(args, personal, terms, pack, several=True)
        run(args, without_personal)
        run(args, sentences, several=True)
    print('Commits, switches, learning and personal terms passed.')


if __name__ == '__main__':
    main()
