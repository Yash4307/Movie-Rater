"""Verify and extract the pinned GroupLens release before training."""
import csv
import hashlib
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'vendor' / 'movielens'
DATASET = 'ml-latest-small'
SCHEMAS = {
    'links.csv': 'movieId,imdbId,tmdbId',
    'movies.csv': 'movieId,title,genres',
    'ratings.csv': 'userId,movieId,rating,timestamp',
    'tags.csv': 'userId,movieId,tag,timestamp',
}


def prepare():
    archive = VENDOR / f'{DATASET}.zip'
    expected, filename = (VENDOR / 'SHA256SUMS').read_text().split()
    if filename != archive.name or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError('MovieLens archive checksum mismatch.')
    with ZipFile(archive) as z:
        damaged = z.testzip()
        if damaged:
            raise ValueError(f'ZIP integrity check failed for {damaged}.')
        for name, header in SCHEMAS.items():
            with z.open(f'{DATASET}/{name}') as source, TextIOWrapper(source, encoding='utf-8', newline='') as f:
                rows = csv.reader(f, strict=True)
                columns = header.split(',')
                if next(rows, None) != columns:
                    raise ValueError(f'Invalid header in {name}.')
                count = 0
                for row in rows:
                    if len(row) != len(columns):
                        raise ValueError(f'Invalid row in {name} at line {rows.line_num}.')
                    count += 1
                if not count:
                    raise ValueError(f'Empty file: {name}.')
                print(f'{name}: {count} rows')
        for name in (*SCHEMAS, 'README.txt'):
            z.extract(f'{DATASET}/{name}', ROOT / 'data')
    print(f'Verified {archive.name} ({expected}) and extracted data/{DATASET}.')


if __name__ == '__main__':
    prepare()
