from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


CHECK = Path(__file__).resolve().parents[1] / 'android/fcitx5/check_apk.py'
DATA = 'assets/usr/share/rime-data/'


def payload(abi):
    machine = 183 if abi == 'arm64-v8a' else 62
    header = b'\x7fELF\x02\x01\x01' + bytes(9) + b'\x03\x00' + machine.to_bytes(2, 'little') + bytes(44)
    files = {f'lib/{abi}/lib{name}.so': header for name in (
        'rime', 'rime_mixed_input', 'rime_flow_voice_android', 'sherpa-onnx-c-api', 'onnxruntime',
    )}
    for name in ('default.yaml', 'default.custom.yaml', 'wanxiang.schema.yaml', 'wanxiang.custom.yaml',
                 'wanxiang.dict.yaml', 'custom_phrase.dict.yaml', 'mixed_birds.dict.yaml',
                 'mixed-input/pinyin.tsv', 'mixed-input/english.tsv', 'mixed-input/segment.params',
                 'mixed-input/sentence.model', 'lua/mixed_hooks.lua', 'lua/mixed_split.lua',
                 'lua/mixed_recent.lua', 'lua/mixed_rank.lua', 'lua/mixed_revise_menu.lua'):
        files[DATA + name] = b'bundled data'
    return files


class AndroidApkTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.apk = Path(temp.name) / 'release.apk'

    def package(self, files):
        with zipfile.ZipFile(self.apk, 'w') as archive:
            for name, content in files.items():
                archive.writestr(name, content)

    def check(self, abi='arm64-v8a', error=None):
        result = subprocess.run([sys.executable, '-B', str(CHECK), str(self.apk), '--abi', abi],
                                capture_output=True, text=True)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_release_payload_without_optional_emoji_adapter(self):
        for abi in ('arm64-v8a', 'x86_64'):
            with self.subTest(abi=abi):
                self.package(payload(abi))
                self.check(abi)

    def test_missing_asset(self):
        for name in ('mixed-input/sentence.model', 'wanxiang.schema.yaml', 'lua/mixed_hooks.lua',
                     'mixed-input/english.tsv'):
            with self.subTest(name=name):
                files = payload('arm64-v8a')
                del files[DATA + name]
                self.package(files)
                self.check(error=DATA + name)

    def test_empty_voice_runtime(self):
        files = payload('arm64-v8a')
        files['lib/arm64-v8a/libonnxruntime.so'] = b''
        self.package(files)
        self.check(error='libonnxruntime.so')

    def test_wrong_abi_inside_correct_folder(self):
        files = payload('arm64-v8a')
        files['lib/arm64-v8a/librime_mixed_input.so'] = payload('x86_64')['lib/x86_64/librime_mixed_input.so']
        self.package(files)
        self.check(error='librime_mixed_input.so')

    def test_mixed_abi_package(self):
        self.package({**payload('arm64-v8a'), **payload('x86_64')})
        self.check(error='lib/x86_64/')

    def test_corrupt_word_data_with_intact_zip_directory(self):
        files = payload('arm64-v8a')
        files[DATA + 'mixed-input/pinyin.tsv'] = b'original words'
        self.package(files)
        self.apk.write_bytes(self.apk.read_bytes().replace(b'original words', b'damaged! words'))
        self.check(error='pinyin.tsv')
