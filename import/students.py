"""Export what the game's Student page says about each student, for the Student Info popup of MomoTalk.

The viewer reads Assets/scenes/students.json, and leaves the popup out without it. Profiles have the
fields that fan translations know (fan_translations/tables.py). Labels are stored by their Localize ID,
so that fan translations of the Localize table apply to them like to any other label (ui_keys.py).
"""
from pathlib import Path
import struct

import sqlcipher3
import xxhash

from extract import database, load_bundle, out, root
from fan_translations.tables import PROFILE, fields, localized
from flatbuffer import FlatRow
from story_labels import write_catalog
import student_lines
import student_voices

RELEASED = 3
PROFILE_FIELDS = ('FullName', 'SchoolYear', 'CharacterAge', 'Birthday', 'Height', 'Hobby', 'WeaponName',
                  'WeaponDesc', 'ProfileIntroduction')
SCHOOLS = {number: xxhash.xxh32_intdigest(f'SchoolName_{name}'.encode()) for number, name in {
    1: 'Hyakkiyako', 2: 'RedWinter', 3: 'Trinity', 4: 'Gehenna', 5: 'Abydos', 6: 'Millennium', 7: 'Arius',
    8: 'Shanhaijing', 9: 'Valkyrie', 10: 'WildHunt', 11: 'SRT', 13: 'ETC', 14: 'Tokiwadai', 15: 'Sakugawa',
    16: 'Highlander', 17: 'Odyssey'}.items()}
# Labels of the Student page. Their names are not known, only their IDs.
LABELS = {'Student Intro': 311209427, 'Age': 576701029, 'Birthday': 655194894, 'Height': 2994768138,
          'Hobbies': 615119920, 'Design': 383873776, 'Artist': 2786334771, 'Club': 377318994, 'Style': 4034763333,
          'Exclusive Weapon': 3378802182, 'Unique Item': 1222173220}
# The Main Lobby shows some students in two ways, such as with and without a mask. The expressions of the second
# way have names of their own, in the same skeleton. This is the neutral one.
SECOND_LOOK = 'S2_01'
PICTURES = ('04_weapon', '40_gear', '14_charactercollect', '47_combatstyle')


def read_rows(db, table):
    for data, in db.execute(f'SELECT Bytes FROM {table}DBSchema'):
        yield FlatRow(data)


def leaf(path):
    return Path(path).name.lower()


def first_rows(db, table, slot, wanted):
    """The first row of each wanted student."""
    found = {}
    for row in read_rows(db, table):
        if (key := row.uint32(slot)) in wanted:
            found.setdefault(key, row)
    return found


def read_profile(row):
    texts = fields(PROFILE, row)
    if not texts or row.count != 102:
        raise ValueError('unknown layout of the student profiles')
    profile = {name: texts[name] for name in PROFILE_FIELDS}
    profile.update(Club=localized(row, 33), Designer=localized(row, 59), Illustrator=localized(row, 64),
                   CharacterVoice=localized(row, 69),
                   # The game does not translate the names of the Korean cast to Japanese.
                   KoreanVoice=dict(zip(('ko', 'th', 'zh-TW', 'en'), map(row.text, range(74, 78)))))
    return {name: used for name, values in profile.items()
            if (used := {language: text for language, text in values.items() if text.strip()})}


def read_students(db):
    rows = {row.uint32(1): row for row in read_rows(db, 'Character')
            if row.boolean(10) and not row.boolean(13) and row.int32(5) == RELEASED}
    stored = {row.uint32(1): row for row in read_rows(db, PROFILE)}
    rows = {number: row for number, row in sorted(rows.items()) if number in stored}
    if not rows:
        raise ValueError('no students')
    weapons = first_rows(db, 'CharacterWeapon', 1, rows)
    items = first_rows(db, 'CharacterGear', 2, rows)
    costumes = first_rows(db, 'Costume', 1, {row.uint32(3) for row in rows.values()})
    looks = {row.uint32(1) for row in read_rows(db, 'CharacterDialog') if row.text(15).startswith('S2_')}

    wanted = {row.uint32(11) for row in rows.values()} | {row.uint32(14) for row in items.values()}
    names = {row.uint32(1): row for row in read_rows(db, 'LocalizeEtc') if row.uint32(1) in wanted}
    students, profiles = {}, {}
    for number, row in rows.items():
        profiles[number] = read_profile(stored[number])
        student = dict(person=row.uint32(31), school=SCHOOLS.get(row.int32(24)))
        if name := names.get(row.uint32(11)):
            student['name'] = localized(name, 2, 2)
        if costume := costumes.get(row.uint32(3)):
            # Some outfits, such as swimsuits, use a second prefab of the same skeleton.
            student['rig'] = leaf(costume.text(12)).removeprefix('characterspine_').removesuffix('nd') + '_spr'
            student.update(background=leaf(costume.text(25)), style=leaf(costume.text(26)))
        if weapon := weapons.get(number):
            student['weapon'] = leaf(weapon.text(2))
        if (item := items.get(number)) and (text := names.get(item.uint32(14))):
            student['item'] = dict(id=item.uint32(14), picture=leaf(item.text(13)), name=localized(text, 2, 2),
                                   description=localized(text, 3, 2))
        # The second look of these students is their second style.
        if number in looks and not student.get('style'):
            student['look'] = SECOND_LOOK
        students[number] = {key: value for key, value in student.items() if value}

    # Some students introduce themselves differently after a story.
    for row in read_rows(db, 'LocalizeCharProfileChange'):
        number, story, changed = row.uint32(1), row.int64(2), row.uint32(3)
        if number in students and changed in stored:
            profiles[changed] = read_profile(stored[changed])
            students[number]['change'] = dict(story=story, profile=changed)
    return students, profiles


def read_tables(db):
    students, profiles = read_students(db)
    wanted = {*LABELS.values(), *(student['school'] for student in students.values() if 'school' in student)}
    labels = {row.uint32(1): localized(row, 2) for row in read_rows(db, 'Localize') if row.uint32(1) in wanted}
    if missing := sorted(name for name, key in LABELS.items() if key not in labels):
        print('Missing Student Info labels:', missing)
    return dict(ui={name: key for name, key in LABELS.items() if key in labels}, labels=labels,
                students=students, profiles=profiles)


def export_pictures(names):
    """Save the pictures as the other covers are. Returns the names that were found."""
    dest = out / 'covers'
    dest.mkdir(parents=True, exist_ok=True)
    found = set()
    for folder in PICTURES:
        for path in sorted(root.glob(f'*/Windows/uis-01_common-{folder}-*.bundle')):
            for obj in load_bundle(path).objects:
                if obj.type.name != 'Texture2D' or (name := obj.peek_name().lower()) not in names - found:
                    continue
                obj.read().image.save(dest / (name + '.webp'), quality=92, method=2)
                found.add(name)
    return found


def export(db):
    catalog = read_tables(db)
    students = catalog['students'].values()
    pictures = [(student, key) for student in students for key in ('background', 'weapon', 'style') if key in student]
    pictures += [(student['item'], 'picture') for student in students if 'item' in student]
    wanted = {owner[key] for owner, key in pictures}
    found = export_pictures(wanted)
    if missing := wanted - found:
        print('Missing Student Info pictures:', sorted(missing))
    for owner, key in pictures:
        if owner[key] in found:
            owner[key] += '.webp'
        else:
            del owner[key]
    write_catalog(out / 'scenes' / 'students.json', catalog)
    count = lambda key: sum(key in student for student in students)
    print(f"Student Info: {len(students)} versions of {len({student['person'] for student in students})} students, "
          f"{count('weapon')} weapons, {count('item')} unique items, {count('background')} backgrounds, "
          f"{count('style')} styles, {count('look')} second looks, {count('change')} changed profiles", flush=True)
    return catalog['students']


def student_info():
    """The popup is optional, so an unexpected game build must not stop a full import."""
    db = database()
    try:
        students = export(db)
        return all([student_lines.lobby_lines(db, students), student_voices.voice_recap(db, students)])
    except (ValueError, struct.error, sqlcipher3.Error) as error:
        print(f'Skipping Student Info: {error}', flush=True)
        return False
    finally:
        db.close()
