"""How often the first row reads only a prefix of the input, and what the first page offers then.

    python r3_edit_partial.py OUT.json [--rows 6] [--pool cases|tech] [--emit CASES.json]

For every case input (dev, independent and the R3 set) the letters are typed in a fresh
composition and each row of the first page is picked in turn (one fresh composition per row).
A row that commits at once read the whole input; a row after which letters remain read a
prefix. Reported per input: whether the first row is partial, which first-page rows read the
whole input (the "same-page full row" option of the brief), and what the host would commit
for the first row if the application took the composition as is.

--pool file --cases F counts the inputs of a case list instead. --pool tech also counts every row of eval/cases/tech.tsv that the bench does not use (the
non-holdout and non-mixed rows), to find more inputs whose first row is partial; --emit writes
the partial ones as bench cases (target = the row's text) for r3_edit_bench.py --cases. Runs with the plugin at the
study's base Lua: the menu while typing is not changed by the R3 candidate.
"""
import argparse
import json
from pathlib import Path

import r3_edit_bench as rb3  # noqa: F401  (base Lua for non-proto variants)
import revision_session as rs
from revision_bench import TECH, keys_for, load_cases, no_learning, normalize

SELECT = '1234567890'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out', type=Path)
    p.add_argument('--rows', type=int, default=6)
    p.add_argument('--pool', default='cases', choices=('cases', 'tech', 'file'))
    p.add_argument('--cases', type=Path, help='with --pool file: a bench case list')
    p.add_argument('--emit', type=Path)
    p.add_argument('--lib', type=Path)
    p.add_argument('--env', type=Path)
    a = p.parse_args()
    cases = load_cases('all') + rb3.load('r3', str(rs.PROJECT / 'eval/r3_edit_cases.json'))
    if a.pool == 'file':
        cases = json.loads(a.cases.read_text(encoding='utf-8'))
    if a.pool == 'tech':
        used = {c['id'] for c in cases}
        cases = []
        for n, line in enumerate(TECH.read_text(encoding='utf-8').splitlines()):
            if not line or line.startswith('#') or f'tech-{n}' in used:
                continue
            text, keys, kind = line.split('\t')
            cases.append({'id': f'pool-{n}', 'set': 'pool', 'keys': keys or keys_for(text),
                          'target': normalize(text), 'tags': ['pool', kind]})
    kwargs = {'lib': a.lib, 'prepare': no_learning}
    if a.env:
        kwargs['env'] = a.env
    rows = []
    with rs.engine('base_lua', **kwargs) as (rime, root):
        sid = rime.session()

        def fresh(keys):
            rime.clear(sid)
            rime.commit(sid)
            for ch in keys:
                rime.key(sid, ch)
            return rime.context(sid) or {}

        for c in cases:
            ctx = fresh(c['keys'])
            page = ctx.get('candidates') or []
            full = []
            for k in range(min(a.rows, len(page))):
                fresh(c['keys'])
                rime.key(sid, SELECT[k])
                commit = rime.commit(sid)
                left = (rime.context(sid) or {}).get('input') or ''
                full.append(commit is not None and not left)
            fresh(c['keys'])
            rime.api.commit_composition(sid)
            host = rime.commit(sid)
            rows.append({'id': c['id'], 'set': c.get('set'), 'keys': c['keys'], 'target': c.get('target'),
                         'tags': c.get('tags'), 'first': page[0] if page else None,
                         'first_partial': bool(full) and not full[0], 'full_rows': [k + 1 for k, f in enumerate(full) if f],
                         'page': page[:a.rows], 'host_commit': host})
    part = [r for r in rows if r['first_partial']]
    res = {'inputs': len(rows), 'first_partial': len(part),
           'first_partial_with_full_row_on_page1': sum(1 for r in part if r['full_rows']),
           'partial': part}
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    if a.emit:
        a.emit.write_text(json.dumps([{'id': r['id'], 'keys': r['keys'], 'target': r['target'], 'tags': r['tags'],
                                       'set': r['set']} for r in part], ensure_ascii=False, indent=0), encoding='utf-8')
    print(json.dumps({k: v for k, v in res.items() if k != 'partial'}))


if __name__ == '__main__':
    main()
