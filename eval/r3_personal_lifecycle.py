"""One private profile through damage, hand edits, undo, repair and restart, with invented words.

Prints each step and exits 1 at the first one that is not as expected. The engine is started
anew at every step, as a redeploy would.
"""
import argparse
import sys
import tempfile
from pathlib import Path

from r3_personal_common import PROJECT, REMEMBER, SCHEMA, STOCK, WEASEL, User, install, patched, private_copy, variant_files
from rime import Rime

from tools.profile_terms import CHOICES, TERMS, Profile, Refused, init, plan_add, plan_restore, plan_undo

LOOK = ('wozaiyongherdr', 'bangwocheckyixia', 'nihao', 'gpuyouwenti', 'dakaiqivorashishi')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    args = p.parse_args()
    failed = []
    with private_copy(args.env) as root, tempfile.TemporaryDirectory() as tmp:
        init(root)
        profile = Profile(root)
        install(root, *variant_files('b1', None))
        (root / 'lua/mixed_split.lua').write_text(patched('common'), encoding='utf-8', newline='\n')
        with (root / SCHEMA).open('a', encoding='utf-8', newline='\n') as f:
            f.write(REMEMBER)

        def visit(work=None):
            rime = Rime(WEASEL, root)
            try:
                user = User(rime)
                if work:
                    work(user)
                return {k: user.look(k)[0] for k in LOOK}
            finally:
                rime.finalize()

        def check(name, ok, detail=''):
            print(('ok   ' if ok else 'FAIL ') + name, detail, flush=True)
            if not ok:
                failed.append(name)

        def apply(plan):
            changes, entry = plan[:2]
            profile.save(changes, entry, profile.version())
            return entry['id']

        notes = Path(tmp) / 'notes.md'
        notes.write_text('`herdr` `herdr` `Qivora` `Qivora`\n', encoding='utf-8', newline='\n')
        apply(plan_add(profile, [('notes', notes)]))
        good = visit(lambda user: user.press('gpubugouyong', '2'))
        check('imported names and one choice work', good['wozaiyongherdr'] == '我在用 herdr' and good['gpuyouwenti'] == 'GPU 有问题', good)

        terms = root / TERMS
        before = terms.read_bytes()
        edited = before + 'my own note without tabs\n'.encode()
        terms.write_bytes(edited)
        check('a hand edit that breaks one row changes no candidate', visit() == good)
        check('the plugin leaves the edited file alone', terms.read_bytes() == edited)

        # The trial tool may refuse while another row is damaged, as long as it writes nothing.
        entry = None
        try:
            entry = apply(plan_undo(profile, 'herdr', 'term'))
            check('undo beside a damaged row keeps that row', b'my own note' in terms.read_bytes()
                  and 'herdr' not in visit()['wozaiyongherdr'])
        except Refused as e:
            check('undo beside a damaged row is refused without writing', terms.read_bytes() == edited, f'({e})')
        if entry:
            apply(plan_restore(profile, entry))
            check('restoring returns the edited file byte for byte', terms.read_bytes() == edited)

        terms.write_bytes(b'\xff\xfe' + before)
        broken = visit()
        check('an unreadable list keeps basic input and choices', broken['bangwocheckyixia'] == good['bangwocheckyixia']
              and broken['gpuyouwenti'] == good['gpuyouwenti'], broken)
        terms.write_bytes(before)
        check('repairing the file restores every candidate at the next start', visit() == good)
        entry = apply(plan_undo(profile, 'gpu', 'choices'))
        check('undoing a choice removes only that choice', visit() == {**good, 'gpuyouwenti': '光谱有问题'})
        apply(plan_restore(profile, entry))
        check('restoring the choice restores every candidate', visit() == good and (root / CHOICES).exists())

        english = root / 'mixed-input/english.tsv'
        english.write_bytes(english.read_bytes() + b'broken row\n')
        off = visit()
        check('a damaged base list still turns mixed input off, Chinese stays', 'check' not in off['bangwocheckyixia'] and off['nihao'] == '你好')
    sys.exit(bool(failed))


if __name__ == '__main__':
    main()
