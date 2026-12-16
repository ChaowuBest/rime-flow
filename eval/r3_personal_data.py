"""Names, sentence frames and Chinese controls of the round 3 learning experiment.

Invented or public words only. `dev` may be looked at while choosing a policy. `test` shares no
name, frame or Tatoeba sentence with it, nor any name or frame with the earlier personal_data
and personal_recovery sets, and is opened once the policy is frozen.
"""
import hashlib
import random
import re

from personal_data import damage, keys, short, spaced

# inv: unknown to the base list. case: known, unusual spelling. acro: three capitals.
# word: ordinary English. func: function words. zh: invented Chinese names (dictionary pack).
NAMES = {
    'dev': {
        'inv': 'herdr Qivora Lunoza Zentavo Corvenna Maldrix Tobrix Nuvaro Selkith Dorvane Ystrel Plenvo',
        'case': 'React Python Docker Flask Sentry GitHub Babel Webpack Redis Kafka Linux Nginx',
        'acro': 'GPU API SQL CSS AWS SDK PDF DNS SSH NPM IDE RAM',
        'word': 'test review project meeting update design budget server issue token branch cache',
        'func': 'my you this with can for',
        'zh': '云翎 析木台 星烙 沐桥 墨笺 砚池',
    },
    'test': {
        'inv': 'Zorvani Fendrik Quillora Brastow Veltrix Ombrine Kardeno Lysanth Drovik Mirentha Gostrel Pavello tunvex Haldora xylomer Jorvane',
        'case': 'Jenkins Terraform Ansible Django Laravel Kotlin Haskell Ubuntu Debian Firefox Notion Obsidian Blender Tableau Photoshop Airtable',
        'acro': 'CPU USB PHP CDN VPN SSD URL XML CSV OCR LLM CRM KPI NAS TCP RPC',
        'word': 'deadline feature release offer schedule report ticket backup message order plan price sample draft leader agenda',
        'func': 'your we is what not will have from',
        'zh': '沁桉 朔岚 栖白 归樵 临浦阁 青禾里 雁归堂 霖舟',
    },
}
NAMES = {h: {k: v.split() for k, v in g.items()} for h, g in NAMES.items()}
# family: where the name stands. The last three of each half are the ones used for teaching.
FRAMES = {
    'dev': {'start': ['{}有问题', '{}的文档写得很清楚', '{}比以前稳定'],
            'middle': ['先把{}关掉', '为什么{}启动这么慢', '明天讨论{}的方案', '重新安装{}试试'],
            'end': ['我在用{}', '帮我打开{}', '他们昨天更新了{}']},
    'test': {'start': ['{}到底是什么', '{}的价格太贵了', '{}和以前不一样', '{}让人很头疼'],
             'middle': ['最近{}变化很大', '关于{}的书很少', '他把{}写错了', '没有{}就做不了'],
             'end': ['老师提到了{}', '我不太懂{}', '请你介绍一下{}', '下周开始研究{}']},
}
TEACH = {'dev': ['这个{}怎么配置', '今天学习{}', '那个{}谁来负责'],
         'test': ['我想了解{}', '{}正在测试', '昨天的{}已经过期了']}


def rows(half):
    """One row per name and frame. `name` is the independent unit, not the row."""
    out = []
    for kind, names in NAMES[half].items():
        for name in names:
            for family, frames in FRAMES[half].items():
                for frame in frames:
                    want = spaced(frame, name)
                    out.append({'kind': kind, 'name': name, 'family': family, 'frame': frame, 'keys': keys(want), 'want': want})
    return out


def terms(half, kinds=('inv', 'case', 'acro', 'word', 'zh')):
    """terms.tsv for the importable names; three letters need a capital, as tools/prepare.py asks."""
    return ''.join(f'{n}\t{keys(n)}\t2\n' for k in kinds for n in NAMES[half][k])


def chinese(half, tatoeba, n=1000):
    """Public Chinese clauses typed in full, with initials, and with one slip: n of each."""
    found = {}
    for line in tatoeba.read_text(encoding='utf-8').splitlines():
        idx, _, sentence = line.split('\t', 2)
        if (hashlib.sha256(f'r3:{idx}'.encode()).digest()[0] & 1) != (half == 'test'):
            continue
        for clause in re.split(r'[^一-鿿]+', sentence):
            try:
                clause.encode('gb2312')
            except UnicodeEncodeError:
                continue
            if 3 <= len(clause) <= 14 and keys(clause).isalpha() and keys(clause).isascii():
                found.setdefault(clause, idx)
                break
    # A clause repeated in both halves belongs to neither.
    chosen = [c for c in sorted(found, key=lambda c: hashlib.sha256(c.encode()).digest())
              if (hashlib.sha256(f'r3-clause:{c}'.encode()).digest()[0] & 1) == (half == 'test')][:3 * n]
    if len(chosen) < 3 * n:
        raise SystemExit(f'only {len(chosen)} clauses')
    rng, out = random.Random(f'r3{half}'), []
    for name, part in zip(('full', 'short', 'slip'), (chosen[i * n:(i + 1) * n] for i in range(3))):
        for text in part:
            code = keys(text)
            code = short(text, rng) if name == 'short' else damage(code, rng) if name == 'slip' else code
            out.append({'kind': 'zh-' + name, 'source': found[text], 'keys': code, 'want': text})
    return out
