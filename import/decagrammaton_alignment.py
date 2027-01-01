"""Align translated lines with the installed Global scenario scripts."""
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
import re

from decagrammaton_normalization import comparable, normalize, same_japanese
from decagrammaton_references import load_references, restore_descriptions
from flatbuffer import rows


def duplicate_rows(group, lines, script, refs, pairs, branches, joins, moves):
    """Use the sole playable copy. Never overwrite another translation."""
    playable = {}
    for index, (jp, en) in enumerate(script, 1):
        if jp and en.strip():
            playable[jp] = index if jp not in playable else None

    candidates = {}
    reserved = set(moves.values())
    for line, text in lines.items():
        key = f'{group}-{line}'
        if key not in pairs or line > len(script) or line in moves or text.lstrip().startswith('#'):
            continue
        jp, en = script[line - 1]
        dest = playable.get(jp)
        if (en.strip() or refs.get(key) != jp or dest not in pairs[key]
                or dest in reserved or dest in moves or not comparable(text)):
            continue
        # A final wait-only branch may immediately rejoin shared dialogue.
        if any(branches[line:dest]) or (branches[line - 1] and not (
                dest == line + 1 and line in joins)):
            continue
        if dest in lines and lines[dest] != text:
            continue
        candidates[line] = dest
    counts = Counter(candidates.values())
    return {line: dest for line, dest in candidates.items() if counts[dest] == 1}


def shifted_rows(group, lines, script, refs, branches, nearby):
    """Match exact Japanese swaps and one-row shifts within a branch-free run."""
    candidates = {}
    for line, text in lines.items():
        original = refs.get(f'{group}-{line}', '')
        if (not original.strip() or line > len(script) or branches[line - 1]
                or text.lstrip().startswith('#') or same_japanese(original, script[line - 1][0])):
            continue
        options = []
        for dest in (line - 1, line + 1):
            if not 1 <= dest <= len(script) or branches[dest - 1]:
                continue
            jp, en = script[dest - 1]
            if jp == original and en.strip():
                options.append(dest)
        if len(options) == 1:
            candidates[line] = options[0]

    # A reciprocal pair proves a swap. Otherwise require three consecutive
    # references moving together, allowing short gaps for script commands.
    moves = {n: dest for n, dest in candidates.items() if candidates.get(dest) == n}
    run = []
    for n in sorted(lines):
        if n not in candidates or n in moves:
            run = []
            continue
        if run:
            prev = run[-1]
            if (n - prev > 3 or any(branches[prev:n])
                    or candidates[n] - n != candidates[prev] - prev):
                run = []
        run.append(n)
        if len(run) >= 3:
            for source in run[-3:]:
                moves[source] = candidates[source]

    # Reserve existing matches. If a move is blocked, its source stays
    # occupied too, so reject any earlier moves that depend on it.
    used = Counter(moves.values())
    used.update(nearby.values())
    blocked = [n for n, dest in moves.items()
               if used[dest] > 1 or (dest in lines and dest not in moves)]
    incoming = {dest: n for n, dest in moves.items() if used[dest] == 1}
    while blocked:
        n = blocked.pop()
        if moves.pop(n, None) is not None and n in incoming:
            blocked.append(incoming[n])
    return moves


def neighbors(group, lines, script, refs, anchors, branches):
    """Prefer duplicate JP text, then English similarity within two rows."""
    if not anchors:
        return {}
    matches = {}
    candidates = {}
    for line, text in lines.items():
        if (f'{group}-{line}' in refs or text.lstrip().startswith('#')
                or line > len(script) + 1):
            continue
        jp, en = script[line - 1] if line <= len(script) else ('', '')
        words = comparable(text)
        if en.strip() or not words or len(words) > 1024:
            continue
        scores = {}
        for dest in range(max(1, line - 5), min(len(script), line + 5) + 1):
            original, current = script[dest - 1]
            if (dest in lines or not current.strip() or not original.strip()
                    or original != anchors.get(f'{group}-{dest}') or branches[dest - 1]):
                continue
            if jp:
                if jp == original:
                    scores[dest] = 1
            elif abs(line - dest) <= 2 and len(words) >= 5:
                other = comparable(current)
                if other and len(other) <= 1024:
                    scores[dest] = SequenceMatcher(None, words, other).ratio()
        if not scores:
            continue
        ranked = sorted(scores, key=scores.get, reverse=True)
        best = ranked[0]
        if scores[best] >= .75 and (len(ranked) == 1 or scores[best] - scores[ranked[1]] >= .1):
            matches[line] = best
        elif not jp:
            candidates[line] = scores

    # Repeated chants and short reactions can lack a unique English match.
    # Require independent anchors on both sides with a consistent local shift.
    fixed = sorted(matches)
    for line, scores in candidates.items():
        left = max((n for n in fixed if n < line), default=None)
        right = min((n for n in fixed if n > line), default=None)
        if not left or not right or max(line - left, right - line) > 24:
            continue
        shift = matches[left] - left
        dest = line + shift
        if abs(shift) != 1 or shift != matches[right] - right or dest not in scores:
            continue
        if sum(matches[n] - n == shift for n in fixed) < 4:
            continue
        original, current = script[dest - 1]
        short = (len(comparable(lines[line])) <= 32 and len(comparable(current)) <= 10
                 and '…' in original and '...' in lines[line] and '...' in current)
        if scores[dest] >= .75 or short:
            matches[line] = dest
    used = Counter(matches.values())
    return {line: dest for line, dest in matches.items() if used[dest] == 1}


def reconcile(folder, groups, menus, report):
    """Replace groups with their verified lines. Add descriptions of older packs to menus."""
    # Always compare against the original JP release. New Global content can
    # become eligible on any rebuild without changing the editable pack.
    refs, english, anchors, pairs = load_references(folder)
    joins = {}
    moved = report['neighborRows'] = {}
    branches = {}
    installed = {}
    for row in rows(Path('.import/ScenarioScript.bin')):
        group = row.int64(1)
        if group in groups:
            branches.setdefault(group, []).append(row.int32(2))
            installed.setdefault(group, []).append((row.text(10), row.text(13)))
            line = len(installed[group])
            if (line > 1 and all(branches[group][-2:]) and branches[group][-1] != branches[group][-2]
                    and re.fullmatch(r'#wait;\d+', row.text(9).strip())):
                joins.setdefault(group, set()).add(line)

    accepted = {}
    pending = report['absentGroups'] = {}
    commands = report['commands'] = {}
    redundant = report['redundant'] = {}
    normalized = report['normalized'] = {}
    counts = Counter()
    for group, lines in groups.items():
        if group not in installed:
            pending[group] = len(lines)
            continue
        script = installed[group]
        japanese = {jp for jp, _ in script}
        nearby_rows = neighbors(group, lines, script, refs['script'], anchors, branches[group])
        shifts = shifted_rows(group, lines, script, refs['script'], branches[group], nearby_rows)
        nearby_rows.update(shifts)
        duplicates = duplicate_rows(group, lines, script, refs['script'], pairs,
                                    branches[group], joins.get(group, ()), nearby_rows)
        nearby_rows.update(duplicates)
        for line, text in lines.items():
            if text.lstrip().startswith('#'):
                commands.setdefault(group, []).append(line)
                continue
            key = f'{group}-{line}'
            original = refs['script'].get(key, '')
            jp, en = script[line - 1] if line <= len(script) else ('', '')
            dest = nearby_rows.get(line, line)
            if dest != line:
                moved.setdefault(group, {})[line] = dest
                jp, en = script[dest - 1]
                if en.strip() == text.strip() or (line in duplicates and dest in lines):
                    redundant.setdefault(group, []).append(line)
                    continue
                counts['neighbor'] += 1
            elif original.strip() and same_japanese(original, jp):
                counts['japanese'] += 1
            elif original.strip() and original in japanese:
                # JP and English can shift independently. Without a confirmed move, keep it
                # off other rows and suppress only nearby duplicates.
                nearby = script[max(0, line - 2):line + 1]
                if (any(value == original for value, _ in nearby)
                        and any(value.strip() == text.strip() for _, value in nearby)):
                    redundant.setdefault(group, []).append(line)
                else:
                    report['unresolved'].setdefault(group, []).append(line)
                continue
            elif original.strip() and en.strip() and english.get(key) == en:
                counts['english'] += 1
            else:
                report['unresolved'].setdefault(group, []).append(line)
                continue
            value = normalize(text, en, jp)
            if value != text:
                normalized.setdefault(group, []).append(line)
            accepted.setdefault(group, {})[dest] = value
    groups.clear()
    groups.update(accepted)
    report['matched'].update(counts)
    restore_descriptions(folder, refs, menus)
