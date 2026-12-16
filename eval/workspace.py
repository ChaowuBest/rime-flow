"""Private working copies of a Rime directory. The source is only ever read."""
import contextlib
import hashlib
import shutil
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCHEMA = 'build/wanxiang.schema.yaml'
MARKER = '  translators:\n'
# Learning records, sync data and device state stay behind; so does any installed plugin.
SKIP = shutil.ignore_patterns('*.userdb', '*.userdb.*', '*.backup', 'sync', 'mixed-input', '*.log',
                              'installation.yaml', 'user.yaml')


@contextlib.contextmanager
def private_copy(source, parent=PROJECT / '.work/runs'):
    """Yield a fresh copy of `source` and delete only that copy afterwards."""
    source = Path(source).resolve()
    if not (source / SCHEMA).is_file():
        raise SystemExit(f'{source} has no deployed Wanxiang schema ({SCHEMA})')
    parent = Path(parent).resolve()
    if parent == source or source in parent.parents:
        raise SystemExit(f'working copies cannot live inside their source {source}')
    parent.mkdir(parents=True, exist_ok=True)
    box = Path(tempfile.mkdtemp(prefix='rime-', dir=parent))
    try:
        # Links are followed, so the copy holds plain files and cannot lead back out.
        shutil.copytree(source, box / 'user', ignore=SKIP)
        original = box / 'user' / (SCHEMA + '.orig')
        if original.exists():
            original.replace(box / 'user' / SCHEMA)
        yield box / 'user'
    finally:
        shutil.rmtree(box, ignore_errors=True)
        if box.exists():
            print(f'could not remove the working copy {box}', file=sys.stderr)


def install(root, translator, files, *, hooks=True):
    """Add the plugin to a directory made by private_copy."""
    schema = root / SCHEMA
    text = schema.read_text(encoding='utf-8')
    if text.count(MARKER) != 1 or '@*mixed_' in text:
        raise SystemExit('expected a compiled Wanxiang schema without this plugin')
    if translator:
        text = text.replace(MARKER, MARKER + f'    - {translator}\n')
    last = '    - uniquifier\n'
    if translator and translator.endswith('mixed_split') and last in text:
        # Replays of the old Lua and standalone experiments must not name absent hooks.
        source = files.get('lua/mixed_split_real.lua') or files.get('lua/mixed_split.lua')
        lua = Path(source).read_text(encoding='utf-8') if source and hooks else ''
        if 'function M.P.func(key,' in lua and 'function M.D.func(' in lua:
            files = {**files, 'lua/mixed_hooks.lua': PROJECT / 'lua/mixed_hooks.lua'}
            text = text.replace('  processors:\n', '  processors:\n    - "lua_processor@*mixed_hooks*P"\n', 1)
            text = text.replace('  filters:\n', '  filters:\n    - "lua_filter@*mixed_hooks*D"\n', 1)
            text = text.replace(last, last + '    - "lua_filter@*mixed_hooks*F"\n')
        else:
            text = text.replace(last, last + '    - "lua_filter@*mixed_split*F"\n')
    schema.write_text(text, encoding='utf-8', newline='\n')
    for dest, source in files.items():
        (root / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, root / dest)


def add_pack(rime_class, weasel, root, pack):
    """Deploy a dictionary pack in a private copy, before install()."""
    if (root / 'wanxiang.custom.yaml').exists():
        raise SystemExit('the copy already has wanxiang.custom.yaml; packs are only tested on a stock schema')
    shutil.copyfile(pack, root / pack.name)
    name = pack.name.removesuffix('.dict.yaml')
    (root / 'wanxiang.custom.yaml').write_text(f'patch:\n  translator/packs:\n    - {name}\n',
                                               encoding='utf-8', newline='\n')
    rime = rime_class(weasel, root)
    rime.deploy()
    rime.finalize()
    if not (root / f'build/{name}.table.bin').is_file():
        raise SystemExit(f'{pack} was not compiled')


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()[:16]
