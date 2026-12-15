"""Exercise the locked decoder and opt-in user weights without installing an IME."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from prepare import build


def require(value, message):
    if not value:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lexicon', type=Path)
    parser.add_argument('--exe', type=Path, default=Path('target/release/mixed-query.exe'))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        shutil.copyfile(args.lexicon, data / 'merged_lexicon.bin')
        terms = data / 'terms.tsv'

        def query(*cases):
            result = subprocess.run([args.exe.resolve(), data], input='\n'.join(cases) + '\n',
                                    text=True, encoding='utf-8', stdout=subprocess.PIPE, check=True)
            outputs = result.stdout.splitlines()
            require(len(outputs) == len(cases), 'missing output')
            return outputs

        mixed = ['zhongwenandenglishhunshu', 'bangwocheckyixia', 'yongpythonxiegejiaoben']
        probes = ['wozaiyongherdr', 'bangwodakaiherdr', 'dakaiyunlingapi']
        expected = ['我在用 herdr', '帮我打开 herdr', '打开云翎 API']
        require(query(*mixed) == ['中文 and English 混输', '帮我 check 一下', '用 Python 写个脚本'],
                'mixed input regression')
        require(query('nihao', 'zhongwen', 'abcd_ef', 'A' * 65) == [''] * 4, 'fallback regression')
        baseline = query(*probes)
        require(all(a != b for a, b in zip(baseline, expected)), 'refresh negative controls')
        notes = data / 'notes.md'
        notes.write_text('`herdr` is a tool. Try `herdr`.', encoding='utf-8')
        ih = data / 'ih.csv'
        ih.write_text('word,timestamp_raw,input_count\n云翎,20,2\n', encoding='utf-8')
        rows, _ = build([('notes', notes), ('ih', ih)])
        terms.write_text(''.join(f'{w}\t{c}\t{n}\n' for w, c, n in rows), encoding='utf-8')
        require(query(*probes) == expected, 'personal terms were not used inside sentences')
        for a, b, target in [(1, 8, '云铃'), (8, 1, '云翎')]:
            terms.write_text(f'云翎\tyunling\t{a}\n云铃\tyunling\t{b}\n', encoding='utf-8')
            require(query('dakaiyunlingapi') == [f'打开{target} API'], 'frequency regression')
        terms.write_text('invalid', encoding='utf-8')
        result = subprocess.run([args.exe.resolve(), data], capture_output=True, input=b'')
        require(result.returncode != 0 and b'invalid lexicon' in result.stderr, 'invalid row accepted')
        terms.unlink()
        require(query(*probes) == baseline, 'rollback regression')
    print('Mixed decoding, local term import, homophones, invalid data and rollback passed.')


if __name__ == '__main__':
    main()
