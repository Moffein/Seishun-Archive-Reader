"""Turn one installed pack into a verified cache. Discovery and scheduling happen elsewhere.

read_pack -> match_pack -> compile_overlay -> publish. Nothing is written to the pack or
the cache before publish, except references that a matcher records on first use.
"""
from collections import Counter
import json
from pathlib import Path
import tempfile
from typing import NamedTuple
import zipfile
import zlib

import decagrammaton
from fan_cache import dependencies, library_signature
import fan_diagnostics
import fan_dialogs
import fan_items
import fan_labels
import fan_momotalk
import fan_names
import fan_students
import fan_subtitles
from fan_translations.files import read_json, replace_json, replacing, write_json
from fan_translations.models import DECAGRAMMATON, EXCELDB, MSBA, ScenarioReferences
from fan_translations.pack_files import read_pack
from fan_translations.paths import CACHE
from fan_translations.viewer import compile_overlay
import scenario_matching
import ui_keys


class MatchedPack(NamedTuple):
    """Text with a verified place in the installed game, under its current IDs."""
    groups: dict
    menus: dict
    items: dict
    students: dict
    references: ScenarioReferences | None  # Saved only after the pack has compiled.


def conversion_notes(pack, groups, report):
    """Carry findings of the original conversion into the report."""
    path = pack.folder / 'Reference/conversion.json'
    if pack.source == MSBA:
        # Never apply IDs that had no matching reference at first conversion.
        info = read_json(path)
        report['unmappedMessages'] = info.get('unmappedMessages', 0)
        for group, missing in info.get('unresolved', {}).items():
            lines = groups.get(int(group), {})
            for line in missing:
                lines.pop(line, None)
            if missing:
                report['unreferenced'] = info['unresolved']
    elif pack.source == EXCELDB and path.is_file():
        info = read_json(path)
        report['rawOnly'] = sum(info.get('rawOnly', {}).values())
        report['conflicts'] = len(info.get('conflicts', []))
    elif pack.source == DECAGRAMMATON:
        warnings = pack.folder / 'Reference/import-warnings.json'
        if warnings.is_file():
            report['importWarnings'] = read_json(warnings)


def match_pack(pack, report):
    """Find where each text belongs now. Add everything left out to the report.

    Scenario matchers edit the groups they are given, so they get a copy. Menu matchers
    only read, and return the fields they replace.
    """
    groups = {group: dict(lines) for group, lines in pack.groups.items()}
    menus = {field: dict(values) for field, values in pack.menus.items()}
    japanese = pack.source == DECAGRAMMATON
    references = None
    conversion_notes(pack, groups, report)
    try:
        if japanese:
            # Also restores descriptions that older packs kept only in TL-TEXT.
            decagrammaton.reconcile(pack.folder, groups, menus, report)
        else:
            references = scenario_matching.anchor(
                pack.folder, groups, replacement=pack.source in (EXCELDB, MSBA),
                report=report, column=pack.manifest.get('column'))
        context = (pack.folder, pack.manifest, menus, japanese, report)
        # Names feed two matchers with different rules. Both need the original IDs,
        # so apply no replacement before every matcher has run.
        catalog = fan_students.catalog()
        items, unique = fan_items.overlays(*context, fan_students.unique_items(catalog))
        spoken, recap = fan_students.spoken_lines(), fan_students.recap_lines()
        lines = fan_dialogs.overlays(pack.folder, pack.manifest, japanese, report, spoken)
        lines |= fan_subtitles.overlays(pack.folder, pack.manifest, japanese, report, recap)
        replaced = fan_labels.verify(*context, ui_keys.resolve_installed)
        replaced |= fan_names.verify(*context)
        replaced |= fan_momotalk.overlays(pack.folder, japanese, report, pack.manifest, pack.groups)
    except (EOFError, KeyError, zlib.error, zipfile.BadZipFile) as error:
        raise ValueError(f'Invalid translation reference: {error}') from error
    menus.pop('descriptions', None)  # Used by the items only.
    students = fan_students.overlay(catalog, replaced.pop('profiles'), unique, spoken | recap, lines,
                                    pack.settings['fallback'])
    return MatchedPack(groups, menus | replaced, items, students, references)


def add_results(report, compiled, items, students):
    overlay = compiled.overlay
    report['rejectedMessages'] = compiled.rejected_messages
    report['compiledMessages'] = sum(len(chat['lines']) for chat in overlay.get('chats', {}).values())
    report['rejected'] = compiled.rejected
    if compiled.adapted_choices:
        report['adaptedChoices'] = compiled.adapted_choices
    report['compiledText'] = sum(bool(line.get('text')) for scene in overlay['scenes'].values()
                                 for line in scene['lines'].values())
    report['valentineItems'] = len(items)
    report['studentTexts'] = sum(len(texts) for name in ('profiles', 'items') for texts in students[name].values())
    report['recapLines'] = sum('_' in key for key in students['lines'])  # Only IDs of subtitles have one.
    report['lobbyLines'] = len(students['lines']) - report['recapLines']
    report['compiledEntries'] = len(overlay.get('entries', {}))
    report['compiledLabels'] = len(overlay.get('labels', {}))
    report['rejectedLabels'] = compiled.rejected_labels


def publish(name, data, report, references, cache, pending):
    """Replace the live files. Everything that can fail on bad input is done by now."""
    write_json(pending, data)
    if references:
        references.path.parent.mkdir(exist_ok=True)
        if references.new_rows is not None:
            scenario_matching.save_index(references.path.parent, references.new_rows)
        replace_json(references.path, references.checksums)
    pending.replace(cache / (name + '.json'))
    path = cache / 'Reports' / (name + '.json')
    path.parent.mkdir(exist_ok=True)
    with replacing(path) as file:
        file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf8')


def compile_pack(folder, folders=None, signature=None, cache=CACHE):
    """Compile a pack into the given cache folder and return its summary and scene dependencies."""
    print(f'Compiling fan translation {folder.name}...', flush=True)
    if signature is None:
        signature = library_signature()
    pack = read_pack(folder)
    report = dict(matched=Counter(), unresolved={})
    matched = match_pack(pack, report)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        compiled = compile_overlay(dict(groups=matched.groups, fallback=pack.settings['fallback'],
                                        **matched.menus), Path(temp))
        if pack.headings:
            compiled.overlay.setdefault('labels', {}).update(pack.headings)
        add_results(report, compiled, matched.items, matched.students)
        summary = fan_diagnostics.summarize(report)
        label = (folders or {}).get((pack.source, folder.name), folder.name)
        publish(folder.name, dict(pack.settings, importFolder=label, items=matched.items,
                                  students=matched.students, librarySignature=signature, **compiled.overlay),
                dict(summary=summary, **report), matched.references, cache, Path(temp) / 'cache.json')
    return summary, dependencies(matched.groups, matched.menus, compiled.overlay)
