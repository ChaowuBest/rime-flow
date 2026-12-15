"""Download the public corpora used by the evaluation into an ignored directory.

Sources and licences:
- ASCEND (CAiRE/ASCEND on Hugging Face), CC BY-SA 4.0. Mandarin-English code-switching
  conversation transcripts. Only the text columns are fetched, not the audio.
- Tatoeba Mandarin sentences, CC BY 2.0 FR.
"""
import argparse
import bz2
import json
import time
import urllib.request
from pathlib import Path

ROWS = 'https://datasets-server.huggingface.co/rows?dataset=CAiRE/ASCEND&config=main&split={}&offset={}&length=100'
TATOEBA = 'https://downloads.tatoeba.org/exports/per_language/cmn/cmn_sentences.tsv.bz2'
KEEP = ('id', 'transcription', 'language', 'session_id', 'topic')


def get(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except OSError:
            if attempt == 4:
                raise
            time.sleep(10 * 2 ** attempt)


def ascend(out):
    for split in ('validation', 'test'):
        path = out / f'ascend-{split}.jsonl'
        if path.exists():
            continue
        rows, offset, total = [], 0, None
        while total is None or offset < total:
            page = json.loads(get(ROWS.format(split, offset)))
            total = page['num_rows_total']
            rows += [{k: r['row'][k] for k in KEEP} for r in page['rows']]
            offset += 100
            time.sleep(1)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
        tmp.replace(path)
        print(split, len(rows))


def tatoeba(out):
    path = out / 'tatoeba-cmn.tsv'
    if not path.exists():
        path.write_bytes(bz2.decompress(get(TATOEBA)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=Path('.work/data'))
    out = p.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    ascend(out)
    tatoeba(out)


if __name__ == '__main__':
    main()
