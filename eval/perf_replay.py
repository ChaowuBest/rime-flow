"""Replay key scripts in one fresh Rime process and time every step.

Each step records RimeProcessKey and, in its own process mode, either one real menu read
(RimeGetContext, what the candidate window does) or a from-scratch enumeration of the first
candidates (RimeCandidateListBegin/Next, what eval/run.py does). The two reads cost different
work, so a run uses only one of them. With --probe the plugin module is wrapped by
eval/perf_probe.lua, which logs where its own time goes; the module itself is not changed.

The plugin comes from --build, a checkout or build directory with lua/ and target/release/.
That directory is only read. Its own eval/ is used to install the plugin when it has one, so a
version with a different install step is measured as it would be deployed.

Key scripts are letters plus braced names: {BS} {ESC} {SPACE} {RET} {LEFT} {RIGHT} {HOME}
{END} {PGDN} {PGUP} {1}..{9}, and {NEW} for a fresh session from the next step on.
"""
import argparse
import ctypes as c
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
KEYS = {'BS': 0xff08, 'ESC': 0xff1b, 'SPACE': 0x20, 'RET': 0xff0d, 'LEFT': 0xff51, 'RIGHT': 0xff53,
        'HOME': 0xff50, 'END': 0xff57, 'PGDN': 0xff56, 'PGUP': 0xff55}
KEYS.update({str(d): ord(str(d)) for d in range(10)})


def parse_script(script):
    """'ab{BS}c' -> [('a', 97), ('b', 98), ('BS', 0xff08), ('c', 99)]; ('NEW', None) opens a session."""
    out = []
    for m in re.finditer(r'\{([A-Z0-9]+)\}|(.)', script, re.S):
        name, ch = m.groups()
        if ch is not None:
            if ch == '{' or not (ch.isascii() and ch.isprintable()):
                raise ValueError(f'bad key {ch!r} at {m.start()} in {script!r}')
            out.append((ch, ord(ch)))
        elif name == 'NEW':
            out.append(('NEW', None))
        elif name in KEYS:
            out.append((name, KEYS[name]))
        else:
            raise ValueError(f'unknown key {{{name}}} in {script!r}')
    return out


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()[:16].upper()


class Composition(c.Structure):
    _fields_ = [('length', c.c_int), ('cursor_pos', c.c_int), ('sel_start', c.c_int),
                ('sel_end', c.c_int), ('preedit', c.c_char_p)]


class Cand(c.Structure):
    _fields_ = [('text', c.c_char_p), ('comment', c.c_char_p), ('reserved', c.c_void_p)]


class Menu(c.Structure):
    _fields_ = [('page_size', c.c_int), ('page_no', c.c_int), ('is_last_page', c.c_int),
                ('highlighted', c.c_int), ('num_candidates', c.c_int),
                ('candidates', c.POINTER(Cand)), ('select_keys', c.c_char_p)]


class Context(c.Structure):
    _fields_ = [('data_size', c.c_int), ('composition', Composition), ('menu', Menu),
                ('commit_text_preview', c.c_char_p), ('select_labels', c.c_void_p)]


def text(b):
    return b.decode('utf-8', 'replace') if b else ''


class Driver:
    def __init__(self, rime):
        self.rime, api = rime, rime.api
        sid = c.c_size_t
        api.RimeGetContext.argtypes = [sid, c.POINTER(Context)]
        api.RimeFreeContext.argtypes = [c.POINTER(Context)]
        api.RimeSetProperty.argtypes = [sid, c.c_char_p, c.c_char_p]

    def menu(self, sid):
        """One real menu read; returns its time and what the window would show."""
        ctx = Context()
        ctx.data_size = c.sizeof(Context) - c.sizeof(c.c_int)
        t = time.perf_counter()
        ok = self.rime.api.RimeGetContext(sid, c.byref(ctx))
        if ok:
            m = ctx.menu
            shown = [text(m.candidates[i].text) for i in range(m.num_candidates)]
            view = {'top': shown, 'page': m.page_no, 'last': bool(m.is_last_page), 'hl': m.highlighted,
                    'preedit': text(ctx.composition.preedit), 'caret': ctx.composition.cursor_pos}
            self.rime.api.RimeFreeContext(c.byref(ctx))
        else:
            view = {'top': [], 'page': None, 'last': None, 'hl': None, 'preedit': '', 'caret': None}
        return (time.perf_counter() - t) * 1000, view

    def enumerate(self, sid, limit):
        t = time.perf_counter()
        top = self.rime.candidates(sid, limit)
        return (time.perf_counter() - t) * 1000, {'top': top}


def memory():
    import psutil
    p = psutil.Process()
    m = p.memory_full_info()
    return {'private_mib': round(m.private / 2**20, 2), 'uss_mib': round(m.uss / 2**20, 2),
            'handles': p.num_handles()}


def load_host(build):
    """Rime binding and install step: the build's own eval/ when it has one, else this one."""
    own = (Path(build) / 'eval').resolve()
    path = own if (own / 'workspace.py').is_file() and (own / 'run.py').is_file() else HERE
    sys.path.insert(0, str(path))
    import rime
    import run
    import workspace
    return path, rime, run, workspace


def plugin_files(run, variant, build):
    """Files the build deploys; data it does not carry comes from this checkout's private/."""
    if variant == 'base':
        return None, {}
    translator, files = run.variant_files('b1', None, None, Path(build))
    for dest, src in list(files.items()):
        src = Path(src)
        # Lists are private and not in a cloud checkout; same relative path here.
        if not src.is_file():
            rel = src.resolve().relative_to(Path(run.__file__).resolve().parents[1])
            alt = PROJECT / rel
            if not alt.is_file():
                raise SystemExit(f'{dest}: neither {src} nor {alt} exists')
            files[dest] = alt
    return translator, files


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--env', type=Path, required=True, help='deployed Rime directory; copied, never written')
    p.add_argument('--build', type=Path, default=PROJECT, help='checkout with lua/ and target/release/')
    p.add_argument('--variant', choices=['base', 'off', 'on'], default='on',
                   help='base: no plugin; off: installed with mixed_input_off set; on: enabled')
    p.add_argument('--cases', type=Path, required=True, help='jsonl with id, kind and keys (a key script)')
    p.add_argument('--read', choices=['menu', 'enum', 'none'], default='menu')
    p.add_argument('--enum', type=int, default=6, help='candidates per enumeration with --read enum')
    p.add_argument('--warmup', type=int, default=0, help='type the first N cases once before timing')
    p.add_argument('--probe', action='store_true', help='wrap the plugin with eval/perf_probe.lua')
    p.add_argument('--runs', type=Path, default=PROJECT / '.work/runs', help='parent of the private copy')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()

    cases = [json.loads(line) for line in args.cases.read_text(encoding='utf-8').splitlines() if line.strip()]
    for case in cases:
        case['steps'] = parse_script(case['keys'])
    host, rime_mod, run, workspace = load_host(args.build)
    translator, files = plugin_files(run, args.variant, args.build)
    if args.probe:
        if args.variant == 'base':
            raise SystemExit('--probe needs the plugin')
        clock = HERE / 'perf_clock/target/release/perf_clock.dll'
        if not clock.is_file():
            raise SystemExit(f'build {clock} first: cargo build --release in eval/perf_clock')
        files['lua/mixed_split_real.lua'] = files.pop('lua/mixed_split.lua')
        files['lua/mixed_split.lua'] = HERE / 'perf_probe.lua'
        files['mixed-input/perf_clock.dll'] = clock
    meta = {'build': str(Path(args.build).resolve()), 'host_eval': str(host), 'variant': args.variant,
            'read': args.read, 'enum': args.enum, 'probe': args.probe, 'warmup': args.warmup,
            'env': str(args.env.resolve()), 'cases': digest(args.cases), 'n_cases': len(cases),
            'files': {d: digest(s) for d, s in files.items()}, 'argv': sys.argv[1:]}
    try:
        meta['commit'] = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=args.build,
                                        capture_output=True, text=True).stdout.strip() or None
    except OSError:
        meta['commit'] = None

    rows = []
    with workspace.private_copy(args.env, parent=args.runs) as root:
        workspace.install(root, translator, files)
        if (root / 'lua/mixed_hooks.lua').is_file():
            meta['files']['lua/mixed_hooks.lua'] = digest(root / 'lua/mixed_hooks.lua')
        meta['memory'] = {'start': memory()}
        t0 = time.perf_counter()
        rime = rime_mod.Rime(args.weasel, root)
        drv = Driver(rime)

        def session():
            sid = rime.session()
            if args.variant == 'off':
                rime.api.RimeSetOption(sid, b'mixed_input_off', 1)
            return sid

        sid = session()
        meta['startup_ms'] = (time.perf_counter() - t0) * 1000
        meta['memory']['session'] = memory()
        for case in cases[:args.warmup]:
            for name, code in case['steps']:
                if code is not None:
                    rime.key(sid, code)
                    drv.menu(sid)
            rime.clear(sid)
            rime.commit(sid)
        seq = 0
        for case in cases:
            typed = 0  # letters typed minus backspaces: the input length for plain letter scripts
            for i, (name, code) in enumerate(case['steps']):
                seq += 1
                if code is None:
                    rime.close(sid)
                    sid = session()
                    continue
                if args.probe:
                    rime.api.RimeSetProperty(sid, b'perf_seq', str(seq).encode())
                k0 = time.perf_counter()
                handled = rime.key(sid, code)
                key_ms = (time.perf_counter() - k0) * 1000
                committed = rime.commit(sid)
                typed = typed + 1 if len(name) == 1 and name.isalpha() else max(typed - (name == 'BS'), 0)
                if args.probe:
                    rime.api.RimeSetProperty(sid, b'perf_seq', f'{seq}r'.encode())
                if args.read == 'menu':
                    read_ms, view = drv.menu(sid)
                elif args.read == 'enum':
                    read_ms, view = drv.enumerate(sid, args.enum)
                else:
                    read_ms, view = 0.0, {}
                rows.append({'case': case['id'], 'kind': case.get('kind'), 'step': i, 'seq': seq, 'key': name,
                             'typed': typed, 'handled': bool(handled),
                             'key_ms': round(key_ms, 4), 'read_ms': round(read_ms, 4),
                             'commit': committed, **view})
            rime.key(sid, KEYS['ESC'])
            rime.clear(sid)
            rime.commit(sid)
        meta['memory']['end'] = memory()
        rime.close(sid)
        rime.finalize()
        meta['memory']['finalized'] = memory()
        probe = (root / 'mixed-input/perf.log')
        probe_lines = probe.read_text(encoding='utf-8').splitlines() if probe.is_file() else []

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta}, ensure_ascii=False) + '\n')
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    if args.probe:
        args.out.with_suffix('.probe.tsv').write_text('\n'.join(probe_lines) + '\n', encoding='utf-8',
                                                     newline='\n')
    print(json.dumps({k: meta[k] for k in ('variant', 'read', 'probe', 'startup_ms', 'memory')}))


if __name__ == '__main__':
    main()
