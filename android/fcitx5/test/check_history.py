"""Inspect an isolated emulator's synthetic Room snapshot, including uncheckpointed pages."""

import sqlite3
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def check(directory, phase):
    path = directory / 'clbdb'
    require(path.is_file(), 'No production clipboard database')
    legacy = phase == 'legacy'
    # Scan before connecting: opening a copied WAL database may checkpoint it.
    for file in directory.glob('clbdb*'):
        payload = file.read_bytes()
        for encoding in ('utf-8', 'utf-16le', 'utf-16be'):
            if not legacy:
                require('FlowFixture-'.encode(encoding) not in payload,
                        f'Unprotected clipboard data in {file.name}')
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'Damaged database')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        require(version == (4 if legacy else 5), f'Unexpected schema {version}')
        require(db.execute('SELECT count(*),sum(sensitive) FROM clipboard WHERE deleted=0').fetchone()
                == (3, 1), 'Wrong deduplication or sensitive flag')
        if legacy:
            require(db.execute('SELECT text,sensitive FROM clipboard ORDER BY text,sensitive').fetchall()
                    == [('FlowFixture-A42', 0), ('FlowFixture-A42', 1), ('FlowFixture-B73', 0)],
                    'Previous keyboard did not persist the migration fixture')
        else:
            require(db.execute('SELECT length(iv),length(keys),cleanup FROM envelope').fetchall()
                    == [(12, 80, 0)], 'Envelope missing or plaintext cleanup incomplete')
            keys, = db.execute('SELECT keys FROM envelope').fetchone()
            require((keys == bytes(80)) == (phase == 'locked'), 'Wrong or silently replaced envelope')
            require(db.execute('SELECT count(distinct tag),count(distinct iv),min(length(body)) FROM clipboard').fetchone()
                    == (3, 3, len(b'FlowFixture-A42') + 16), 'Missing or repeated record data')
    print(f'{phase}: Room v{version}, three synthetic records checked')


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve(), sys.argv[2])
