"""Resolve the same official UI keys for game extraction and fan compilation."""
import json
from pathlib import Path

import xxhash

from fan_translations.localized_fields import match, signed
from fan_translations.matching import agrees, fingerprints

CONFIG = Path(__file__).with_name('ui-labels.json')
REFERENCES = CONFIG.with_name('ui-references.json')


def resolve(game, current, references=None):
    # Named game keys have a deterministic ID. For anonymous keys retain
    # fingerprints from the known extract, never the translator's wording.
    if references is None:
        references = json.loads(REFERENCES.read_text('utf8'))
    resolved = {}
    pending = {}
    original = {}
    repeated = set()
    for name, key in game.items():
        if isinstance(key, str):
            resolved[name] = int.from_bytes(xxhash.xxh32(key.encode()).digest(), 'big', signed=True)
            continue
        ref = references.get(name)
        if not ref or ref['id'] != key:
            print(f'Warning: missing UI reference for {name} ({key})')
            continue
        pending[key] = name
        original[str(key)] = ref['texts']
        repeated.update((lang, ref['texts'][lang]) for lang in ref['repeated'])

    accepted, _, missing = match(pending, original, current, original, repeated=repeated)
    reserved = set(resolved.values())
    for number, name in accepted.items():
        if number in reserved:
            print(f'Warning: conflicting UI key for {name} ({number})')
        else:
            resolved[name] = number
    for key in missing:
        print(f'Warning: could not verify UI key for {pending[key]} ({key})')
    return resolved


def catalog_keys(path, prefix, current):
    """Expose only catalog labels that still correspond to the installed Localize table."""
    try:
        catalog = json.loads(path.read_text('utf8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f'Cannot read optional catalog {path}: {error}')
        return {}
    labels = catalog.get('labels') if isinstance(catalog, dict) else None
    if not isinstance(labels, dict):
        return {}

    result = {}
    for key, texts in labels.items():
        if not key.isascii() or not key.isdecimal() or len(key) > 10 or int(key) > 0xffffffff:
            continue
        if not isinstance(texts, dict) or not all(isinstance(text, str) for text in texts.values()):
            continue
        # Catalog keys are unsigned. The shared pack matcher already resolved
        # moves and collisions against the current signed IDs.
        number = signed(key)
        if agrees(fingerprints(texts), current.get(number, {})):
            result[f'{prefix}.{key}'] = int(number)
    return result


def resolve_installed(current):
    keys = resolve(json.loads(CONFIG.read_text('utf8'))['game'], current)
    for name in ('band', 'frulink', 'students', 'student-voices'):
        keys.update(catalog_keys(Path(f'Assets/scenes/{name}.json'), name, current))
    return keys
