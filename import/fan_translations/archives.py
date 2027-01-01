"""Read the source ZIPs created by translation_source.py, whichever game build they hold.

source.json lists the tables. Raw/N.jsonl keeps the untouched rows of a replacement
database, Reference/N.jsonl the parsed rows of either kind of source.
"""
import base64
import json
from typing import NamedTuple
import zipfile

from .models import EXCELDB

FORMAT = 1


def table_name(name):
    return name.removesuffix('DBSchema')


class SourceTable(NamedTuple):
    archive: zipfile.ZipFile
    number: int  # Position in source.json, used in the file names.
    info: dict

    @property
    def name(self):
        return table_name(self.info['name'])

    @property
    def is_raw(self):
        """Replacement databases store each game row as one Bytes column."""
        return 'Bytes' in self.info.get('columns', [])

    @property
    def is_indexed(self):
        return f'Reference/{self.number}.jsonl' in self.archive.namelist()

    def _lines(self, folder):
        with self.archive.open(f'{folder}/{self.number}.jsonl') as stream:
            yield from map(json.loads, stream)

    def indexed(self):
        return self._lines('Reference')

    def raw(self):
        """Yield the other columns of each record with its game row."""
        column = self.info['columns'].index('Bytes')
        for record in self._lines('Raw'):
            data = base64.b64decode(record[column]['base64'], validate=True)
            yield record[:column] + record[column + 1:], data


def source_info(archive):
    return json.loads(archive.read('source.json'))


def source_tables(archive):
    return [SourceTable(archive, number, info)
            for number, info in enumerate(source_info(archive)['tables'])]


def replacement_tables(archive, wanted):
    """Validate an ExcelDB archive and return the wanted tables by name."""
    info = source_info(archive)
    if info['formatVersion'] != FORMAT or info['source'] != EXCELDB:
        raise ValueError('Expected a version 1 ExcelDB Replacement ZIP')
    tables = {}
    for table in source_tables(archive):
        if table.name not in wanted:
            continue
        if table.name in tables:
            raise ValueError(f'Ambiguous table {table.name}')
        tables[table.name] = table
    return tables
