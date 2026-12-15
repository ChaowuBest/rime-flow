"""Smoke-test a trusted Weasel DLL and local Wanxiang build in a temporary directory."""
import argparse
import ctypes as c
import os
import shutil
import tempfile
from pathlib import Path


class Traits(c.Structure):
    _fields_ = [('size', c.c_int)] + [(n,c.c_char_p) for n in
        ('shared','user','distribution','code','version','app')] + [
        ('modules',c.c_void_p),('level',c.c_int),('logs',c.c_char_p),
        ('prebuilt',c.c_char_p),('staging',c.c_char_p)]


class Commit(c.Structure):
    _fields_ = [('size',c.c_int),('text',c.c_char_p)]


def probe(weasel, root):
    with os.add_dll_directory(str(weasel)):
        api = c.CDLL(str(weasel / 'rime.dll'))
    session = c.c_size_t
    api.RimeCreateSession.restype = session
    api.RimeProcessKey.argtypes = [session, c.c_int, c.c_int]
    api.RimeGetCommit.argtypes = [session, c.POINTER(Commit)]
    api.RimeFreeCommit.argtypes = [c.POINTER(Commit)]
    api.RimeSelectSchema.argtypes = [session, c.c_char_p]
    api.RimeDestroySession.argtypes = [session]
    traits = Traits(c.sizeof(Traits)-4, str(weasel/'data').encode(), str(root).encode(),
                    b'Rime',b'Weasel',b'1',b'rime.mixed.probe',None,3,str(root).encode())
    api.RimeSetup(c.byref(traits))
    api.RimeInitialize(c.byref(traits))
    sid = api.RimeCreateSession()
    try:
        if not sid or not api.RimeSelectSchema(sid,b'wanxiang'):
            raise RuntimeError('cannot select Wanxiang')
        for letters, key, expected in [('zhongwenandenglishhunshu',32,'中文 and English 混输'),
                                       ('wozaiyongherdr',32,'我在用 herdr'),
                                       ('bangwodakaiherdr',32,'帮我打开 herdr'),
                                       ('nihao',32,'你好'), ('wozaiyongherdr',0xff0d,'wozaiyongherdr')]:
            for char in letters:
                api.RimeProcessKey(sid,ord(char),0)
            api.RimeProcessKey(sid,key,0)
            commit = Commit(c.sizeof(Commit)-4,None)
            if not api.RimeGetCommit(sid,c.byref(commit)):
                raise RuntimeError(f'{letters}: no commit')
            try:
                if commit.text.decode() != expected:
                    raise RuntimeError(f'{letters}: unexpected result')
            finally:
                api.RimeFreeCommit(c.byref(commit))
    finally:
        if sid:
            api.RimeDestroySession(sid)
        api.RimeFinalize()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('weasel', type=Path)
    p.add_argument('rime', type=Path)
    p.add_argument('lexicon', type=Path)
    args = p.parse_args()
    project = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        for folder in ('build','lua','opencc'):
            shutil.copytree(args.rime/folder, root/folder, ignore=shutil.ignore_patterns('*.userdb'))
        for gram in args.rime.glob('*.gram'):
            shutil.copyfile(gram, root/gram.name)
        schema = root/'build/wanxiang.schema.yaml'
        src = schema.read_text(encoding='utf-8')
        marker = '  translators:\n'
        if src.count(marker) != 1 or '@*mixed_input' in src:
            raise ValueError('expected a clean compiled Wanxiang schema')
        schema.write_text(src.replace(marker,marker+'    - lua_translator@*mixed_input\n'),
                          encoding='utf-8',newline='\n')
        data = root/'mixed-input'
        data.mkdir()
        shutil.copyfile(project/'lua/mixed_input.lua',root/'lua/mixed_input.lua')
        shutil.copyfile(project/'target/release/rime_mixed_input.dll',data/'rime_mixed_input.dll')
        shutil.copyfile(args.lexicon,data/'merged_lexicon.bin')
        (data/'terms.tsv').write_text('herdr\therdr\t2\n',encoding='utf-8')
        probe(args.weasel.resolve(),root)
    print('Isolated Weasel smoke test passed.')


if __name__ == '__main__':
    main()
