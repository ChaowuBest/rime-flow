"""Interruption drill on the riskiest write: importing terms into a throwaway trial profile.

The import process is stopped (os._exit) right after the term list landed and before the journal,
its receipt, was written; then the work is continued twice. The first continuation must finish
the import, the second must change nothing. A second run stops before the term list is written:
the continuation drops the pending record and the original command still works. Prints the
digests of the profile files at every step and exits 1 when an expectation fails.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from tools.profile_terms import JOURNAL, TERMS, init  # noqa: E402
from tools.import_terms import PENDING  # noqa: E402

# Runs one import_terms command; with STOP set, exits hard just before writing that file.
CHILD = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import tools.profile_terms as pt
import tools.import_terms as it
stop = sys.argv[2]
real = pt.write
def write(path, text):
    if stop and path.name == stop:
        os._exit(9)
    real(path, text)
pt.write = write
sys.exit(it.main(sys.argv[3:]))
'''


def run(stop, *argv):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', CHILD, str(PROJECT), stop, *map(str, argv)],
                       capture_output=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout + r.stderr


def digests(root):
    out = {}
    for name in (TERMS, JOURNAL, PENDING):
        path = root / name
        out[name.split('/')[-1]] = hashlib.sha256(path.read_bytes()).hexdigest()[:12] if path.exists() else None
    return out


def main():
    failed, log = [], []

    def step(name, ok, **seen):
        log.append({'step': name, 'ok': ok, **seen})
        print(('ok   ' if ok else 'FAIL ') + name, json.dumps(seen, ensure_ascii=False), flush=True)
        if not ok:
            failed.append(name)

    for stop in (Path(JOURNAL).name, Path(TERMS).name):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root = tmp / 'user'
            (root / 'build').mkdir(parents=True)
            (root / 'build/wanxiang.schema.yaml').write_text('x')
            init(root)
            a = tmp / 'a.md'
            a.write_text('`herdr` `herdr` `Qivora` `Qivora`\n', encoding='utf-8')
            b = tmp / 'b.tsv'
            b.write_text('herdr\therdr\t3\nzellij\tzellij\t2\n', encoding='utf-8')
            code, out = run('', 'add', root, '--notes', a)
            code, out = run('', 'add', root, '--notes', a, '--write', re.search(r'--write (\w+)', out).group(1))
            token = re.search(r'--write (\w+)', run('', 'add', root, '--terms', b)[1]).group(1)
            start = digests(root)
            code, out = run(stop, 'add', root, '--terms', b, '--write', token)
            cut = digests(root)
            step(f'stop before {stop}: the process died', code == 9, exit=code, files=cut)
            code, out = run('', 'sources', root)
            first = digests(root)
            if stop == Path(JOURNAL).name:
                step('first continuation finishes the import', 'was finished' in out and first[Path(PENDING).name] is None
                     and first['terms.tsv'] == cut['terms.tsv'] and first['trial-journal.json'] != cut['trial-journal.json'],
                     output=out.splitlines()[:1], files=first)
            else:
                step('first continuation drops the pending record', 'not written; dropped' in out and first == {**start},
                     output=out.splitlines()[:1], files=first)
            code, out = run('', 'add', root, '--terms', b, '--write', token)
            second = digests(root)
            if stop == Path(JOURNAL).name:
                step('second continuation changes nothing', code != 0 and second == first, exit=code,
                     output=out.strip().splitlines()[-1:], files=second)
                sid = next(x.split()[0] for x in run('', 'sources', root)[1].splitlines() if 'b.tsv' in x)
                out = run('', 'revoke', root, sid)[1]
                run('', 'revoke', root, sid, '--write', re.search(r'--write (\w+)', out).group(1))
                terms = (root / TERMS).read_text(encoding='utf-8')
                step('the finished import can still be revoked by source', terms == 'Qivora\tqivora\t2\nherdr\therdr\t2\n',
                     terms=terms)
            else:
                step('the original command then succeeds once', code == 0 and 'zellij' in (root / TERMS).read_text(encoding='utf-8'),
                     exit=code, files=second)
                code, out = run('', 'add', root, '--terms', b, '--write', token)
                step('and a repeat changes nothing', code != 0 and digests(root) == second, exit=code)
    (PROJECT / '.work/r4/c4').mkdir(parents=True, exist_ok=True)
    (PROJECT / '.work/r4/c4/drill.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in log),
                                                     encoding='utf-8', newline='\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
