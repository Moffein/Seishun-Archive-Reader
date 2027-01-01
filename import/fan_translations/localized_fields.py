"""Match signed localization IDs for library labels, UI keys and item fields."""
from collections import defaultdict

from .matching import agrees, fingerprints, moved_destination, uncontested, unique_owners
from .models import LabelMatches


def signed(number):
    return str((int(number) + 2**31) % 2**32 - 2**31)


def build(records, exclude=None):
    result = {}
    for number, texts in records:
        key = signed(number)
        result[key] = {} if key in result else fingerprints(texts, exclude)
    return result


def trust_japanese(original, texts):
    """Correct an index with the Japanese a pack was translated from. Return only those keys."""
    anchors = build((key, {'ja': text}) for key, text in texts.items())
    # Only trust companion English where the archived Japanese agrees.
    for key, languages in anchors.items():
        if not languages or original.get(key, {}).get('ja') != languages.get('ja'):
            original[key] = languages
    # A sparse Japanese reference can verify a key but cannot prove uniqueness.
    return anchors


def unique(index):
    return unique_owners((token, key) for key, texts in index.items() for token in texts.items())


def match(labels, original, current, anchors, *, repeated=()):
    # Count repetitions across the entire table, including untranslated rows.
    before, after = unique(original), unique(current)
    # Compact UI references retain duplicate evidence from outside the subset.
    for token in repeated:
        before[token] = None
    accepted = {}
    proposals = defaultdict(list)
    for number, value in labels.items():
        key = str(number)
        if key not in anchors:
            continue
        texts = original[key]
        if agrees(texts, current.get(key, {})):
            accepted[number] = value
            continue
        candidate = moved_destination(key, texts.items(), before, after)
        if candidate is not None and int(candidate) not in labels:
            proposals[int(candidate)].append(number)
    moved = dict(uncontested(proposals))
    for number, destination in moved.items():
        accepted[destination] = labels[number]
    return LabelMatches(accepted, moved, sorted(labels.keys() - accepted.keys() - moved.keys()))
