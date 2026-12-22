"""Check the bundled keyboard and voice payload of a single-ABI release APK."""

import argparse
import zipfile
import zlib


ELF_MACHINE = {'arm64-v8a': 183, 'x86_64': 62}
LIBRARIES = (
    'librime.so', 'librime_mixed_input.so', 'librime_flow_voice_android.so',
    'libsherpa-onnx-c-api.so', 'libonnxruntime.so',
)
RIME_DATA = (
    'default.yaml', 'default.custom.yaml', 'wanxiang.schema.yaml', 'wanxiang.custom.yaml',
    'wanxiang.dict.yaml', 'custom_phrase.dict.yaml', 'mixed_birds.dict.yaml',
    'mixed-input/english.tsv', 'mixed-input/pinyin.tsv', 'mixed-input/sentence.model',
    'mixed-input/segment.params', 'lua/mixed_hooks.lua', 'lua/mixed_split.lua',
    'lua/mixed_recent.lua', 'lua/mixed_rank.lua', 'lua/mixed_revise_menu.lua',
)


def check_apk(path, abi):
    required = {f'lib/{abi}/{name}' for name in LIBRARIES}
    required.update(f'assets/usr/share/rime-data/{name}' for name in RIME_DATA)
    with zipfile.ZipFile(path) as apk:
        for entry in apk.infolist():
            name = entry.filename
            if name.startswith('lib/') and name.endswith('.so') and not name.startswith(f'lib/{abi}/'):
                raise ValueError(f'unexpected library for {abi}: {name}')
            if name not in required:
                continue
            if apk.getinfo(name) is not entry:
                raise ValueError(f'duplicate file: {name}')
            required.remove(name)
            if not entry.file_size:
                raise ValueError(f'empty file: {name}')
            with apk.open(entry) as data:
                if name.endswith('.so'):
                    # ELF64, little endian; e_machine detects binaries copied into the wrong ABI folder.
                    header = data.read(20)
                    if (not header.startswith(b'\x7fELF\x02\x01') or len(header) != 20
                            or int.from_bytes(header[18:20], 'little') != ELF_MACHINE[abi]):
                        raise ValueError(f'expected {abi} ELF library: {name}')
                # Read through EOF for ZIP CRC verification without buffering the model in memory.
                while data.read(1024 * 1024):
                    pass
        if required:
            raise ValueError('missing files: ' + ', '.join(sorted(required)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk')
    parser.add_argument('--abi', required=True, choices=ELF_MACHINE)
    args = parser.parse_args()
    try:
        check_apk(args.apk, args.abi)
    except (OSError, ValueError, zipfile.BadZipFile, EOFError, zlib.error, RuntimeError) as error:
        parser.exit(1, f'{args.apk}: {error}\n')
    print(f'{args.apk}: {args.abi} keyboard and voice payload OK')


if __name__ == '__main__':
    main()
