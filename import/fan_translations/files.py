"""Read and write the JSON, TOML and compressed files of a pack."""
from contextlib import contextmanager
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import tomllib
import zlib


def fingerprint(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()[:32]


@contextmanager
def replacing(path):
    """Yield a temporary path that replaces the target only if the block succeeds."""
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        pending = Path(temp) / path.name
        yield pending
        pending.replace(path)


def read_json(path):
    # Windows editors can add a byte order mark to a file edited by hand.
    try:
        return json.loads(path.read_text('utf-8-sig'))
    except ValueError as error:
        raise ValueError(f'Cannot read {path}: {error}') from error


def write_json(path, data, *, indent=None):
    """Write directly. Use replace_json for a file that is already in use."""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding='utf8')


def replace_json(path, data, *, indent=None):
    with replacing(path) as pending:
        write_json(pending, data, indent=indent)


def load_index(path):
    try:
        with gzip.open(path, 'rt', encoding='utf8') as stream:
            index = json.load(stream)
    except (EOFError, ValueError, zlib.error, gzip.BadGzipFile) as error:
        # A file cut short raises EOFError, which callers do not expect from a read.
        raise ValueError(f'Damaged reference file {path}: {error}') from error
    if not isinstance(index, dict):
        raise ValueError(f'Invalid reference in {path}')
    return index


def save_index(path, index):
    path.parent.mkdir(parents=True, exist_ok=True)
    with replacing(path) as pending:
        with gzip.open(pending, 'wt', encoding='utf8', compresslevel=1) as stream:
            json.dump(index, stream, separators=(',', ':'))


def translation_section(path):
    """Return [translation] unchecked. Callers decide what is valid and how to report it."""
    return tomllib.loads(path.read_text('utf-8-sig')).get('translation')


def read_table(path):
    """Return the strings in [translation]. A missing file is an empty table."""
    if not path.is_file():
        return {}
    data = translation_section(path)
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError(f'Invalid translation table in {path}')
    return data


def write_table(path, entries, *, quote_keys=False):
    """Write [translation]. Quote keys that come from an unchecked source."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf8', newline='\n') as output:
        output.write('[translation]\n')
        for key, value in entries.items():
            line = f'{json.dumps(key) if quote_keys else key} = {json.dumps(value, ensure_ascii=False)}\n'
            # JSON leaves DEL as it is, but TOML forbids it.
            output.write(line.replace('\x7f', '\\u007f'))
