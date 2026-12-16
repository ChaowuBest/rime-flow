"""Invented sentences for the personal-term experiments. No real user text.

Terms and sentence patterns of the `dev` half were used while choosing a policy. The `test`
half shares no term and no pattern with it and was fixed before the first test run.
`unseen` terms are never imported or taught, so they must not move.
"""
import argparse
import hashlib
import json
import random
import re
from pathlib import Path

from pypinyin import lazy_pinyin

# `known`: the base list already has the right spelling, so a right answer is not a gain.
TERMS = {
    'dev': {
        'case': ['React', 'Python', 'Docker', 'Flask', 'Sentry'],
        'new': ['herdr', 'Qivora', 'Lunoza', 'Zentavo'],
        'known': ['GitHub', 'TypeScript', 'API', 'GPU'],
        'zh': ['云翎', '析木台', '星烙'],
        'unseen': ['Babel', 'Webpack', 'Corvenna', 'Maldrix'],
    },
    'test': {
        'case': ['Swift', 'Rust', 'Cypress', 'Vercel', 'Angular', 'Postman', 'Svelte', 'Celery', 'ESLint', 'Prettier'],
        'new': ['Figma', 'Firebase', 'Morvexa', 'Talqin', 'Brisolde', 'Kestrova', 'Ondrift', 'Pulvaro', 'tarnok', 'Welkora'],
        'known': ['Redis', 'Kafka', 'MySQL', 'Jira', 'CUDA'],
        'zh': ['澜芷', '墨笺', '砚池', '霁川', '星槎', '青屿阁', '鹿鸣台', '听澜轩'],
        'unseen': ['Grafana', 'Playwright', 'Yumbrel', 'Fenquil', 'Dravik', 'Syntova'],
    },
}
# The first four patterns teach, the others only test.
PATTERNS = {
    'dev': ['我在用{}', '帮我打开{}', '{}有问题', '这个{}怎么配置',
            '先把{}关掉', '他们昨天更新了{}', '{}的文档写得很清楚', '为什么{}启动这么慢', '明天讨论{}的方案', '重新安装{}试试'],
    'test': ['今天学习{}', '请检查{}', '{}已经上线了', '那个{}谁来负责',
             '我们决定放弃{}', '会议上介绍了{}', '{}比以前稳定', '{}需要重新部署', '可以参考{}的做法', '千万不要删除{}里的数据',
             '把日志发到{}群里', '听说{}又涨价了'],
}
TAUGHT = 4
KINDS = ('case', 'new', 'known', 'zh')


def keys(text):
    return ''.join(x.lower() if x.isascii() else ''.join(lazy_pinyin(x))
                   for x in re.findall(r'[A-Za-z]+|[^A-Za-z\s]+', text))


def spaced(pattern, term):
    text = pattern.format(term)
    return re.sub('(?<=[A-Za-z])(?=[\u4e00-\u9fff])|(?<=[\u4e00-\u9fff])(?=[A-Za-z])', ' ', text)


def item(half, kind, term, k, **more):
    want = spaced(PATTERNS[half][k], term)
    return {'keys': keys(want), 'want': want, 'set': kind, 'term': term, 'pattern': k, **more}


def probes(half):
    return [item(half, kind, term, k) for kind, terms in TERMS[half].items() for term in terms
            for k in range(TAUGHT, len(PATTERNS[half]))]


def vocabulary(half, english_only=False):
    rows = [(t, keys(t), 2) for kind in KINDS for t in TERMS[half][kind] if t.isascii() or not english_only]
    return ''.join(f'{w}\t{c}\t{n}\n' for w, c, n in sorted(rows))


def stream(half, seed, plain, noise=0.15):
    """Two taught sentences per term mixed with ordinary Chinese, plus occasional slips."""
    rng = random.Random(f'{half}{seed}')
    out = [item(half, kind, term, k, do='write') for kind in KINDS for term in TERMS[half][kind]
           for k in rng.sample(range(TAUGHT), 2)]
    out += [{'keys': c['keys'], 'want': c['want'], 'set': 'plain', 'do': 'write'} for c in rng.sample(plain, len(out))]
    for row in rng.sample(out, int(noise * len(out))):
        out.append({**row, 'do': rng.choice(['accept', 'cancel', 'raw'])})
    rng.shuffle(out)
    return out


def damage(code, rng):
    """One slip: a swapped, missing, doubled or neighbouring letter."""
    i = rng.randrange(1, len(code) - 1)
    near = dict(zip('qwertyuiopasdfghjklzxcvbnm', 'wertyuioopsdfghjkllxcvbnmm'))
    return rng.choice([code[:i] + code[i + 1] + code[i] + code[i + 2:], code[:i] + code[i + 1:],
                       code[:i] + code[i] + code[i:], code[:i] + near[code[i]] + code[i + 1:]])


def short(text, rng):
    """Full pinyin with about a third of the syllables cut to their first letter."""
    return ''.join(s[0] if rng.random() < 0.35 else s for s in lazy_pinyin(text))


def controls(half, tatoeba, used, n=300):
    """Chinese clauses from sentences no earlier case set used, typed fully, shortened and with a slip."""
    found = {}
    for line in tatoeba.read_text(encoding='utf-8').splitlines():
        idx, _, sentence = line.split('\t', 2)
        side = 'test' if hashlib.sha256(f'personal:{idx}'.encode()).digest()[0] & 1 else 'dev'
        if side != half or idx in used:
            continue
        for clause in re.split(r'[^\u4e00-\u9fff]+', sentence):
            try:
                clause.encode('gb2312')
            except UnicodeEncodeError:
                continue
            if 4 <= len(clause) <= 14 and keys(clause).isalpha() and keys(clause).isascii():
                found.setdefault(clause, idx)
                break
    chosen = sorted(found, key=lambda c: hashlib.sha256(c.encode()).digest())[:4 * n]
    rng, out = random.Random(half), []
    for name, part in zip(('full', 'short', 'slip', 'plain'), (chosen[i * n:(i + 1) * n] for i in range(4))):
        for c in part:
            code = short(c, rng) if name == 'short' else damage(keys(c), rng) if name == 'slip' else keys(c)
            out.append({'keys': code, 'want': c, 'set': 'zh-' + name, 'source': found[c]})
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--half', choices=('dev', 'test'), required=True)
    p.add_argument('--tatoeba', type=Path, required=True)
    p.add_argument('--used', type=Path, required=True, help='earlier case file whose sentences are left out')
    p.add_argument('--seeds', type=int, default=3)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    used = set(re.findall(r'"tatoeba-zh-(\d+)', args.used.read_text(encoding='utf-8')))
    zh = controls(args.half, args.tatoeba, used)
    plain = [c for c in zh if c['set'] == 'zh-plain']

    def save(name, rows):
        text = rows if isinstance(rows, str) else ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows)
        (args.out / f'{args.half}-{name}').write_text(text, encoding='utf-8', newline='\n')

    args.out.mkdir(parents=True, exist_ok=True)
    save('probes.jsonl', probes(args.half) + [c for c in zh if c['set'] != 'zh-plain'])
    save('terms.tsv', vocabulary(args.half))
    for seed in range(args.seeds):
        save(f'stream{seed}.jsonl', stream(args.half, seed, plain))


if __name__ == '__main__':
    main()
