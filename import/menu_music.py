"""Find the songs that the game plays on its event screens and in its minigames.

The viewer plays them while an event or a minigame's chapter is open in the library. It reads
Assets/scenes/menu-music.json, and keeps the usual menu song without it.
"""
from collections import Counter, defaultdict
from pathlib import Path
import struct

import sqlcipher3
import xxhash

from extract import database, out
from flatbuffer import FlatRow
from story_labels import write_catalog

# BGMUI identifies a screen by the hash of its name. The second one is used by the Valentine events.
SCREENS = {xxhash.xxh32_intdigest(name) for name in (b'UIEventLobby', b'UISeasonalEvent')}
# Minigames with a song of their own, and the columns of their event and song:
# Like No Tomorrow, the card game of Summer Sky's Promise and World Crab Martial Arts Tournament.
MINIGAMES = {'MiniGameDreamTimeline': (2, 7), 'MinigameCCGLevel': (2, 5), 'MinigameJankenInfo': (1, 13)}


def read_rows(db, table):
    for data, in db.execute(f'SELECT Bytes FROM {table}DBSchema'):
        yield FlatRow(data)


def read_songs(db):
    """Song IDs by event, for the event screens and for the minigames."""
    events = {}
    for row in read_rows(db, 'BGMUI'):
        if row.uint32(1) in SCREENS and (event := row.uint32(5)):
            events[event] = row.uint32(2)
    if not events:
        raise ValueError('no event songs in this game build')
    minigames = defaultdict(Counter)
    for table, (event, song) in MINIGAMES.items():
        try:
            for row in read_rows(db, table):
                minigames[row.uint32(event)][row.uint32(song)] += 1
        except (struct.error, sqlcipher3.Error) as error:
            print(f'Skipping the songs of {table}: {error}', flush=True)
    return events, {event: songs.most_common(1)[0][0] for event, songs in minigames.items()}


def export(db):
    files = {row.uint32(1): Path(row.text(3, vector=True)).name.lower() + '.ogg' for row in read_rows(db, 'BGM')}
    missing = set()

    def available(songs):
        found = {}
        for event, song in sorted(songs.items()):
            name = files.get(song)
            if name and (out / 'music' / name).is_file():
                found[event] = name
            else:
                missing.add(name or song)
        return found

    events, minigames = map(available, read_songs(db))
    if missing:
        print('Menu songs without a file:', sorted(map(str, missing)))
    write_catalog(out / 'scenes' / 'menu-music.json', dict(events=events, minigames=minigames))
    print(f'Menu music: {len(events)} events, {len(minigames)} minigames', flush=True)


def menu_music():
    """The songs are optional, so an unexpected game build must not stop a full import."""
    db = database()
    try:
        export(db)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping the menu music: {error}', flush=True)
        return False
    finally:
        db.close()
    return True
