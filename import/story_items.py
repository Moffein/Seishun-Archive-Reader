from pathlib import Path

from extract import database, load_bundle, out, root
from flatbuffer import FlatRow
from story_labels import localization_tables, write_catalog


def item_icons(names):
    dest = out / 'covers'
    dest.mkdir(parents=True, exist_ok=True)
    found = set()
    # Some item textures (including Himari's) live in shared preload UI bundles.
    patterns = ('*03_nonequipment-*.bundle', '*26_shopcontent-*.bundle',
                '*addressableasset-uis-_mxprolog-*.bundle')
    for pattern in patterns:
        for path in sorted(root.glob('*/Windows/' + pattern)):
            for obj in load_bundle(path).objects:
                if obj.type.name != 'Texture2D':
                    continue
                name = (obj.peek_name() or '').lower()
                base, _, suffix = name.rpartition('_')
                if name not in names and not (base in names and suffix in ('kr', 'en', 'jp', 'th', 'tw')):
                    continue
                if name in found:
                    continue
                obj.read().image.save(dest / (name + '.webp'), lossless=True)
                found.add(name)
    missing = names - found
    print(f'Item icons: {len(names & found)}/{len(names)}, localized variants: {len(found - names)}')
    if missing:
        print('Missing item icons:', sorted(missing))
    return not missing


def valentine_items(all_items=False):
    """Export meetup, scenario reward and item references without changing library.json."""
    db = database()
    try:
        meetups = {}
        for event, group, row in db.execute(
                'SELECT EventContentId, ConditionScenarioGroupId, Bytes FROM EventContentMeetupDBSchema'):
            student = FlatRow(row).int64(3, None)
            if student is not None:
                meetups[group] = (event, student)
        if all_items:
            localization_tables(db)
        items = {}
        for key, row in db.execute('SELECT Id, Bytes FROM ItemDBSchema ORDER BY Id'):
            if not all_items and b'vallentine_chocolate_' not in row.lower():
                continue
            item = FlatRow(row)
            items[key] = dict(icon=item.text(8), localizeId=item.int32(5, None))
        # Several items can share a localization key. Keep one copy per key.
        keys = {item['localizeId'] for item in items.values()}
        descriptions = {}
        for row, in db.execute('SELECT Bytes FROM LocalizeEtcDBSchema'):
            entry = FlatRow(row)
            label = entry.int32(1, None)
            if label in keys and label is not None:
                descriptions[label] = {
                    lang: dict(name=entry.text(slot), description=entry.text(slot + 1))
                    for lang, slot in [('ko', 2), ('ja', 4), ('th', 6), ('zh-TW', 8), ('en', 10)]
                }
        chocolates = {key for key, item in items.items()
                      if 'vallentine_chocolate_' in item['icon'].lower()}
        records = {}
        for event, row in db.execute('SELECT EventContentId, Bytes FROM EventContentScenarioDBSchema'):
            scenario = FlatRow(row)
            for group in scenario.ids(10):
                if group not in meetups or meetups[group][0] != event:
                    continue
                item = next((key for key in scenario.ids(19) if key in chocolates), None)
                records[group] = dict(event=event, character=meetups[group][1],
                                      item=item, icon=items[item]['icon'] if item else None,
                                      localizeId=items[item]['localizeId'] if item else None,
                                      text=descriptions.get(items[item]['localizeId'], {}) if item else {})
    finally:
        db.close()

    if not records or len(records) != len(meetups):
        raise ValueError(f'Incomplete Valentine meetups: {len(records)}/{len(meetups)}')
    names = {Path(item['icon']).name.lower() for item in items.values() if item['icon']}
    complete = item_icons(names)
    if all_items:
        write_catalog(out / 'scenes' / 'items.json', dict(items=items, text=descriptions))
        print(f'Items: {len(items)}, localization keys: {len(descriptions)}')
    write_catalog(out / 'scenes' / 'valentines.json', records)
    print(f'Valentine meetups: {len(records)}/{len(meetups)}')
    return complete
