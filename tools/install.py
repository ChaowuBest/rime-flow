"""Add the mixed-input plugin to a Wanxiang user directory, or take it out again.

Only new files are added, plus one marked block at the end of wanxiang.custom.yaml. Existing
files, dictionaries and learning records are not touched. Nothing is deployed: redeploy from
the Weasel menu afterwards.
"""
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

if __package__:
    from .build_pack import NAME, build
else:
    from build_pack import NAME, build

PROJECT = Path(__file__).resolve().parents[1]
CUSTOM = 'wanxiang.custom.yaml'
BEGIN, END = '  # >>> rime-mixed-input\n', '  # <<< rime-mixed-input\n'
LINES = {
    'engine/translators/@next': 'lua_translator@*mixed_split',
    'switches/@next': '{name: mixed_input_off, states: [混输开, 混输关]}',
}
PACK_LINE = {'translator/packs/@next': NAME}


def plan(terms):
    files = {
        'lua/mixed_split.lua': PROJECT / 'lua/mixed_split.lua',
        'mixed-input/rime_mixed_input.dll': PROJECT / 'target/release/rime_mixed_input.dll',
        'mixed-input/english.tsv': PROJECT / 'private/english.tsv',
        'mixed-input/pinyin.tsv': PROJECT / 'private/pinyin.tsv',
    }
    if terms:
        files['mixed-input/terms.tsv'] = terms
    return files


def add_block(text, lines):
    """`text` with the block appended to its patch, or an error when that is not safe."""
    if BEGIN in text:
        raise SystemExit('already installed; uninstall first to upgrade')
    if not text.strip():
        text = 'patch:\n'
    top = re.findall(r'^[^\s#].*$', text, re.M)
    body = re.findall(r'^( +)[^\s#-]', text, re.M)
    taken = [key for key in lines if re.search(rf'^\s*["\']?{re.escape(key)}["\']?\s*:', text, re.M)]
    if top != ['patch:'] or (body and min(map(len, body)) != 2) or '\t' in text or taken:
        raise SystemExit(f'{CUSTOM} has a layout or keys this script cannot extend safely {taken or ""}; '
                         'add these lines under "patch:" yourself:\n'
                         + ''.join(f'  {k}: {v}\n' for k, v in lines.items()))
    if not text.endswith('\n'):
        text += '\n'
    return text + BEGIN + ''.join(f'  {k}: {v}\n' for k, v in lines.items()) + END


def read(path):
    return path.read_bytes().decode('utf-8') if path.exists() else ''


def write(path, text):
    tmp = path.with_name(path.name + '.mixed-input.tmp')
    tmp.write_bytes(text.encode('utf-8'))
    os.replace(tmp, path)


def install(user, terms=None):
    if not (user / 'wanxiang.schema.yaml').is_file():
        raise SystemExit(f'{user} is not a Wanxiang user directory')
    files = plan(terms)
    missing = [str(p) for p in files.values() if not p.is_file()]
    if missing:
        raise SystemExit('build the plugin and its word lists first; missing: ' + ', '.join(missing))
    pack = ''
    if terms:
        pack, count, skipped = build(terms.read_text(encoding='utf-8').splitlines())
        print(f'{count} Chinese terms, {skipped} skipped because their reading is unknown')
        pack = pack if count else ''
    original = read(user / CUSTOM)
    # Windows line endings are kept: the block is written in the file's own style.
    crlf = '\r\n' in original
    text = add_block(original.replace('\r\n', '\n'), {**LINES, **(PACK_LINE if pack else {})})
    existing = [n for n in [*files, f'{NAME}.dict.yaml'] if (user / n).exists()]
    if existing:
        raise SystemExit('these files already exist and were left alone: ' + ', '.join(existing))
    if original:
        backup = user / (CUSTOM + '.before-mixed-input')
        if not backup.exists():
            shutil.copyfile(user / CUSTOM, backup)
    for name, source in files.items():
        (user / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, user / name)
    if pack:
        (user / f'{NAME}.dict.yaml').write_text(pack, encoding='utf-8', newline='\n')
    write(user / CUSTOM, text.replace('\n', '\r\n') if crlf else text)
    print('Installed. Redeploy Rime to load it.')


def uninstall(user):
    text = read(user / CUSTOM)
    nl = '\r\n' if '\r\n' in text else '\n'
    begin, end = (m.replace('\n', nl) for m in (BEGIN, END))
    names = [*plan(True), f'{NAME}.dict.yaml', f'build/{NAME}.table.bin']
    if begin not in text:
        # Only finish an earlier uninstall; a script of that name may belong to someone else.
        names.remove('lua/mixed_split.lua')
    else:
        if text.count(begin) != 1 or text.count(end) != 1 or text.index(end) < text.index(begin):
            raise SystemExit(f'the marked block in {CUSTOM} was edited; remove it by hand')
        head, rest = text.split(begin)
        text = head + rest.split(end)[1]
        if text.strip() == 'patch:':
            (user / CUSTOM).unlink()
        else:
            write(user / CUSTOM, text)
    stuck = []
    for name in names:
        try:
            (user / name).unlink(missing_ok=True)
        except PermissionError:
            stuck.append(name)
    folder = user / 'mixed-input'
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
    elif (folder / 'learned.tsv').exists():
        print(f'Kept the remembered choices in {folder / "learned.tsv"}')
    if stuck:
        print('The plugin is switched off, but Rime still holds: ' + ', '.join(stuck)
              + '. Redeploy or restart Weasel, then run uninstall again.', file=sys.stderr)
        return 1
    print('Removed. Redeploy Rime to finish.')
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('install', 'uninstall'))
    p.add_argument('user', type=Path, help='Rime user directory, for example %%APPDATA%%\\Rime')
    p.add_argument('--terms', type=Path, help='reviewed terms.tsv made by prepare.py')
    args = p.parse_args()
    if args.action == 'install':
        install(args.user, args.terms)
    else:
        sys.exit(uninstall(args.user))


if __name__ == '__main__':
    main()
