"""Import, check in unseen sentences, choose again, undo and restore, with invented data only.

One private Rime copy lives through several engine starts. Every step asserts what the
candidates are, so a pass means the real engine showed them.
"""
import argparse
import hashlib
import tempfile
from pathlib import Path

from personal_common import REMEMBER, SPACE, STOCK, WEASEL, User, counts, patched
from rime import Rime
from run import variant_files
from workspace import PROJECT, SCHEMA, add_pack, install, private_copy

from tools.profile_terms import CHOICES, PACK, TERMS, Profile, Refused, init, plan_add, plan_restore, plan_undo, show

SOURCES = {
    'ih': ('history.csv', 'word,timestamp_raw,input_count\n云翎,20,3\n云铃,30,1\n'),
    'dict': ('words.dict.yaml', '---\nname: demo\n...\n云翎\tyún líng\t4\n沐桥\tmù qiáo\t2\nReact\treact\t3\n'),
    'userdb': ('snapshot.txt', '#@/db_type\tuserdb\nmu qiao \t沐桥\tc=-2 d=0\n'),
    'notes': ('notes.md', 'Use `herdr`, then `herdr` again. `react` and `react` are typos, `k8s` and `k8s` too.\n'),
}
# None of these sentences is ever committed, so they only show what carries over.
LOOK = ('wozaiyongherdr', 'herdrdewendanghenqingchu', 'zhegereactyoubug', 'dakaiyunling', 'yunlingapiyouwenti',
        'gpuzhanyongtaigao', 'gpuyouwenti', 'zgzmy', 'womenquchifan')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--policy', default='stock')
    args = p.parse_args()
    with private_copy(args.env) as root, tempfile.TemporaryDirectory() as tmp:
        init(root)
        profile = Profile(root)

        def wire():
            install(root, *variant_files('b1', None))
            (root / 'lua/mixed_split.lua').write_text(patched(args.policy), encoding='utf-8', newline='\n')
            with (root / SCHEMA).open('a', encoding='utf-8', newline='\n') as f:
                f.write(REMEMBER)

        def visit(title, work=None):
            """One engine run: optionally do something, then look at every sentence."""
            rime = Rime(WEASEL, root)
            try:
                user = User(rime)
                if work:
                    work(user)
                seen = {k: user.look(k)[:3] for k in LOOK}
            finally:
                rime.finalize()
            print(f'\n== {title}\n   choices on disk: {counts(root)}')
            for k, page in seen.items():
                print(f'   {k:<26} {" | ".join(page)}')
            return seen

        def apply(plan):
            changes, entry = plan[:2]
            return entry['id'], profile.save(changes, entry, profile.version())

        def check(name, ok):
            if not ok:
                raise SystemExit(f'FAILED: {name}')
            print(f'   ok: {name}')

        def redeploy():
            rime = Rime(WEASEL, root)
            rime.deploy()
            rime.finalize()
            # A deploy may rebuild the compiled schema that install() edits in private copies.
            if '@*mixed_split' not in (root / SCHEMA).read_text(encoding='utf-8'):
                wire()

        sources = []
        for kind, (name, text) in SOURCES.items():
            (Path(tmp) / name).write_text(text, encoding='utf-8', newline='\n')
            sources.append((kind, Path(tmp) / name))
        plan = plan_add(profile, sources)
        print('== preview of the invented sources')
        for r in plan[2]:
            print(f"   {r['result']:<9} {r['word']:<7} {r['source']:<24} {r['reason']}")

        # Compile an empty pack first, so that later steps only have to redeploy.
        empty = Path(tmp) / PACK
        empty.write_text('---\nname: mixed_terms\nversion: "1"\nsort: by_weight\n...\n占位词甲\tzhàn wèi cí jiǎ\t1\n',
                         encoding='utf-8', newline='\n')
        add_pack(Rime, WEASEL, root, empty)
        wire()
        before = visit('1. before importing anything')

        apply(plan)
        redeploy()
        imported = visit('2. after importing; no sentence was taught')
        check('herdr appears in two unseen sentences', imported[LOOK[0]][0] == '我在用 herdr'
              and imported[LOOK[1]][0].startswith('herdr '))
        check('React keeps its capital', 'React' in imported[LOOK[2]][0])
        check('云翎 comes first and 云铃 stays reachable', imported[LOOK[3]][0] == '打开云翎'
              and before[LOOK[3]][0] != '打开云翎')
        check('GPU is still the second choice', imported[LOOK[5]][0] == before[LOOK[5]][0] == '光谱占用太高')

        def choose(user):
            user.press('gpubugouyong', '2')
            user.press('zheshimyproject', SPACE)
            try:
                apply(plan_undo(profile, 'gpu', 'both'))
            except Refused as e:
                print(f'\n   undo while the engine runs -> {e}')
            else:
                raise SystemExit('FAILED: undo must be refused while the engine runs')

        chosen = visit('3. after picking "GPU 不够用" once and accepting "这是 my project" once', choose)
        check('the choice of GPU carries over to two other sentences',
              chosen[LOOK[5]][0] == 'GPU 占用太高' and chosen[LOOK[6]][0] == 'GPU 有问题')
        harmed = chosen['zgzmy'][0] != before['zgzmy'][0]
        print(f'   counterexample: zgzmy went from {before["zgzmy"][0]} to {chosen["zgzmy"][0]}' if harmed
              else '   this policy avoids the counterexample zgzmy')

        saved = {n: (root / n).read_bytes() for n in (TERMS, CHOICES, PACK)}
        others = {f: hashlib.sha256(f.read_bytes()).digest() for f in root.rglob('*')
                  if f.is_file() and 'mixed-input' not in f.parts and f.name != PACK}
        undone = [apply(plan_undo(profile, w, 'both'))[0] for w in ['gpu', 'react', 'herdr', '云翎'] + ['my'] * harmed]
        check('undoing changed no unrelated file', all(hashlib.sha256(f.read_bytes()).digest() == h for f, h in others.items()))
        print('   ', show(profile, 'React'))
        redeploy()
        after = visit('4. after undoing gpu, react, herdr, 云翎' + ' and my' * harmed)
        same = [k for k in LOOK if 'yunling' not in k]
        check('the other candidates are those from before the import', all(after[k] == before[k] for k in same))
        check('云翎 is gone; 云铃, which was not undone, leads', after[LOOK[3]][0] == '打开云铃')

        for entry in reversed(undone):
            apply(plan_restore(profile, entry))
        check('restoring returns the lists byte for byte', saved == {n: (root / n).read_bytes() for n in saved})
        redeploy()
        check('restoring returns every candidate', visit('5. after restoring') == chosen)
    print('\nImport, carry-over, choice, undo and restore passed.')


if __name__ == '__main__':
    main()
