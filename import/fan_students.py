"""Select the verified text that the Student Info popup shows. Its catalog comes from students.py."""
from pathlib import Path

from fan_translations.files import read_json
from fan_translations.localized_fields import signed

CATALOG = Path('Assets/scenes/students.json')
LINES = Path('Assets/scenes/student-lines.json')  # From student_lines.py.
RECAP = Path('Assets/scenes/student-voices.json')  # From student_voices.py.
# The catalog has a shorter name for this field of the game.
RENAMED = {'ClubNameForGacha': 'Club'}


def catalog():
    return read_json(CATALOG) if CATALOG.is_file() else dict(students={}, profiles={})


def spoken_lines():
    """What the students of the popup say, by row of the game's table."""
    lines = read_json(LINES) if LINES.is_file() else {}
    return {part['id']: part['text'] for lobbies in lines.values() for group in lobbies.values()
            for line in group for part in line['parts'] if 'id' in part}


def recap_lines():
    """The lines of the Voice Recap by subtitle ID, which has _ where the rows above have -."""
    recap = read_json(RECAP)['students'] if RECAP.is_file() else {}
    return {part['id']: part['text'] for tabs in recap.values() for tab in tabs.values()
            for line in tab for part in line['parts'] if 'id' in part}


def unique_items(data):
    """The items of the catalog by the signed localization ID that the matchers use."""
    return {int(signed(item['id'])): item for student in data['students'].values() if (item := student.get('item'))}


def edits(texts, official, fallback):
    """Leave out what the viewer shows without the pack. Replacement databases repeat all of it."""
    return {name: text for name, text in texts.items()
            if name in official and text.strip() != official[name].get(fallback, '').strip()}


def overlay(data, profiles, items, spoken, lines, fallback):
    """Bind profiles by student ID, including the ones that change after a story, and items by unsigned ID."""
    shown = {}
    for number, texts in profiles.items():
        official = data['profiles'].get(str(number), {})
        texts = {RENAMED.get(field, field): text for field, text in texts.items()}
        if kept := edits(texts, official, fallback):
            shown[str(number)] = kept
    known = unique_items(data)
    found = {str(known[key]['id']): kept for key, texts in items.items()
             if (kept := edits(texts, known[key], fallback))}
    said = {key: text for key, text in lines.items() if text != spoken[key].get(fallback, '').strip()}
    return dict(profiles=shown, items=found, lines=said)
