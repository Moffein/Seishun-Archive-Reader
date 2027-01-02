"""Export what students say when they are clicked in the Main Lobby, for the Student Info popup of MomoTalk.

Assets/scenes/student-lines.json lists the lines of each student, and voices go to Assets/jp and Assets/kr under
their ID like those of the stories. A line can have several parts, each with its own text and expression.
"""
from collections import Counter, defaultdict
import re
import struct

import sqlcipher3

from extract import catalog, end, out, root, save_table
from fan_translations.tables import SPOKEN, dialog_key, localized
from flatbuffer import FlatRow
from story_labels import write_catalog

RELEASED = 3
THOUGHT = 1  # A speech bubble is 0.
# The table marks birthdays with groups of these numbers, and other days with dates.
BIRTHDAYS = {100: 'player', 200: 'student'}


def read_rows(db, table):
    for data, in db.execute(f'SELECT Bytes FROM {table}DBSchema ORDER BY rowid'):
        yield FlatRow(data)


def lobby_rows(db, students):
    """Yield (lobby, condition, ID, row). UILobby2 is the second way in which the lobby shows a student."""
    orders = Counter()
    rows = [(dialog_key(orders, row.uint32(1), row.int64(3)), row) for row in read_rows(db, SPOKEN)]
    rows = [(key, row) for key, row in rows if row.int32(4) == RELEASED]
    # Categories are numbers that can change. Nearly every row also names its own.
    names = {}
    for _, row in rows:
        if found := re.fullmatch(r'CVGroup_(UILobby2?)_(Enter|Idle)\d+', row.text(29)):
            names[row.int32(5), row.int32(6)] = found.groups()
    for key, row in rows:
        if row.uint32(1) in students and (name := names.get((row.int32(5), row.int32(6)))):
            yield *name, key, row


def read_lines(db, students):
    """List the lines by student and lobby. Returns them with the IDs of their voices."""
    groups = defaultdict(list)
    for lobby, condition, key, row in lobby_rows(db, students):
        groups[row.uint32(1), lobby, condition, row.int64(10)].append((key, row))
    lines, voices = defaultdict(lambda: defaultdict(list)), set()
    for (student, lobby, _, group), rows in sorted(groups.items()):
        rows.sort(key=lambda entry: entry[1].int64(3))
        line = dict(parts=[])
        if group in BIRTHDAYS:
            line['birthday'] = BIRTHDAYS[group]
        elif start := rows[0][1].text(8):
            line['days'] = [start, rows[0][1].text(9) or start]
        for key, row in rows:
            # Fan translations use the ID.
            part = dict(id=key, text=localized(row, 16), face=row.text(15), motion=row.text(12).lower(),
                        thought=row.int32(11) == THOUGHT)
            # In milliseconds, for Japanese and Korean voices. Zero lasts as long as the voice.
            if any(time := (row.int32(13), row.int32(14))):
                part['time'] = time
            if voice := next((number & 0xffffffff for number in row.int32s(21)), None):
                part['voice'] = voice
                voices.add(voice)
            line['parts'].append({key: value for key, value in part.items() if value})
        lines[student][lobby].append(line)
    if not lines:
        raise ValueError('no lobby lines')
    return lines, voices


def share_styles(lines, students):
    """A second style has no lines of its own. The lobby shows it as the second way of the first style."""
    styles = defaultdict(list)
    for number, student in students.items():
        if 'style' in student:
            styles[student['person']].append(number)
    for first, *others in styles.values():
        for other in others:
            if other not in lines and (second := lines[first].pop('UILobby2', None)):
                # Its own sprite has the same expressions without the prefix.
                lines[other]['UILobby'] = [dict(line, parts=[
                    dict(part, face=part.get('face', '').removeprefix('S2_')) for part in line['parts']])
                    for line in second]


def voice_files(db, wanted):
    """Find the recording of each voice by language: {path in the media catalog: [(language, ID)]}."""
    files = defaultdict(list)
    for row in read_rows(db, 'Voice'):
        if (voice := row.uint32(2)) in wanted:
            for path in row.texts(4):
                if found := re.match(r'audio/voc_(jp|kr)/', path.lower()):
                    files[path.lower() + '.ogg'].append((found[1], voice))
    return files


def export_voices(files):
    """Save the recordings. Returns the languages that each voice has."""
    found = defaultdict(set)
    packs = defaultdict(list)
    for path, bucket, kind in catalog():
        if kind == 1:
            packs[bucket, path.parent].append(path)
    for (bucket, folder), paths in packs.items():
        names = [path.as_posix().lower() for path in paths]
        pack = root / ('Preload' if bucket == 2 else 'GameData') / 'MediaResources' / folder.with_suffix('.molru')
        if not any(name in files for name in names) or not pack.is_file():
            continue
        data, position = pack.read_bytes(), 53
        for name in names:
            stop = end(data, position)
            for language, voice in files.get(name, ()):
                target = out / language / f'{voice}.ogg'
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data[position:stop])
                found[voice].add(language)
            position = stop
        if len(data) - position != int.from_bytes(data[-4:], 'little') + 4:
            raise ValueError(f'Catalog mismatch in {pack}')
    return found


def export(db, students):
    save_table(db, SPOKEN)  # For fan translations.
    lines, voices = read_lines(db, students)
    share_styles(lines, students)
    found = export_voices(voice_files(db, voices))
    for lobbies in lines.values():
        for line in (line for group in lobbies.values() for line in group):
            for part in line['parts']:
                if languages := found.get(voice := part.pop('voice', None)):
                    part['voices'] = {language: f'{language}/{voice}.ogg' for language in sorted(languages)}
    write_catalog(out / 'scenes' / 'student-lines.json', lines)
    spoken = [line for lobbies in lines.values() for group in lobbies.values() for line in group]
    thoughts = sum('thought' in part for line in spoken for part in line['parts'])
    print(f"Lobby lines: {len(spoken)} for {len(lines)} students, voices {sum('jp' in x for x in found.values())} JP and "
          f"{sum('kr' in x for x in found.values())} KR, {len(voices - found.keys())} missing, {thoughts} thoughts",
          flush=True)


def lobby_lines(db, students):
    """The popup works without them, so they must not stop the rest."""
    try:
        export(db, students)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping the lobby lines: {error}', flush=True)
        return False
    return True
