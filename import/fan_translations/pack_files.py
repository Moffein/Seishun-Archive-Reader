"""Read and validate the editable files of an installed pack."""
from dataclasses import dataclass
from pathlib import Path
import re

from .files import read_json, read_table, translation_section
from .models import OFFICIAL, Manifest
from .paths import valid_pack_id

MENU_TABLES = (
    ('ScenarioCharacterName', {'Name': 'speakers', 'Club': 'clubs'}),
    ('Localize', {'Text': 'labels'}),
    ('LocalizeEtc', {'Name': 'names', 'Description': 'descriptions'}),
)


# These viewer headings have no standalone Global Localize row. Match only
# stable keys, never fragments of unrelated missions or translated titles.
EVENT_HEADINGS = {
    'Like No Tomorrow', 'Daily Stories', 'Training Events', 'Character Events', 'Endings',
    'Hi-Lo Ha-Lo', "The Justice Task Force's Perpetual Summer Vacation",
}


def read_event_headings(folder):
    result = {}
    for key, value in read_table(folder / 'EventHeadings.toml').items():
        if key not in EVENT_HEADINGS:
            raise ValueError(f'Unknown EventHeadings.toml key: {key}')
        if value.strip():
            result[key] = value.strip()
    return result


@dataclass(frozen=True)
class PackFiles:
    """A pack as written on disk. Matchers work on copies, never on these tables."""
    folder: Path
    manifest: Manifest
    settings: dict  # The part of the manifest that the browser needs.
    groups: dict  # Scenario group -> raw line -> text
    headings: dict  # Viewer-only event labels, shared by all source formats.
    menus: dict  # Field name -> signed localization ID -> text

    @property
    def source(self):
        return self.manifest.get('source')


def read_menus(folder):
    result = {}
    for table, fields in MENU_TABLES:
        path = folder / (table + 'Excel.toml')
        if not path.exists():
            continue
        entries = translation_section(path)
        if not isinstance(entries, dict):
            raise ValueError(f'{path.name}: missing [translation]')
        for key, value in entries.items():
            raw, _, field = key.partition('-')
            if field not in fields:
                continue
            if not raw.isdecimal() or int(raw) > 0xffffffff or not isinstance(value, str):
                raise ValueError(f'{path.name}: invalid entry {key}')
            if value.strip():
                number = int(raw)
                if number >= 2**31:
                    number -= 2**32
                result.setdefault(fields[field], {})[number] = value
    return result


def read_scripts(folder):
    groups = {}
    for path in sorted((folder / 'ScenarioScript').glob('*.toml')):
        values = translation_section(path)
        if not isinstance(values, dict):
            raise ValueError(f'{path.name}: missing [translation]')
        for key, text in values.items():
            if not re.fullmatch('[1-9][0-9]{0,17}-[1-9][0-9]{0,8}', key):
                raise ValueError(f'{path.name}: invalid row {key}')
            group, line = map(int, key.split('-'))
            if str(group) != path.stem or not isinstance(text, str) or len(text) > 65536:
                raise ValueError(f'{path.name}: invalid translation for {key}')
            if text.strip():
                groups.setdefault(group, {})[line] = text
    return groups


def typography(style):
    options = {}
    if isinstance(style, dict):
        if style.get('font') in OFFICIAL:
            options['font'] = style['font']
        for field in ('dialogueScale', 'captionScale'):
            value = style.get(field)
            if type(value) in (int, float) and 0.75 <= value <= 1.25:
                options[field] = value
    return options


def read_pack(folder):
    manifest = read_json(folder / 'manifest.json')
    if (not isinstance(manifest, dict) or manifest.get('formatVersion') != 1
            or manifest.get('id') != folder.name):
        raise ValueError('Expected formatVersion 1 and an id matching the folder name')
    if not valid_pack_id(folder.name):
        raise ValueError('Invalid pack ID')
    if manifest.get('fallback') not in OFFICIAL:
        raise ValueError('Expected an official fallback language')
    for key in ('name', 'language'):
        if not isinstance(manifest.get(key), str) or not 1 <= len(manifest[key].strip()) <= 100:
            raise ValueError(f'Invalid {key}')
    groups, menus = read_scripts(folder), read_menus(folder)
    headings = read_event_headings(folder)
    if not groups and not menus and not headings and not (
            (folder / 'LocalizeCharProfileExcel.toml').is_file()
            or any((folder / 'AcademyMessangerExcel').glob('*.toml'))):
        raise ValueError('No scenario translations found')
    settings = {key: manifest[key] for key in ('id', 'name', 'language', 'fallback')}
    if options := typography(manifest.get('typography')):
        settings['typography'] = options
    return PackFiles(folder, manifest, settings, groups, headings, menus)
