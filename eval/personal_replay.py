"""Replay one list of user actions under one condition, then look at sentences without committing.

Actions are JSON lines {"do", "keys", "want"}: `write` chooses candidates until the wanted text
is committed, `accept` presses space whatever is shown, `cancel` presses Escape, `raw` presses
Return. Probes are JSON lines with "keys"; they are typed and cancelled, which teaches nothing.
"""
import argparse
import json
from pathlib import Path

from personal_common import ESCAPE, RETURN, SPACE, STOCK, User, counts, engine, loose


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()] if path else []


def act(user, item):
    do, keys = item['do'], item['keys']
    if do == 'write':
        text, extra, page = user.write(keys, item['want'])
        return {'page': page, 'commit': text, 'extra': extra}
    return {'page': user.look(keys), 'commit': user.press(keys, {'accept': SPACE, 'cancel': ESCAPE, 'raw': RETURN}[do])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--policy', default='stock')
    p.add_argument('--terms', type=Path)
    p.add_argument('--pack', type=Path, help='terms.tsv whose Chinese rows become a dictionary pack')
    p.add_argument('--learned', type=Path, help='start from this learned.tsv')
    p.add_argument('--host-learning', action='store_true')
    p.add_argument('--stream', type=Path)
    p.add_argument('--probes', type=Path)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    read = lambda path: path.read_text(encoding='utf-8') if path else ''
    with engine(args.env, args.policy, read(args.terms), read(args.pack), remember=True,
                host_learning=args.host_learning, learned=read(args.learned) or None) as (rime, root):
        user = User(rime)
        done = [{**item, **act(user, item)} for item in rows(args.stream)]
        seen = [{**item, 'page': user.look(item['keys'])} for item in rows(args.probes)]
        learned = counts(root)
    empty = sum(not r['page'] for r in done + seen)
    out = {'args': {k: str(v) for k, v in vars(args).items()}, 'learned': learned, 'empty pages': empty,
           'stream': done, 'probes': seen}
    args.out.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8', newline='\n')
    wrong = sum(r['do'] == 'write' and r['commit'] is None for r in done)
    right = sum(loose(r['page'][0]) == loose(r['want']) for r in seen if r['page'] and r.get('want'))
    print(f'{args.out.name}: {len(done)} actions ({wrong} could not be written), {len(learned)} words learned, '
          f'{right}/{len(seen)} probes right first, {empty} empty pages')


if __name__ == '__main__':
    main()
