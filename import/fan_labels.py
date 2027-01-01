"""Match Localize overrides before the viewer projects them into library and UI fields."""
from pathlib import Path

from fan_translations.archives import source_tables
from fan_translations.files import read_table, save_index
from fan_translations.localized_fields import build, match, trust_japanese
from fan_translations.paths import english_source, japanese_source
from fan_translations.references import japanese_menus, load, table_index
from fan_translations.tables import localized, raw_fields
from flatbuffer import rows

INDEX = 'labels-v1.json.gz'


def archive_index(archive, exclude=None):
    for table in source_tables(archive):
        if table.name != 'Localize':
            continue
        if table.is_raw:
            return build(((key[0], fields['Text']) for key, fields in raw_fields(table)), exclude)
        return build((row['id'], row['text']) for row in table.indexed())
    return {}


def add_japanese(base, pack):
    path = pack / 'Reference' / INDEX
    en = english_source(base) / 'LocalizeExcel.toml'
    if path.exists():
        return
    jp = read_table(japanese_source(base) / 'LocalizeExcel.toml')
    if jp:
        english = read_table(en)
        save_index(path, build((key, {'ja': text, 'en': english.get(key, '')})
                               for key, text in jp.items() if key.isdecimal()))


def references(pack, manifest, current, japanese, report):
    if japanese:
        original = load(pack, INDEX) or {}
        return original, trust_japanese(original, japanese_menus(pack).get('labels', {}))
    original = table_index(pack, INDEX, manifest, current, archive_index, report, 'missingLabelReference')
    if original is None:
        original = {}
    return original, original


def verify(pack, manifest, menus, japanese, report, resolve_ui_keys):
    """Return the verified labels and the current IDs of the viewer's own labels."""
    labels = menus.get('labels')
    if not labels:
        return {}
    current = build((row.int32(1), localized(row, 2))
                    for row in rows(Path('.import/Localize.bin')) if row.count == 6)
    original, anchors = references(pack, manifest, current, japanese, report)
    accepted, moved, excluded = match(labels, original, current, anchors)
    if moved:
        report['movedLabels'] = moved
    if excluded:
        report.setdefault('excludedMenu', {})['labels'] = excluded
    return dict(labels=accepted, uiKeys=resolve_ui_keys(current))
