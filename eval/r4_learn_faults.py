"""C4: faults around the recent-choice file, each in a fresh box (count3-file, nl on, host learning off).

Every check prints ok/FAIL with what was seen; exit 1 on any FAIL. `ta` offers 他 then 她 in a
fresh box; three explicit choices of 她 make it lead. A restart is a new engine process.
"""
import argparse
import concurrent.futures
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import PROJECT, boot, box, plugin  # noqa: E402
from tools import recent_choices  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402

FILE = 'mixed-input/recent.tsv'
TA = {'op': 'menu', 'keys': 'ta'}
SENTENCE = {'op': 'menu', 'keys': 'bangwocheckyixia'}


def pick(n, text='她', keys='ta'):
    return {'op': 'train', 'keys': keys, 'text': text, 'n': n}


def menu(keys):
    return {'op': 'menu', 'keys': keys}


def first(rows):
    return rows['rows'][0] if rows.get('rows') else None


def records(root):
    path = root / FILE
    return [x for x in path.read_text(encoding='utf-8', errors='replace').splitlines() if x.endswith('\t.')] if path.exists() else []


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', default='count3-file')
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    # Host learning off: the layer is the only thing that can change the order of `ta`.
    kw = {**VARIANTS[a.variant], 'host': False}
    results = []

    def check(name, ok, seen):
        results.append({'check': name, 'ok': bool(ok), 'seen': seen})
        print(('ok   ' if ok else 'FAIL ') + name, json.dumps(seen, ensure_ascii=False), flush=True)

    with box(**kw) as root:
        boot(root, [], deploy=True)
        got = boot(root, [pick(3), TA])
        check('three explicit choices lead', first(got[1]) == '她', got[1]['rows'][:3])
        # A crash in the middle of an append leaves part of a record without a line end.
        path = root / FILE
        whole = path.read_bytes()
        line = records(root)[-1].encode()
        path.write_bytes(whole + line[:len(line) // 2])
        got = boot(root, [TA, pick(1, '他'), TA])
        check('a cut record is ignored and the next one is not swallowed',
              first(got[0]) == '她' and len(records(root)) == 4, [first(got[0]), len(records(root))])
        got = boot(root, [TA])
        check('after the restart the window holds 她 x3 and 他 x1', first(got[0]) == '她', got[0]['rows'][:3])

    with box(**kw) as root:
        boot(root, [], deploy=True)
        boot(root, [pick(2)])
        path = root / FILE
        text = path.read_text(encoding='utf-8')
        # The same records written again, as a replayed write would: they count once.
        path.write_text(text + text, encoding='utf-8', newline='\n')
        got = boot(root, [TA])
        check('replayed records count once (two choices do not lead)', first(got[0]) == '他', got[0]['rows'][:3])
        got = boot(root, [pick(1), TA])
        check('the third real choice leads', first(got[1]) == '她', got[1]['rows'][:3])

    with box(**kw) as root:
        boot(root, [pick(3)], deploy=True)
        path, tmp = root / FILE, root / (FILE + '.tmp')
        tmp.write_text('partial', encoding='utf-8')
        got = boot(root, [TA])
        check('an unrelated side file is untouched', first(got[0]) == '她' and tmp.read_bytes() == b'partial',
              [first(got[0]), tmp.exists()])

    for name, content in (('a newer format', '# mixed_recent v2\nwhatever\tnew\tfields\n'),
                          ('a file over 1 MiB', '# mixed_recent v1\n' + 'x' * (1024 * 1024 + 1) + '\n'),
                          ('bytes that are not UTF-8', None)):
        with box(**kw) as root:
            boot(root, [], deploy=True)
            path = root / FILE
            if content is None:
                path.write_bytes(b'# mixed_recent v1\n\xff\xfe\x00garbage\t\t\n')
            else:
                path.write_text(content, encoding='utf-8', newline='\n')
            before = path.read_bytes()
            got = boot(root, [pick(3), TA, SENTENCE])
            untouched = path.read_bytes() == before
            if content is None:
                # Unreadable rows are skipped; the file stays this layer's and gains the records.
                check(f'{name}: rows skipped, choices still learned and kept',
                      first(got[1]) == '她' and len(records(root)) == 3 and path.read_bytes().startswith(before),
                      [first(got[1]), len(records(root))])
            else:
                check(f'{name}: left byte for byte, choices kept in memory only',
                      untouched and first(got[1]) == '她' and 'check' in first(got[2]), [untouched, first(got[1]), first(got[2])])
                got = boot(root, [TA])
                check(f'{name}: nothing survives the restart', first(got[0]) == '他', got[0]['rows'][:3])

    with box(**kw) as root:
        boot(root, [], deploy=True)
        got = boot(root, [pick(1), {'op': 'switch', 'n': 2}, pick(2), TA, {'op': 'switch', 'n': 1}, TA])
        check('two sessions share the choices', first(got[3]) == '她' and first(got[5]) == '她' and len(records(root)) == 3,
              [first(got[3]), first(got[5]), len(records(root))])

    with box(**kw) as root:
        boot(root, [], deploy=True)
        # Two engines on one directory at once; only one can open the host's user dictionary.
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            runs = list(pool.map(lambda n: boot(root, [pick(n, keys='ta')]), (1, 2)))
        n = len(records(root))
        got = boot(root, [TA])
        check('two processes append without losing a record', n == 3 and first(got[0]) == '她',
              [n, first(got[0]), [r[0]['picks'] for r in runs]])

    with box(**kw) as root:
        boot(root, [], deploy=True)
        got = boot(root, [pick(3), TA])
        before = (root / FILE).read_bytes()
        script = {'op': 'script', 'events': ['#option:mixed_recent_off=1', '#type:ta', '3']}
        got = boot(root, [script, {'op': 'script', 'events': ['#option:mixed_recent_off=1', '#type:ta']}])
        check('the runtime switch restores the host order and records nothing',
              got[1]['rows'][:1] != ['她'] and (root / FILE).read_bytes() == before, [got[1]['rows'][:3], got[0]['commits']])

    with box(**kw, extra='  engine/filters/@after 0: lua_filter@*mixed_recent\n') as root:
        boot(root, [], deploy=True)
        got = boot(root, [pick(1), TA])
        check('listed twice, one choice is one record', len(records(root)) == 1, len(records(root)))

    # Registered behind mixed_hooks (integration.patch) a missing layer passes candidates through;
    # registered directly, Rime empties the menu, which is why the candidate does not register it.
    wired = any('mixed_hooks*R' in v for v in plugin.LINES.values())
    with box(**kw) as root:
        base = boot(root, [TA, SENTENCE, menu('nihao')], deploy=True)[1:]
        (root / 'lua/mixed_recent.lua').unlink()
        got = boot(root, [TA, SENTENCE, menu('nihao')])
        same = [g['rows'] for g in got] == [b['rows'] for b in base]
        check('without its Lua file: ' + ('menus unchanged (mixed_hooks)' if wired else 'menu emptied (direct, a hazard)'),
              same if wired else not got[0]['rows'], [g['rows'][:2] for g in got])
    with box(**{**kw, 'recent': None}) as root:
        plain = boot(root, [TA, SENTENCE, menu('nihao')], deploy=True)[1:]
    with box(**{**kw, 'recent': '  mixed_input/recent: false\n  mixed_input/recent_file: true\n'}) as root:
        off = boot(root, [TA, SENTENCE, menu('nihao'), pick(3), TA], deploy=True)[1:]
        check('switched off in the schema: same menus as without the layer, nothing learned',
              [o['rows'] for o in off[:3]] == [p['rows'] for p in plain] and first(off[4]) == '他'
              and not (root / FILE).exists(), [o['rows'][:2] for o in off[:3]])

    # Compaction is an offline operation, after all engine processes have exited.
    with box(**{**kw, 'recent': VARIANTS[a.variant]['recent'] + '  mixed_input/recent_confirm: false\n'}) as root:
        boot(root, [], deploy=True)
        plan = [step for _ in range(7) for step in (pick(3, '她'), pick(3, '他'))] + [pick(3, '她'), pick(2, '吧', 'ba')]
        got = boot(root, plan + [TA, menu('ba')])
        recent_choices.main(["compact", str(root)])
        rows = records(root)
        ids = [r.split('\t')[0] for r in rows]
        check('compaction shrinks 47 records, keeps ids unique, the header and the leaders',
              0 < len(rows) < 20 and len(set(ids)) == len(ids)
              and (root / FILE).read_text(encoding='utf-8').startswith('# mixed_recent v1')
              and first(got[-2]) == '她' and not (root / (FILE + '.tmp')).exists(),
              [len(rows), first(got[-2]), first(got[-1])])
        again = boot(root, [TA])
        check('after compaction a restart reads the same leader', first(again[0]) == '她', first(again[0]))

    # recent_days: the copy's clock reads a file, so that days can pass between two starts.
    lua = (PROJECT / 'lua/mixed_recent.lua').read_text(encoding='utf-8')
    clock = ("local function now(ctx)\n    local f = io.open(rime_api.get_user_data_dir() .. '/mixed-input/clock')\n"
             "    local t = f and tonumber(f:read('l'))\n    if f then f:close() end\n    return t or os.time()\nend")
    old = 'local function now(ctx) return os.time() end'
    if lua.count(old) == 1:
        days = VARIANTS[a.variant]['recent'] + '  mixed_input/recent_days: 2\n'
        with box(**{**kw, 'recent': days}, recent_lua=lua.replace(old, clock)) as root:
            (root / 'mixed-input').mkdir(exist_ok=True)
            (root / 'mixed-input/clock').write_text('1800000000\n')
            got = boot(root, [pick(3), TA], deploy=True)[1:]
            (root / 'mixed-input/clock').write_text(str(1800000000 + 3 * 86400) + '\n')
            later = boot(root, [TA])
            check('recent_days 2: choices lead, and lapse three days later', first(got[1]) == '她' and first(later[0]) == '他',
                  [first(got[1]), first(later[0])])
    else:
        check('recent_days: the clock of this Lua could not be replaced', False, old)

    ok = all(r['ok'] for r in results)
    if a.out:
        a.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in results), encoding='utf-8')
    print(f"{sum(r['ok'] for r in results)}/{len(results)} checks passed")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
