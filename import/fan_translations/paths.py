"""Locations relative to the project root, which is always the working directory."""
from pathlib import Path
import re

ROOT = Path('UserAssets/Translations')
PACKS = ROOT / 'Packs'
CACHE = ROOT / 'Cache'
IMPORTS = ROOT / 'Imports'


def valid_pack_id(name):
    return bool(re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}', name))


def any_case(folder, name):
    """Find a community folder however its name is capitalized, on Linux as on Windows."""
    path = folder / name
    if path.exists() or not folder.is_dir():
        return path
    matches = [child for child in folder.iterdir() if child.name.lower() == name.lower()]
    return matches[0] if len(matches) == 1 else path


def japanese_source(base):
    return any_case(base, 'RAW-TEXT-JP-Jp')


def english_source(base):
    return any_case(base, 'RAW-TEXT-GL-En')


def source_archive(pack):
    """The preserved source ZIP beside a pack, also while an update is staged."""
    return pack.parent.parent / 'Imports' / (pack.name + '.zip')
