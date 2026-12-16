"""Repeat sessions, typing, switching, picking, undoing and committing in one private Rime
process, and record private memory, handles and empty menus as the cycles go on.

An empty first page after typing letters is counted as an anomaly. The run stops at the
first exception; a crash of the process shows as a non-zero exit with no result file.

  python -B eval/perf_soak.py --env DIR --build DIR --variant on --cycles 300 --out FILE
"""
import argparse
import json
import time
from pathlib import Path

from perf_replay import KEYS, Driver, load_host, memory, plugin_files

SENTENCES = ['bangwocheckyixiadaima', 'zhegeapidejiekouwendangxiedebuqingchu', 'jintiantianqibucuo',
             'womenxiawuyiqireviewyixiazhegepr', 'nihao', 'gpubugouyong']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--env', type=Path, required=True)
    p.add_argument('--build', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--variant', choices=['base', 'on'], default='on')
    p.add_argument('--cycles', type=int, default=300)
    p.add_argument('--every', type=int, default=25)
    p.add_argument('--runs', type=Path, default=Path(__file__).resolve().parents[1] / '.work/runs')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    _, rime_mod, run, workspace = load_host(args.build)
    translator, files = plugin_files(run, args.variant, args.build)
    samples, anomalies = [], []
    with workspace.private_copy(args.env, parent=args.runs) as root:
        workspace.install(root, translator, files)
        rime = rime_mod.Rime(args.weasel, root)
        drv = Driver(rime)
        samples.append({'cycle': 0, **memory()})
        t0 = time.perf_counter()
        for cycle in range(1, args.cycles + 1):
            sid = rime.session()
            for i, text in enumerate(SENTENCES):
                if (cycle + i) % 5 == 0:
                    rime.api.RimeSetOption(sid, b'mixed_input_off', 1)
                for ch in text:
                    rime.key(sid, ord(ch))
                    _, view = drv.menu(sid)
                    if not view['top']:
                        anomalies.append({'cycle': cycle, 'text': text, 'at': view['preedit']})
                step = (cycle + i) % 4
                if step == 0:
                    rime.key(sid, KEYS['SPACE'])
                elif step == 1:
                    rime.key(sid, KEYS['1'])   # pick the first candidate, which may be only a part
                    rime.key(sid, KEYS['SPACE'])
                elif step == 2:
                    for _ in range(5):
                        rime.key(sid, KEYS['BS'])
                    rime.key(sid, KEYS['ESC'])
                else:
                    rime.key(sid, KEYS['RET'])
                rime.commit(sid)
                rime.clear(sid)
                rime.api.RimeSetOption(sid, b'mixed_input_off', 0)
            rime.close(sid)
            if cycle % args.every == 0:
                samples.append({'cycle': cycle, 'seconds': round(time.perf_counter() - t0, 1), **memory()})
        rime.finalize()
        samples.append({'cycle': 'finalized', **memory()})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = {'variant': args.variant, 'build': str(args.build), 'cycles': args.cycles, 'samples': samples,
              'empty_menus': len(anomalies), 'empty_examples': anomalies[:10]}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('variant', 'cycles', 'empty_menus')}),
          json.dumps(samples[1]), json.dumps(samples[-2]), json.dumps(samples[-1]))


if __name__ == '__main__':
    main()
