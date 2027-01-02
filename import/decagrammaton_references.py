"""Capture original source text and optional companion data for later rebuilds."""
import re

import fan_dialogs
import fan_items
import fan_labels
from fan_momotalk import save_reference
import fan_names
import fan_subtitles
from fan_translations.files import read_json, read_table, replace_json, write_json, write_table
from fan_translations.models import DECAGRAMMATON as SOURCE
from fan_translations.paths import english_source, japanese_source

# Source suffix -> native field, runtime map, Japanese Global flatbuffer slot.
FIELDS = {
    'ScenarioCharacterName': {'NameJP': ('Name', 'speakers', 5),
                              'NicknameJP': ('Club', 'clubs', 6)},
    'Localize': {'': ('Text', 'labels', 3)},
    'LocalizeEtc': {'NameJp': ('Name', 'names', 4),
                    'DescriptionJp': ('Description', 'descriptions', 5)},
}


def capture_japanese(raw, pack):
    refs = pack / 'Reference'
    references = {}
    for path in (pack / 'ScenarioScript').glob('*.toml'):
        original = read_table(raw / 'ScenarioScript' / path.name)
        for key in read_table(path):
            if not re.fullmatch(path.stem + '-[1-9][0-9]{0,8}', key):
                raise ValueError(f'Invalid scenario key {key}')
            if key in original:
                references[key] = original[key]
    menus = {}
    for table, fields in FIELDS.items():
        filename = table + 'Excel.toml'
        original = read_table(raw / filename)
        values = {}
        for key, text in read_table(refs / 'TL-TEXT' / filename).items():
            number, _, suffix = key.partition('-')
            if suffix not in fields:
                continue
            if not re.fullmatch('[0-9]{1,10}', number) or int(number) > 0xffffffff:
                raise ValueError(f'Invalid menu key {key}')
            field, category, _ = fields[suffix]
            values[f'{number}-{field}'] = text
            if key in original:
                menus.setdefault(category, {})[number] = original[key]
        if values:
            write_table(pack / filename, values)
    write_json(refs / 'japanese.json', dict(script=references, menus=menus))


def add_english(base, pack):
    """Attach a matching optional snapshot once, including to older packs."""
    source = english_source(base) / 'ScenarioScript'
    target = pack / 'Reference/english.json'
    if target.exists() or not source.is_dir():
        return
    manifest = read_json(pack / 'manifest.json')
    if manifest.get('source') != SOURCE:
        return
    japanese = read_json(pack / 'Reference/japanese.json')['script']
    english = {}
    for group in {key.partition('-')[0] for key in japanese}:
        filename = group + '.toml'
        if not re.fullmatch('[1-9][0-9]{0,17}', group):
            raise ValueError('Invalid reference group')
        if not (source / filename).is_file():
            continue
        originals = read_table(japanese_source(base) / 'ScenarioScript' / filename)
        for key, text in read_table(source / filename).items():
            if key in japanese and japanese[key] == originals.get(key) and text.strip():
                english[key] = text
    if english:
        replace_json(target, english)


def add_neighbors(base, pack):
    """Save nearby JP anchors for apparent command-row translations."""
    target = pack / 'Reference/neighbors.json'
    source = japanese_source(base) / 'ScenarioScript'
    if target.exists() or not source.is_dir():
        return
    if read_json(pack / 'manifest.json').get('source') != SOURCE:
        return
    saved = read_json(pack / 'Reference/japanese.json')['script']
    anchors = {}
    for path in (pack / 'ScenarioScript').glob('*.toml'):
        group = path.stem
        if not re.fullmatch('[1-9][0-9]{0,17}', group):
            continue
        missing = [int(key.split('-')[1]) for key, value in read_table(path).items()
                   if key not in saved and not value.lstrip().startswith('#')
                   and re.fullmatch(group + '-[1-9][0-9]{0,8}', key)]
        if not missing:
            continue
        original = read_table(source / path.name)
        for line in missing:
            if f'{group}-{line}' in original:
                continue
            for dest in range(max(1, line - 5), line + 6):
                key = f'{group}-{dest}'
                if original.get(key):
                    anchors[key] = original[key]
    replace_json(target, anchors)


def add_duplicates(base, pack):
    """Record repeated JP rows even when only the first one was translated."""
    source = japanese_source(base) / 'ScenarioScript'
    target = pack / 'Reference/duplicates.json'
    if target.exists() or not source.is_dir():
        return
    saved = read_json(pack / 'Reference/japanese.json')['script']
    pairs = {}
    for path in (pack / 'ScenarioScript').glob('*.toml'):
        if not re.fullmatch('[1-9][0-9]{0,17}', path.stem):
            continue
        original = read_table(source / path.name)
        for key, jp in original.items():
            if not jp or saved.get(key) != jp:
                continue
            line = int(key.partition('-')[2])
            for dest in range(line + 1, line + 6):
                if original.get(f'{path.stem}-{dest}') == jp:
                    pairs.setdefault(key, []).append(dest)
    replace_json(target, pairs)


def add_item_references(base, pack):
    # Earlier packs preserved the translated descriptions only in TL-TEXT.
    target = pack / 'Reference/item-japanese.json'
    filename = 'LocalizeEtcExcel.toml'
    source = japanese_source(base) / filename
    if target.exists() or not source.is_file():
        return
    originals = read_table(source)
    descriptions = {}
    for key, text in read_table(pack / 'Reference/TL-TEXT' / filename).items():
        number, _, suffix = key.partition('-')
        if suffix == 'DescriptionJp' and key in originals and number.isdecimal() and text.strip():
            descriptions[number] = [originals[key], text]
    replace_json(target, descriptions)


def attach_references(path, target):
    add_english(path.parent, target)
    add_neighbors(path.parent, target)
    add_duplicates(path.parent, target)
    if (target / 'Reference/TL-TEXT').is_dir():
        fan_labels.add_japanese(path.parent, target)
        fan_names.add_japanese(path.parent, target)
        fan_items.add_japanese(path.parent, target)
        add_item_references(path.parent, target)
        fan_dialogs.add_japanese(path.parent, target)
        fan_subtitles.add_japanese(path.parent, target)
        save_reference(path.parent, target, 'japanese')
        save_reference(path.parent, target, 'english')


def load_references(folder):
    def optional(name):
        path = folder / 'Reference' / name
        return read_json(path) if path.exists() else {}

    japanese = read_json(folder / 'Reference/japanese.json')
    return japanese, optional('english.json'), optional('neighbors.json'), optional('duplicates.json')


def restore_descriptions(folder, refs, menus):
    snapshot = folder / 'Reference/item-japanese.json'
    if snapshot.exists() and 'descriptions' not in refs['menus']:
        originals = refs['menus']['descriptions'] = {}
        for key, (original, text) in read_json(snapshot).items():
            originals[key] = original
            number = int(key)
            menus.setdefault('descriptions', {}).setdefault(number if number < 2**31 else number - 2**32, text)
