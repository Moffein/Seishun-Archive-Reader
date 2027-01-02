"""Slot layouts of the localized game tables, for live rows and archived ones."""
from collections import Counter
import struct

from flatbuffer import FlatRow

from .archives import source_tables
from .models import LANGUAGES

SCENARIO = 'ScenarioScript'
CHAT = 'AcademyMessanger'
PROFILE = 'LocalizeCharProfile'
SPOKEN = 'CharacterDialog'  # What students say outside of stories.
SUBTITLES = ('CharacterDialogSubtitle', 'CharacterVoiceSubtitle')  # What the Voice Recap shows for it.
# Tables that identify speakers and students.
IDENTITY = ('Character', 'ScenarioCharacterName', 'LocalizeEtc')
DIALOG = {
    SPOKEN: (16, {29, 30}),
    'CharacterDialogEvent': (16, {27}),
    'CharacterDialogBattlePass': (15, {24}),
    'CharacterVoiceSubtitle': (7, {11}),
    'CharacterDialogSubtitle': (7, {11}),
}


def localized(row, start, stride=1):
    return {lang: row.text(start + i * stride) for i, lang in enumerate(LANGUAGES)}


def dialog_key(orders, student, order):
    """Name a row of CharacterDialog. Call this for every row of the table, since a few share their order."""
    orders[student, order] += 1
    return f'{student}-{order}-{orders[student, order]}'


def identity(name, row):
    """Read the links and names that tie an ID to a character."""
    if name == 'Character':
        return dict(id=row.int32(11), student=row.int32(1), dev=row.text(2))
    if name == 'ScenarioCharacterName':
        return dict(id=row.int32(1), speakers=localized(row, 3, 2),
                    clubs=localized(row, 4, 2), model=row.text(14) if row.count >= 14 else '')
    return dict(id=row.int32(1), names=localized(row, 2, 2), descriptions=localized(row, 3, 2))


def reference(name, row, positions):
    """Read a row as archived evidence. Return None for an unknown layout."""
    if name == 'Localize' and row.count == 6:
        return dict(id=row.int32(1), text=localized(row, 2))
    if name in IDENTITY:
        return identity(name, row)
    if name == SCENARIO:
        group = row.int64(1)
        positions[group] += 1
        # Count even blank, effects-only and quiz rows. Never use the playback index.
        if row.count not in (13, 14, 15):
            return None
        return dict(group=group, line=positions[group], branch=row.int32(2),
                    text=localized(row, 9))
    if name == CHAT and row.count == 17:
        return dict(group=row.int64(1), message=row.int32(2), student=row.int32(3),
                    type=row.int32(4), text=localized(row, 13))
    if name == PROFILE:
        if values := fields(name, row):
            return dict(student=row.int64(1), **values)
    if name in DIALOG:
        start, widths = DIALOG[name]
        if row.count in widths:
            result = dict(text=localized(row, start))
            if name.endswith('Subtitle'):
                result.update(cvGroup=row.text(1), group=row.int32(2), cue=row.text(3))
            elif name == SPOKEN:
                result.update(student=row.uint32(1), costume=row.int64(2), order=row.int64(3),
                              category=row.int32(5), group=row.int64(10))
            return result
    return None


def fields(name, row):
    """Read every translatable field. Return None for an unknown layout."""
    if name == 'Localize' and row.count == 6:
        return {'Text': localized(row, 2)}
    if name == 'LocalizeEtc' and row.count == 11:
        return {'Name': localized(row, 2, 2), 'Description': localized(row, 3, 2)}
    if name == 'ScenarioCharacterName' and row.count in (12, 13, 14, 15):
        return {'Name': localized(row, 3, 2), 'Club': localized(row, 4, 2)}
    if name == PROFILE and row.count in (96, 102):
        # Newer Global builds have additional name fields before these.
        shift = row.count - 96
        return {
            'StatusMessage': localized(row, 2), 'FullName': localized(row, 7),
            'FamilyName': localized(row, 12, 4), 'PersonalName': localized(row, 14, 4),
            'ClubNameForGacha': localized(row, 27 + shift),
            'SchoolYear': localized(row, 32 + shift), 'CharacterAge': localized(row, 37 + shift),
            'Birthday': localized(row, 43 + shift), 'Height': localized(row, 48 + shift),
            'Hobby': localized(row, 72 + shift), 'WeaponName': localized(row, 77 + shift, 2),
            'WeaponDesc': localized(row, 78 + shift, 2), 'ProfileIntroduction': localized(row, 87 + shift),
        }
    return None


def raw_fields(table, skipped=None):
    """Yield (key, fields) from the raw rows of an ExcelDB archive, counting unreadable rows."""
    name = table.name
    skipped = Counter() if skipped is None else skipped
    for number, (columns, data) in enumerate(table.raw(), 1):
        try:
            row = FlatRow(data)
            if name in DIALOG or name == CHAT:
                result = reference(name, row, None)
                values = {'Text': result['text']} if result else None
            else:
                values = fields(name, row)
        except (struct.error, UnicodeError, IndexError, OverflowError):
            values = None
        if not values:
            skipped[name] += 1
            continue
        if name == CHAT:
            key = (result['student'], result['group'], result['message'])
        elif name in DIALOG:
            # Ordinal is scoped to the preserved table. Keep all SQL keys alongside it.
            key = (number, *columns)
        else:
            key = (row.uint32(1),)
        yield key, values


def archived_identities(archive, wanted):
    """Yield (table, identity) from either kind of archive, in the order requested."""
    tables = {table.name: table for table in source_tables(archive)}
    for name in wanted:
        table = tables.get(name)
        if not table:
            continue
        # Existing ExcelDB archives retain raw tables. Global reference
        # archives carry only the fields needed for identification.
        if table.is_raw:
            for _, data in table.raw():
                yield name, identity(name, FlatRow(data))
        elif table.is_indexed:
            for row in table.indexed():
                yield name, row
