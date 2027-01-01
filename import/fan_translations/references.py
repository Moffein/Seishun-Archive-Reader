"""Saved evidence of the official text a pack was translated from.

Each index is created once, from the pack's source ZIP or from the first game version the
pack meets. Recreating one from a later version would hide every change made in between.
So a damaged index is an error, and only the source ZIP can replace a lost one.
"""
import zipfile

from .files import load_index, read_json, save_index
from .models import EXCELDB
from .paths import source_archive


def load(pack, name):
    """Return a saved index, or None if the pack has none yet."""
    path = pack / 'Reference' / name
    return load_index(path) if path.exists() else None


def save(pack, name, index):
    save_index(pack / 'Reference' / name, index)


def read_source(pack, read):
    """Pass the open source ZIP to read(), or return None if it is missing."""
    path = source_archive(pack)
    if not path.is_file():
        return None
    with zipfile.ZipFile(path) as archive:
        return read(archive)


def rebuild(pack, name, manifest, read_index, report, missing):
    """Recreate a lost ExcelDB index. The replaced column is an edit, never evidence."""
    index = read_source(pack, lambda archive: read_index(archive, manifest.get('column', 'en')))
    if index is None:
        report[missing] = source_archive(pack).name
    else:
        save(pack, name, index)
    return index


def table_index(pack, name, manifest, current, read_index, report, missing):
    """Load the index of a complete table, creating it on first use. None if it cannot be."""
    index = load(pack, name)
    if index:
        return index
    if manifest.get('source') == EXCELDB:
        return rebuild(pack, name, manifest, read_index, report, missing)
    # Native and reference-free MSBA packs start from the first installed extract.
    save(pack, name, current)
    return current


def japanese_menus(pack):
    """The Japanese names and labels kept with a Decagrammaton pack."""
    return read_json(pack / 'Reference/japanese.json')['menus']
