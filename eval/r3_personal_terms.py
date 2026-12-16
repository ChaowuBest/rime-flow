"""Does a damaged terms.tsv keep its good rows, the basic mixed input and the learned choices?

Every case names the well-formed list it should behave like (`same_as`). Both run in their own
private engine and all shown candidates must be equal. Exit status 1 when a case differs.
"""
import argparse
import tempfile
import json
import sys
from pathlib import Path

from r3_personal_common import STOCK, lab

GOOD = 'herdr\therdr\t2\n'
KEYS = ['bangwocheckyixia', 'wozaiyongherdr', 'nihao', 'gpuyouwenti']


def case(id, terms, same_as, check, keys=KEYS, **more):
    return {'id': id, 'terms': terms, 'same_as': same_as, 'keys': keys, 'check': check, **more}


SHARED = [
    case('trailing-invalid', GOOD + 'bad\n', GOOD, '无关混输与纯中文应保留，有效词 herdr 仍可用'),
    case('first-row-broken', 'herdr\therdr\n' + GOOD, GOOD, '首行缺一列，后面的有效行仍应加载'),
    case('blank-middle', GOOD + '\n  \n' + 'Qivora\tqivora\t2\n', GOOD + 'Qivora\tqivora\t2\n',
         '对照：中间空行不是错误，两个词都应可用', KEYS + ['dakaiqivorashishi']),
    case('case-conflict', 'React\treact\t9\nreact\treact\t1\n', 'React\treact\t9\nreact\treact\t1\n',
         '对照：大小写冲突不是格式错误，当前实现以最后一行的写法为准，修复后不应变', KEYS + ['zhegereactyouwenti']),
    case('case-conflict-then-bad', 'react\treact\t1\nReact\treact\t9\nReact\tREACT\t9\n', 'react\treact\t1\nReact\treact\t9\n',
         '键位大写的坏行应跳过，不能改变前两行的先后规则', KEYS + ['zhegereactyouwenti']),
    case('homophones', '云翎\tyunling\t3\n云铃\tyunling\t1\n云岭\tyun ling\t1\n' + GOOD, GOOD,
         '中文行由宿主词包处理，同音或坏的中文行都不应影响英文词', KEYS + ['dakaiyunling']),
    case('memory-and-terms', 'GPU\tgpu\t0\n' + GOOD, GOOD, '权重 0 的坏行不应抹掉选词记忆，gpuyouwenti 首选应仍是 GPU',
         learned='gpu\t1\n'),
    case('all-rows-broken', 'a\nb\tc\n\tdef\t\n', '', '没有一行有效时等同于没有词表'),
]

Q = 'Qivora\tqivora\t3\n'
MORE = KEYS + ['dakaiqivorashishi']
# Written after reading cli-v1 but never sent to its author. A list that is bad as a whole counts as no list.
HIDDEN = [
    case('crlf-bom-bad', b'\xef\xbb\xbfherdr\therdr\t2\r\nbad\r\nQivora\tqivora\t3\r\n', GOOD + Q, 'BOM, CRLF and a bad row', MORE),
    case('every-field-rule', GOOD + 'Qivora\tqivora\t2\tx\nQivora\tQivora\t2\nQivora\tqivora\t1000001\nQivora\tqivora\t-1\n'
         + 'Qivora\tqivora\t2.5\nQivora\t\t2\n\tqivora\t2\n' + 'q' * 25 + '\t' + 'q' * 25 + '\t2\n', GOOD, 'one row per rule', MORE),
    case('bad-between-conflict', 'REACT\treact\t9\nbad\treact\nReact\treact\t1\n', 'REACT\treact\t9\nReact\treact\t1\n',
         'the last good spelling still decides', KEYS + ['zhegereactyouwenti']),
    case('word-other-key', GOOD + 'Qivora\tyunling\t2\n' + 'K8s\tkks\t2\n', GOOD, 'a word that does not spell its key', MORE),
    case('nul-and-controls', GOOD.encode() + b'\x00\x00\x00\n\x1a\n' + Q.encode(), GOOD + Q, 'NUL padding after a crash', MORE),
    case('lone-cr', b'Qivora\tqivora\t3\rnext\tnext\t3\n' + GOOD.encode(), GOOD, 'CR does not end a row', MORE),
    case('one-byte-not-utf8', GOOD.encode() + b'caf\xe9\tcafe\t2\n', '', 'not UTF-8'),
    case('utf16', GOOD.encode('utf-16'), '', 'saved as Unicode by Notepad'),
    case('rows-2000', GOOD * 2000 + '\n\n', GOOD, 'exactly the limit, blank rows are free'),
    case('rows-2001', GOOD * 2001, '', 'one row too many'),
    case('over-1-mib', GOOD + '\n' * 1048576, '', 'too large'),
    case('memory-whole-list-bad', b'\xff\xfe' + GOOD.encode(), '', 'choices survive an unreadable list', learned='gpu\t1\n'),
]


def look(terms, item, env):
    learned = item.get('learned')
    with lab(terms=terms, env=env, learned=learned, remember=learned is not None, hook=False) as (user, _):
        return {k: user.look(k) for k in item['keys']}


def check(item, env):
    data = item['terms'] if isinstance(item['terms'], bytes) else item['terms'].encode()
    want, got = look(item['same_as'], item, env), look(data, item, env)
    wrong = {k: {'want': want[k][:3], 'got': got[k][:3]} for k in want if want[k] != got[k]}
    print(('FAIL ' if wrong else 'ok   ') + item['id'], json.dumps(wrong or {k: v[0] for k, v in got.items()}, ensure_ascii=False), flush=True)
    return not wrong


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases', type=Path, help='JSON cases instead of the built-in shared ones')
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--hidden', action='store_true', help='the variants that were not sent to the partner')
    p.add_argument('--write', type=Path, help='only write the shared cases')
    args = p.parse_args()
    if args.write:
        with tempfile.TemporaryDirectory(dir=args.write.parent) as tmp:
            path = Path(tmp) / 'terms.json'
            path.write_text(json.dumps(SHARED, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
            path.replace(args.write)
        return
    cases = json.loads(args.cases.read_text(encoding='utf-8')) if args.cases else HIDDEN if args.hidden else SHARED
    results = [check(item, args.env) for item in cases]
    print(f'{sum(results)}/{len(results)} cases behave like their well-formed list')
    sys.exit(not all(results))


if __name__ == '__main__':
    main()
