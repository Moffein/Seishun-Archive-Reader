"""Evidence shared by translation matchers. Callers define scope and reserved IDs."""
from collections import defaultdict

from .files import fingerprint


def fingerprints(texts, exclude=None):
    """Never use blank strings or the replacement column as evidence."""
    return {lang: fingerprint(text) for lang, text in texts.items()
            if lang != exclude and text.strip()}


def agrees(source, target, *, minimum=1):
    """Count exact matches within the same language, regardless of uniqueness."""
    return len(source.items() & target.items()) >= minimum


def unique_owners(pairs):
    """Index (token, owner) pairs over the full scope, keeping duplicates ambiguous."""
    owners = {}
    for token, owner in pairs:
        owners[token] = owner if token not in owners else None
    return owners


def consensus(votes, *, minimum=2):
    """Require unanimity even when a majority favors one destination."""
    if len(votes) >= minimum and len(set(votes)) == 1:
        return votes[0]
    return None


def moved_destination(source, tokens, before, after):
    """Callers supply at most one token per language in the appropriate scope."""
    votes = [after[token] for token in tokens
             if before.get(token) == source and after.get(token) is not None]
    return consensus(votes)


def uncontested(claims):
    """Yield (source, destination) only for destinations with a single claimant."""
    for destination, sources in claims.items():
        if len(sources) == 1:
            yield sources[0], destination


# Identity rows contain the allowed owner fingerprints and localized text hashes.
def compatible(old, new):
    if not old or not new:
        return False
    if old[0] and not set(old[0]).intersection(new[0]):
        return False
    return agrees(old[1], new[1])


def destinations(original, current, keys):
    # ID changes require an independently stable model or character link.
    # Never infer identity from a repeated display name or club.
    matches = {key: key for key in keys if compatible(original.get(key), current.get(key))}
    pending = [k for k in keys if k not in matches and original.get(k) and original[k][0]]
    if not pending:
        return matches
    by_owner = defaultdict(set)
    for key, row in current.items():
        if row:
            for owner in row[0]:
                by_owner[owner].add(key)
    claims = defaultdict(list)
    for key in pending:
        owners, texts = original[key]
        possible = set().union(*(by_owner[o] for o in owners))
        candidates = [dest for dest in possible if compatible(original[key], current[dest])]
        if len(candidates) != 1:
            continue
        dest = candidates[0]
        if dest in keys or not agrees(texts, current[dest][1], minimum=2):
            continue
        claims[dest].append(key)
    matches.update(uncontested(claims))
    return matches
