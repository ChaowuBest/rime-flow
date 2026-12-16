"""C3: import only, learn only, both or neither, scored on sentence patterns never typed before.

Names: 24 open-source project names that the base English list lacks and that no earlier round
used. The knowledge base is a self-made fixture: three Markdown notes about a home lab, written
here, mentioning each name in backticks in two of them. Importing goes through
tools/import_terms.py (`docs`: two documents needed). Learning types three training sentences per
name and chooses the row that reads as the target, with the plugin's own English learning and
the recent-choice layer on. Tests use four other sentence patterns, in the same engine and after a
restart. Hits ignore spaces and case; strict hits need the plugin's spacing too.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

from pypinyin import lazy_pinyin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import PROJECT, boot, box, loose  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402

sys.path.insert(0, str(PROJECT))
from tools import import_terms  # noqa: E402
from tools.profile_terms import Profile, init  # noqa: E402

NAMES = ['qbittorrent', 'pihole', 'immich', 'paperless', 'restic', 'borgmatic', 'navidrome', 'miniflux',
         'jellyseerr', 'sonarr', 'radarr', 'prowlarr', 'komga', 'kavita', 'audiobookshelf', 'dozzle',
         'linkding', 'wallabag', 'freshrss', 'shiori', 'hedgedoc', 'whisperx', 'sglang', 'unsloth']
TRAIN = ['我在用{}', '帮我装一下{}', '{}又挂了']
TEST = ['把{}重启一下', '今天试了{}感觉不错', '{}的配置在哪里', '先看看{}的日志']


def keys(pattern, name):
    head, tail = pattern.split('{}')
    return ''.join(lazy_pinyin(head)) + name + ''.join(lazy_pinyin(tail))


def target(pattern, name):
    head, tail = pattern.split('{}')
    return f'{head} {name} {tail}'.strip()


def notes(folder):
    """Three notes; every name is in two of them, some twice in one."""
    files = []
    for k in range(3):
        mine = [n for i, n in enumerate(NAMES) if i % 3 != k]
        text = f'# 家庭服务器笔记 {k + 1}\n\n' + '\n\n'.join(f'- 第 {k + 1} 台机器用 `{n}` 管理第 {i} 项服务，备份前先停 `{n}`。'
                                                              for i, n in enumerate(mine))
        path = folder / f'lab-{k + 1}.md'
        path.write_text(text + '\n', encoding='utf-8', newline='\n')
        files.append(path)
    return files


def run(cond, tmp):
    imported, learn = cond in ('import', 'both'), cond in ('learn', 'both')
    with box(**VARIANTS['count3c-file']) as root:
        if imported:
            init(root)
            profile = Profile(root)
            changes, entry, _ = import_terms.plan_import(profile, 'docs', notes(Path(tmp)))
            profile.save(changes, entry, profile.version())
        tests = [{'op': 'menu', 'keys': keys(p, n)} for n in NAMES for p in TEST]
        train = [{'op': 'choose', 'keys': keys(p, n), 'text': target(p, n)} for n in NAMES for p in TRAIN] if learn else []
        boot(root, [], deploy=True)
        got = boot(root, train + tests)
        again = boot(root, tests)
        recent = root / 'mixed-input/recent.tsv'
        records = [x for x in recent.read_text(encoding='utf-8').splitlines() if x.strip()] if recent.exists() else []
        terms = (root / 'mixed-input/terms.tsv').read_text(encoding='utf-8').count('\n') if imported else 0
    trained = got[:len(train)]
    rows = []
    for (n, p), now, later in zip([(n, p) for n in NAMES for p in TEST], got[len(train):], again):
        want = target(p, n)
        rows.append({'name': n, 'pattern': p, 'want': want,
                     'hit': loose((now['rows'] or [''])[0]) == loose(want), 'strict': (now['rows'] or [''])[0] == want, 'empty': not now['rows'],
                     'page': any(loose(r) == loose(want) for r in now['rows'][:6]),
                     'hit_after_restart': loose((later['rows'] or [''])[0]) == loose(want)})
    return {'cond': cond, 'terms': terms, 'trained_found': sum(t['index'] is not None for t in trained),
            'trained_explicit': sum((t['index'] or 0) > 0 for t in trained), 'recent_records': len(records),
            'rows': rows}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp, a.out.open('x', encoding='utf-8', newline='\n') as out:
        res = {c: run(c, tmp) for c in ('off', 'import', 'learn', 'both')}
        for r in res.values():
            out.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f'| condition | terms | training rows found / explicit | first correct / {len(NAMES) * len(TEST)} | strict | on page | after restart | names better than off, worse |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|')
    off = {(r['name'], r['pattern']): r['hit'] for r in res['off']['rows']}
    for c, r in res.items():
        by = {}
        for x in r['rows']:
            by.setdefault(x['name'], [0, 0])
            by[x['name']][0] += x['hit']
            by[x['name']][1] += off[x['name'], x['pattern']]
        print(f"| {c} | {r['terms']} | {r['trained_found']} / {r['trained_explicit']} | {sum(x['hit'] for x in r['rows'])} | "
              f"{sum(x['strict'] for x in r['rows'])} | {sum(x['page'] for x in r['rows'])} | {sum(x['hit_after_restart'] for x in r['rows'])} | "
              f"{sum(a > b for a, b in by.values())}, {sum(a < b for a, b in by.values())} |")


if __name__ == '__main__':
    main()
