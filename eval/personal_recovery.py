"""How many choices repair a wrong preference, and what a whole-sentence refusal does to its words."""
import argparse
from pathlib import Path

from personal_common import POLICIES, SPACE, STOCK, User, counts, engine


FRAMES = ('{}youwenti', 'zhege{}hennanyong', 'gengxin{}', 'qingchongqi{}', '{}zenmepeizhi', 'womenxuyao{}',
          'bawenjianfagei{}', '{}banbentaidi', 'xuexi{}')
# The policy `patient` was written after seeing `dev`; `new` names were run afterwards.
WORDS = {'dev': ('api', 'sql', 'test', 'css', 'redis', 'kafka', 'react', 'linux', 'cuda'),
         'new': ('dns', 'http', 'html', 'json', 'aws', 'sdk', 'pdf', 'vim', 'npm', 'jira', 'mysql', 'nginx', 'ssh', 'yaml', 'git')}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--policies', default='stock,common')
    args = p.parse_args()
    for policy in args.policies.split(','):
        if policy not in POLICIES:
            raise SystemExit(f'unknown policy {policy}')
        for accepted in (1, 2, 3, 6):
            with engine(args.env, policy, remember=True) as (rime, root):
                user, repairs = User(rime), 0
                for _ in range(accepted):
                    user.press('zheshimyproject', SPACE)
                while user.look('zgzmy')[0] != '这个怎么用' and repairs < 9:
                    user.press('zgzmy', str(user.look('zgzmy').index('这个怎么用') + 1))
                    repairs += 1
                print(f'{policy}: accepted "这是 my project" {accepted}x -> {repairs} corrections until 这个怎么用 is first again; {counts(root)}')
        refusals(args, policy)


def refusals(args, policy):
    """Commit the all-Chinese reading of one sentence and see whether the name still leads elsewhere."""
    for half, words in WORDS.items():
        for times in (1, 2):
            total, lost, names = 0, 0, []
            for word in words:
                with engine(args.env, policy, remember=True) as (rime, root):
                    user = User(rime)
                    has = [f for f in FRAMES if word in user.look(f.format(word))[0].lower()]
                    picks = 0
                    for f in has:
                        page = user.look(f.format(word), 9)
                        host = next((c for c in page if c.isalpha() and not any(x.isascii() for x in c) and len(c) > 4), None)
                        while host and picks < times:
                            user.press(f.format(word), str(user.look(f.format(word), 9).index(host) + 1))
                            # Once the Chinese reading leads, choosing it again teaches nothing.
                            picks += 1
                        if picks:
                            break
                    if not picks:
                        continue
                    gone = sum(word not in user.look(f.format(word))[0].lower() for f in has)
                    total, lost = total + len(has), lost + gone
                    names += [word] if gone else []
            print(f'{policy}: {half} names, {times} refusal(s): {lost}/{total} sentences lost the name; names hit: {names}')


if __name__ == '__main__':
    main()
