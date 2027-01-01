"""Export the backgrounds of the event screens. The Replay Menu shows other pictures of the same events.

Assets/scenes/event-lobbies.json names the picture in Assets/covers by event. The viewer shows the
Replay Menu's picture for events that are not listed.
"""
from pathlib import Path
import re
import struct

import sqlcipher3

from extract import database, load_bundle, out, root
from flatbuffer import FlatRow
from story_labels import write_catalog

# The Valentine events have a screen of their own. The table names a picture for them that does not exist.
SEASONAL_BACKGROUND = 'Img_Seasonal_Bg'
SEASONAL_EVENTS = (80000, 80001)


def read_backgrounds(db):
    """The background of each event's main screen. Its shop, missions and minigames have others."""
    choices = {}
    for data, in db.execute('SELECT Bytes FROM EventContentSeasonDBSchema'):
        row = FlatRow(data)
        name = Path(row.text(28)).name
        if re.fullmatch(r'Event_Main_Stage_Bg_\d+', name):
            choices.setdefault(row.uint32(1), []).append(name)
    if not choices:
        raise ValueError('no event backgrounds in this game build')
    # Some minigames use the main screen of another event. Some events have no picture of their own.
    backgrounds = {event: own if (own := f'Event_Main_Stage_Bg_{event}') in names else names[0]
                   for event, names in choices.items()}
    return backgrounds | dict.fromkeys(SEASONAL_EVENTS, SEASONAL_BACKGROUND)


def export_pictures(names):
    """Save the pictures as the other covers are. Returns the names that were found."""
    dest = out / 'covers'
    dest.mkdir(parents=True, exist_ok=True)
    found = set()
    for folder in ('main_bgimage', 'seasonal'):
        for path in sorted(root.glob(f'*/Windows/uis-01_common-27_eventcontent-{folder}-*.bundle')):
            for obj in load_bundle(path).objects:
                if obj.type.name != 'Texture2D' or (name := obj.peek_name()) not in names - found:
                    continue
                image = obj.read().image
                if name != SEASONAL_BACKGROUND:
                    image = image.convert('RGB')  # A few have stray transparency.
                image.thumbnail((1280, 900))
                image.save(dest / (name.lower() + '.webp'), quality=92, method=2)
                found.add(name)
    return found


def export(db):
    backgrounds = read_backgrounds(db)
    found = export_pictures(set(backgrounds.values()))
    if missing := set(backgrounds.values()) - found:
        print('Missing event backgrounds:', sorted(missing))
    lobbies = {event: name.lower() + '.webp' for event, name in sorted(backgrounds.items()) if name in found}
    write_catalog(out / 'scenes' / 'event-lobbies.json', lobbies)
    print(f'Event backgrounds: {len(found)} for {len(lobbies)} events', flush=True)


def event_lobbies():
    """The backgrounds are optional, so an unexpected game build must not stop a full import."""
    db = database()
    try:
        export(db)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping the event backgrounds: {error}', flush=True)
        return False
    finally:
        db.close()
    return True
