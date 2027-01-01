"""Fingerprint scenario rows, so a pack can be checked against another game build."""
from collections import Counter
import hashlib
import json
import re

from .models import LANGUAGES

# Korean holds the script. The other columns hold display text.
COLUMNS = LANGUAGES[1:]
CAPTION = re.compile(r'^#(st[mr]?);\[-?\d+,-?\d+\];(?:smooth|instant|serial);\d+;', re.I)
CAMERA = re.compile(r'^#zmc;[^;\n]+;-?\d+,-?\d+;\d+$', re.I)


def has_text(texts):
    return any(texts[lang].strip() for lang in COLUMNS)


def add_checksum(hashes, group, line, branch, korean):
    # Retain absolute positions, but ignore commands with no display text.
    if group not in hashes:
        hashes[group] = hashlib.sha256()
    hashes[group].update(json.dumps([line, branch, korean], ensure_ascii=False).encode('utf8'))


def presentation_key(script):
    # Only ignore known presentation fields. Preserve actor, expression, commands
    # affecting flow, choice labels, and all actual dialogue including punctuation.
    lines = []
    for line in script.splitlines():
        if CAMERA.fullmatch(line):
            continue
        if CAPTION.match(line):
            line = CAPTION.sub('#caption;', line)
            line = re.sub(r'\[wa:\d+\]', '', line, flags=re.I).rstrip()
        lines.append(line)
    return '\n'.join(lines)


def row_key(line, branch, script, texts=None):
    def digest(value):
        return hashlib.sha256(f'{branch}\0{value}'.encode()).hexdigest()[:32]
    visual = presentation_key(script)
    exact = digest(script) if visual.strip() and visual != '#caption;' else None
    layout = digest(visual) if exact and visual != script else None
    # Preserve exact whitespace. An ellipsis and an ellipsis with trailing spaces
    # may be distinct rows. Blank fields never vote.
    other = {lang: digest(texts[lang]) for lang in COLUMNS if texts and texts[lang].strip()}
    return [line, exact, layout, other]


def archived_rows(table):
    """Yield (group, line, branch, texts) after checking that no raw position is missing."""
    # Raw scenario positions were indexed before the viewer removed effects.
    if table.info.get('requiresReview') or table.info.get('unparsed'):
        raise ValueError('Unrecognized ScenarioScript layout. Raw data retained for review.')
    positions = Counter()
    count = 0
    for item in table.indexed():
        group, line = item['group'], item['line']
        positions[group] += 1
        count += 1
        if type(group) is not int or not 0 < group < 10**18 or line != positions[group]:
            raise ValueError('Invalid scenario group or line sequence')
        yield group, line, item['branch'], item['text']
    if count != table.info['rows']:
        raise ValueError('Incomplete scenario index')
