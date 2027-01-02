"""Preserve ExcelDB data and index original rows before scene compilation."""
import argparse
import base64
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import zipfile

from fan_translations.archives import FORMAT, table_name
from fan_translations.models import EXCELDB
from fan_translations.tables import CHAT, DIALOG, IDENTITY, PROFILE, SCENARIO, SPOKEN, SUBTITLES, reference
from flatbuffer import FlatRow, rows


def encode(value):
    if isinstance(value, bytes):
        return {'base64': base64.b64encode(value).decode('ascii')}
    raise TypeError(type(value).__name__)


def line(value):
    return (json.dumps(value, default=encode, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def index_table(archive, number, name, records, stats):
    positions = Counter()
    stats.update(indexed=0, unparsed=0)
    with archive.open(f'Reference/{number}.jsonl', 'w', force_zip64=True) as output:
        for ordinal, data in enumerate(records, 1):
            try:
                item = reference(name, FlatRow(data), positions)
            except (struct.error, UnicodeError, IndexError, TypeError, OverflowError):
                item = None
            if item is None:
                stats['unparsed'] += 1
                continue
            output.write(line(dict(row=ordinal, **item)))
            stats['indexed'] += 1


def snapshot(db, archive):
    """Preserve all ordinary user tables, including unknown columns and payloads."""
    tables = []
    query = "SELECT name, type, wr FROM pragma_table_list WHERE schema='main' ORDER BY name"
    for name, kind, without_rowid in db.execute(query):
        if kind == 'view' or name.startswith('sqlite_'):
            continue
        if kind != 'table':
            raise ValueError(f'Unsupported table type {kind}: {name}')
        quoted = '"' + name.replace('"', '""') + '"'
        suffix = '' if without_rowid else ' ORDER BY rowid'
        query = f'SELECT * FROM {quoted}{suffix}'
        cursor = db.execute(query)
        columns = [field[0] for field in cursor.description]
        number = len(tables)
        stats = dict(name=name, columns=columns, rows=0)
        tables.append(stats)
        with archive.open(f'Raw/{number}.jsonl', 'w', force_zip64=True) as out:
            for record in cursor:
                out.write(line(record))
                stats['rows'] += 1
        short = table_name(name)
        if 'Bytes' in columns and short in (*DIALOG, SCENARIO, CHAT, PROFILE):
            blobs = db.execute(f'SELECT Bytes FROM {quoted}{suffix}')
            index_table(archive, number, short, (blob for blob, in blobs), stats)
            if stats['unparsed']:
                if short == SCENARIO:
                    stats['requiresReview'] = True
                print(name, stats['unparsed'], 'rows retained only in Raw')
    return tables


def build(source, target):
    if target.suffix.lower() != '.zip':
        raise ValueError('Choose a .zip output file')
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / 'source.zip'
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            if source.is_dir():
                kind = 'Global reference'
                tables = []
                for name in (SCENARIO, CHAT, PROFILE, 'Localize', *IDENTITY, SPOKEN, *SUBTITLES):
                    if name in ('Localize', *IDENTITY, SPOKEN, *SUBTITLES) and not (source / (name + '.bin')).exists():
                        continue
                    stats = dict(name=name)
                    records = rows(source / (name + '.bin'))
                    index_table(archive, len(tables), name, (r.data for r in records), stats)
                    tables.append(stats)
                    if stats['unparsed']:
                        raise ValueError(f'Unsupported Global layout in {name}')
            else:
                kind = EXCELDB
                with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as db:
                    db.execute('PRAGMA trusted_schema=OFF')
                    db.execute('PRAGMA query_only=ON')
                    db.execute('BEGIN')
                    tables = snapshot(db, archive)
            archive.writestr('source.json', line(dict(formatVersion=FORMAT, source=kind, tables=tables)))
        if target.exists():
            raise FileExistsError(target)
        temp.rename(target)
    print(target, len(tables), 'tables')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Readable SQLite replacement file or Global .import directory')
    parser.add_argument('target', type=Path, help='New source archive (.zip)')
    args = parser.parse_args()
    build(args.source, args.target)
