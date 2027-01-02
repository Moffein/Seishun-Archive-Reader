"""Export the Voice Recap of the game's Student page, for the Student Info popup of MomoTalk.

Assets/scenes/student-voices.json lists the lines of each student under the tabs of the game. Recordings go to
Assets/jp and Assets/kr under their ID like those of the stories. Titles and tabs are stored by their Localize ID,
and texts by the ID of their subtitle, so that fan translations can find them.
"""
from collections import defaultdict
import re
import struct

import sqlcipher3
import xxhash

from extract import out, save_table
from fan_translations.tables import SPOKEN, localized
from story_labels import write_catalog
from student_lines import RELEASED, export_voices, read_rows, voice_files

EVENT = SPOKEN + 'Event'
DIALOG_TEXT, VOICE_TEXT = 'CharacterDialogSubtitle', 'CharacterVoiceSubtitle'
# The names of these labels are not known, only their IDs. They follow each other in the table.
LABELS = {'Voice Recap': 1991687048, 'Normal': 91306560, 'Event': 2157014691, 'Combat': 570659303,
          'Basic Info': 1509881002}
# The numbers of the tabs can change, but this line is always in the first one.
NORMAL_LINE = re.compile(r'CVGroup_(Growup|Relationship_Up)_\d+')


def title_id(group):
    return xxhash.xxh32_intdigest(group.encode())


def read_subtitles(db, table):
    """{(student, line): [(ID, text)]}. The ID is <student>_<order> or <event>_<order>."""
    found = defaultdict(list)
    for row in read_rows(db, table):
        found[row.uint32(2), row.text(1)].append((row.text(3), localized(row, 7)))
    for texts in found.values():
        texts.sort(key=lambda part: part[0])
    return found


def add_dialogs(db, tabs, students):
    """Lines of the title screen, the cafe and events. A line can have several rows, some with a recording of their own."""
    subtitles = read_subtitles(db, DIALOG_TEXT)
    for table, tab, student_slot, released, visible, title in ((SPOKEN, 'Normal', 1, 4, 25, 29),
                                                               (EVENT, 'Event', 2, 5, 22, 27)):
        lines = defaultdict(list)
        for row in read_rows(db, table):
            if row.int32(released) == RELEASED and row.boolean(visible) and row.uint32(student_slot) in students:
                lines[row.uint32(student_slot), row.uint32(4) if tab == 'Event' else 0, row.text(title)].append(row)
        for (student, event, group), rows in lines.items():
            rows.sort(key=lambda row: row.int64(3))
            voices = [number & 0xffffffff for row in rows for number in row.int32s(21)]
            if not group or not voices:
                continue
            parts = [dict(id=key, text=text) for key, text in subtitles.get((student, group), ())
                     if not event or key.startswith(f'{event}_')]
            # Most of these say the same as the subtitles.
            parts = parts or [dict(text=localized(row, 16)) for row in rows]
            line = dict(title=title_id(group), parts=parts, clips=list(dict.fromkeys(voices)))
            if event:
                line['event'] = event
            tabs[student][tab].append(((event, rows[0].int64(3)), line))


def add_voices(db, tabs, students):
    """Lines of combat and growth. Returns {path: ID}, since these are not in the table of the other recordings."""
    subtitles = read_subtitles(db, VOICE_TEXT)
    # Other forms, such as a vehicle, have voices of their own that the game adds to those of the student.
    owners = defaultdict(list)
    for student in students:
        owners[student].append(student)
    for row in read_rows(db, 'VoiceRoomException'):
        # The voices of a costume have its ID without the last two digits.
        student, linked = row.int64(1) // 100, row.int64(3) // 100
        if student in students and linked:
            # A second style is a student too, and shares the list of the first.
            if linked in owners:
                tabs[linked] = tabs[student]
            owners[linked] = [student]
    rows = [row for row in read_rows(db, 'CharacterVoice') if row.boolean(7) and row.uint32(2) in owners]
    normal = {row.int32(8) for row in rows if NORMAL_LINE.fullmatch(row.text(10))}
    paths = {}
    for row in rows:
        group, recordings = row.text(10), row.texts(14)
        if not recordings:
            continue
        # The IDs of other recordings are hashes of their names as well.
        voice = xxhash.xxh32_intdigest(recordings[0].rsplit('/', 1)[-1].encode())
        paths.update(dict.fromkeys(recordings, voice))
        line = dict(title=title_id(group), clips=[voice],
                    parts=[dict(id=key, text=text) for key, text in subtitles.get((row.uint32(2), group), ())])
        for student in owners[row.uint32(2)]:
            tabs[student]['Normal' if row.int32(8) in normal else 'Combat'].append(((0, row.int32(6)), line))
    return paths


def read_recap(db, students):
    """Return the lines by student and tab, and where the recordings are."""
    tabs = {student: defaultdict(list) for student in students}
    add_dialogs(db, tabs, students)
    paths = add_voices(db, tabs, students)
    recap = {student: {tab: [line for _, line in sorted(lines[tab], key=lambda entry: entry[0])]
                       for tab in ('Normal', 'Event', 'Combat') if lines[tab]} for student, lines in tabs.items()}
    recap = {student: lines for student, lines in recap.items() if lines}
    if not recap:
        raise ValueError('no lines')
    wanted = {voice for lines in recap.values() for tab in lines.values() for line in tab for voice in line['clips']}
    files = voice_files(db, wanted)
    for path, voice in paths.items():
        if found := re.match(r'audio/voc_(jp|kr)/', path.lower()):
            files[path.lower() + '.ogg'].append((found[1], voice))
    return recap, files, wanted


def export(db, students):
    recap, files, wanted = read_recap(db, students)
    titles = {line['title'] for lines in recap.values() for tab in lines.values() for line in tab}
    labels = {row.uint32(1): localized(row, 2) for row in read_rows(db, 'Localize')
              if row.uint32(1) in titles | {*LABELS.values()}}
    found = export_voices(files)
    count = 0
    for student, lines in recap.items():
        for tab in lines:
            # Nothing to show without a title, and nothing to play without a recording.
            lines[tab] = [dict(line, clips=clips) for line in lines[tab] if line['title'] in labels and (clips := [
                {language: f'{language}/{voice}.ogg' for language in sorted(found[voice])}
                for voice in line['clips'] if voice in found])]
            count += len(lines[tab])
    write_catalog(out / 'scenes' / 'student-voices.json', dict(
        ui={name: key for name, key in LABELS.items() if key in labels}, labels=labels, students=recap))
    for table in (DIALOG_TEXT, VOICE_TEXT):  # For fan translations.
        save_table(db, table)
    untitled = len(titles - labels.keys())
    print(f"Voice Recap: {count} lines for {len(recap)} students, voices {sum('jp' in x for x in found.values())} JP and "
          f"{sum('kr' in x for x in found.values())} KR, {len(wanted - found.keys())} missing, {untitled} titles missing",
          flush=True)


def voice_recap(db, students):
    """The popup works without it, so it must not stop the rest."""
    try:
        export(db, students)
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping the Voice Recap: {error}', flush=True)
        return False
    return True
