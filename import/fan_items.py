"""Verify LocalizeEtc fields before binding them to reward items and Unique Items."""
from pathlib import Path

from fan_translations.files import read_json, read_table, save_index
from fan_translations.paths import english_source, japanese_source
from fan_translations.references import japanese_menus, load, table_index
from fan_translations.tables import archived_identities, identity
from fan_translations.localized_fields import build, match, trust_japanese
from flatbuffer import rows

INDEX = 'items-v1.json.gz'
FIELDS = {'names': 'Name', 'descriptions': 'Description'}


def index(records, exclude=None):
    records = list(records)
    return {field: build(((row['id'], row[field]) for row in records if field in row), exclude)
            for field in FIELDS}


def archive_index(archive, exclude=None):
    records = (row for _, row in archived_identities(archive, ('LocalizeEtc',)))
    return index(records, exclude)


def add_japanese(base, pack):
    path = pack / 'Reference' / INDEX
    if path.exists():
        return
    jp = read_table(japanese_source(base) / 'LocalizeEtcExcel.toml')
    if not jp:
        return
    en = read_table(english_source(base) / 'LocalizeEtcExcel.toml')
    result = {}
    for field, prefix in FIELDS.items():
        suffix = '-' + prefix + 'Jp'
        result[field] = build((key, {'ja': value, 'en': en.get(key + '-' + prefix + 'En', '')})
                              for name, value in jp.items()
                              if name.endswith(suffix) and (key := name[:-len(suffix)]).isdecimal())
    save_index(path, result)


def japanese_sources(pack, original):
    saved = japanese_menus(pack)
    snapshot = pack / 'Reference/item-japanese.json'
    if 'descriptions' not in saved and snapshot.exists():
        saved['descriptions'] = {k: v[0] for k, v in read_json(snapshot).items()}
    return {field: trust_japanese(original.setdefault(field, {}), saved.get(field, {})) for field in FIELDS}


def references(pack, manifest, current, japanese, report):
    if japanese:
        original = load(pack, INDEX) or {}
        return original, japanese_sources(pack, original)
    original = table_index(pack, INDEX, manifest, current, archive_index, report, 'missingItemReference')
    if original is None:
        original = index([])
    return original, original


def verify(pack, manifest, menus, japanese, report, targets):
    # Names also feed the character matcher, which has its own rules for them.
    values = {'names': menus.get('names', {}), 'descriptions': menus.get('descriptions', {})}
    if not targets or not any(values.values()):
        return {}
    current = index(identity('LocalizeEtc', row) for row in rows(Path('.import/LocalizeEtc.bin'))
                    if row.count == 11)
    original, anchors = references(pack, manifest, current, japanese, report)
    result = {}
    for field, texts in values.items():
        accepted, moved, excluded = match(texts, original[field], current[field], anchors[field])
        result[field] = {key: text for key, text in accepted.items() if key in targets}
        moves = {src: dest for src, dest in moved.items() if dest in targets}
        if moves:
            report.setdefault('movedItems', {})[field] = moves
        skipped = sorted(targets.intersection(excluded))
        if skipped:
            report.setdefault('excludedItems', {})[field] = skipped
    return result


def reward_targets(scenes):
    """Bind each reward to its own localization ID, even when artwork is shared."""
    meetups = scenes / 'valentines.json'
    catalog = scenes / 'items.json'
    if not meetups.is_file():
        return {}
    records = read_json(meetups)
    items = {}
    if catalog.is_file() and any('localizeId' not in row for row in records.values()):
        items = read_json(catalog)['items']
    return {str(row['item']): row.get('localizeId', items.get(str(row['item']), {}).get('localizeId'))
            for row in records.values() if row.get('item') is not None}


def overlays(pack, manifest, menus, japanese, report, unique=(), scenes=Path('Assets/scenes')):
    """Return the text of rewards by item, and of Unique Items by localization ID."""
    rewards = reward_targets(scenes)
    verified = verify(pack, manifest, menus, japanese, report, ({*rewards.values()} - {None}).union(unique))

    def texts(targets):
        found = {name: {FIELDS[field].lower(): text for field, table in verified.items() if (text := table.get(key))}
                 for name, key in targets}
        return {name: values for name, values in found.items() if values}

    return texts(rewards.items()), texts((key, key) for key in unique)
