"""Export the unlock conditions, headings and stat icons of Like No Tomorrow.

The viewer lists the stories of this event itself (events.js). It reads the details from
Assets/scenes/band.json, and still shows the stories without them.
"""
from pathlib import Path
import struct

import sqlcipher3

from extract import database, out
from fan_translations.tables import localized
from flatbuffer import FlatRow
from story_labels import write_catalog
from ui_assets import atlas_sprites

EVENT = 836


def conditions(row, slot):
    """Pair the stats with the amounts of the next slot, in the order the game shows them."""
    return list(zip(row.int32s(slot), row.ids(slot + 1), strict=True))


def read_tables(db):
    def rows(table):
        for data, in db.execute(
                f'SELECT Bytes FROM MiniGameDream{table}DBSchema WHERE EventContentId=?', (EVENT,)):
            yield FlatRow(data)

    stats = {row.uint32(3): dict(label=row.uint32(4), icon=row.text(5)) for row in rows('Parameter')}
    requirements = {row.uint32(6): conditions(row, 4) for row in rows('CollectionScenario')}
    endings = {row.uint32(5): conditions(row, 6) for row in rows('Ending')}
    replay = {row.uint32(2): row.uint32(4) for row in rows('ReplayScenario')}
    if not stats or not requirements or not endings:
        raise ValueError(f'no records for event {EVENT}')
    unknown = {key for pairs in (*requirements.values(), *endings.values()) for key, _ in pairs} - stats.keys()
    if unknown:
        print('Like No Tomorrow conditions use unknown stats:', sorted(unknown))

    wanted = {stat['label'] for stat in stats.values()} | set(replay.values())
    labels = {}
    for data, in db.execute('SELECT Bytes FROM LocalizeDBSchema'):
        row = FlatRow(data)
        if (key := row.uint32(1)) in wanted:
            labels[key] = localized(row, 2)
    if missing := {stat['label'] for stat in stats.values()} - labels.keys():
        raise ValueError(f'missing stat names {sorted(missing)}')
    return dict(stats=stats, requirements=requirements, endings=endings, replay=replay, labels=labels)


def export(db):
    catalog = read_tables(db)
    stats = catalog['stats'].values()
    names = {stat['icon'] for stat in stats if stat['icon']}
    icons = atlas_sprites('Dreammaker', names)
    dest = out / 'covers'
    dest.mkdir(parents=True, exist_ok=True)
    for name, icon in icons.items():
        icon.save(dest / (Path(name).name.lower() + '.webp'), lossless=True)
    for stat in stats:
        # The viewer leaves out an icon without a name.
        stat['icon'] = Path(stat['icon']).name if stat['icon'] in icons else ''
    if missing := names - icons.keys():
        print('Missing Like No Tomorrow icons:', sorted(missing))
    write_catalog(out / 'scenes' / 'band.json', catalog)
    print(f"Like No Tomorrow: {len(icons)} of {len(names)} icons, {len(catalog['requirements'])} training "
          f"and character events, {len(catalog['endings'])} endings", flush=True)


def band_stories():
    """The details are optional, so an unexpected game build must not stop a full import."""
    db = database()
    try:
        export(db)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping the details of Like No Tomorrow: {error}', flush=True)
        return False
    finally:
        db.close()
    return True
