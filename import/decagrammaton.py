"""Discover regional TL-TEXT branches and install editable translation packs."""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import tomllib

from decagrammaton_alignment import reconcile
from decagrammaton_references import FIELDS, attach_references, capture_japanese
from fan_translations.files import read_json, translation_section, write_json, write_table
from fan_translations.models import DECAGRAMMATON as SOURCE
from fan_translations.paths import english_source, japanese_source


def branch_language(name):
    """Use the archive's branch suffix, never infer language from the dialogue."""
    if name.lower() in ('tl-text', 'tl-text-main'):
        return 'en'
    match = re.fullmatch(r'tl-text-([a-z]{2,3})(?:-([a-z]{4}))?(?:-([a-z]{2}|[0-9]{3}))?',
                         name.lower().replace('_', '-'))
    if not match:
        return None
    language, script, region = match.groups()
    return '-'.join(part for part in (language, (script or '').title(), (region or '').upper()) if part)


def valid_number(value):
    return bool(re.fullmatch('[0-9]{1,10}', value)) and int(value) <= 0xffffffff


def validate_entry(rel, key, value):
    if not isinstance(value, str) or len(value) > 65536:
        return 'Expected a string of at most 65536 characters'
    table = rel.parent.name
    number, _, suffix = key.partition('-')
    if table == 'ScenarioScript':
        if number != rel.stem or not re.fullmatch('[1-9][0-9]{0,8}', suffix):
            return 'Scenario key must match the file group and a positive line number'
    elif table == 'AcademyMessangerExcel':
        if not valid_number(number) or not valid_number(suffix) or int(number) != int(rel.stem):
            return 'Expected student-message for the student in the filename'
    elif table == 'LocalizeCharProfileExcel':
        if not valid_number(number) or not suffix or int(number) != int(rel.stem):
            return 'Expected student-field for the student in the filename'
    elif rel.parent == Path('.') and rel.stem.removesuffix('Excel') in FIELDS:
        fields = FIELDS[rel.stem.removesuffix('Excel')]
        if not valid_number(number) or suffix not in fields or key.endswith('-'):
            return 'Invalid localization ID or field'


def copy_table(path, rel, out, warnings):
    def skip(reason, key=None):
        issue = dict(file=rel.as_posix(), reason=reason)
        if key is not None:
            issue['key'] = key
        warnings.append(issue)

    if rel.parent.name == 'ScenarioScript' and not re.fullmatch('[1-9][0-9]{0,17}', rel.stem):
        return skip('Invalid scenario group filename')
    if rel.parent.name in ('AcademyMessangerExcel', 'LocalizeCharProfileExcel') and not valid_number(rel.stem):
        return skip('Invalid student filename')
    try:
        data = translation_section(path)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return skip(str(error))
    if not isinstance(data, dict):
        return skip('Missing [translation] table')
    valid = {}
    for key, value in data.items():
        reason = validate_entry(rel, key, value)
        if reason:
            skip(reason, key)
        else:
            valid[key] = value
    if not valid:
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    if len(valid) == len(data):
        shutil.copyfile(path, out)
    else:
        # Quote keys as data too. Never reinterpret a rejected row or patch the input.
        write_table(out, valid, quote_keys=True)


def install(base, target, source=None, language='en'):
    print(f'Importing Decagrammaton translation {target.name}...', flush=True)
    source = source or base / 'TL-TEXT'
    warnings = []
    raw = japanese_source(base)
    if not (raw / 'ScenarioScript').is_dir():
        raise ValueError(f'Missing Japanese references in {raw}')
    with tempfile.TemporaryDirectory(dir=target.parent.parent) as temp:
        pack = Path(temp) / target.name
        refs = pack / 'Reference'
        refs.mkdir(parents=True)
        # Preserve auxiliary tables for future readers without activating them.
        for path in source.rglob('*.toml'):
            rel = path.relative_to(source)
            out = pack / rel if rel.parent == Path('ScenarioScript') else refs / 'TL-TEXT' / rel
            copy_table(path, rel, out, warnings)
        if warnings:
            write_json(refs / 'import-warnings.json', warnings, indent=2)
            print(f'{target.name}: {len(warnings)} import warnings. See Reference/import-warnings.json',
                  file=sys.stderr)
        if not (pack / 'ScenarioScript').exists():
            raise ValueError('Empty TL-TEXT/ScenarioScript')
        capture_japanese(raw, pack)
        meta = dict(formatVersion=1, id=target.name, name=SOURCE if language == 'en' else f'{SOURCE} ({language})',
                    source=SOURCE, language=language, fallback='en')
        write_json(pack / 'manifest.json', meta)
        pack.rename(target)


def discover(imports, packs, folders=None, updates=None):
    failed = False
    sources = {}
    # Patterns ignore letter case on Windows only.
    for path in sorted(imports.rglob('[Tt][Ll]-[Tt][Ee][Xx][Tt]*')):
        language = branch_language(path.name)
        if not language or not (path / 'ScenarioScript').is_dir():
            continue
        key = '-'.join(path.parent.relative_to(imports).parts).lower()
        slug = re.sub('[^a-z0-9_-]+', '-', key).strip('-_') or 'decagrammaton'
        if language != 'en':
            slug += '-' + language.lower()
        sources.setdefault(slug, []).append((path, language))
    for slug, candidates in sources.items():
        if len(candidates) != 1:
            print(f'Ambiguous Decagrammaton ID {slug}. Separate the input folders.', file=sys.stderr)
            failed = True
            continue
        path, language = candidates[0]
        if folders is not None and path.parent != imports:
            folders[SOURCE, slug] = path.parent.name
        target = packs / slug
        try:
            if len(slug) > 64:
                raise ValueError('Shorten the translation folder name')
            if not target.exists():
                install(path.parent, target, path, language)
            else:
                meta = read_json(target / 'manifest.json')
                if meta.get('source') != SOURCE or meta.get('language') != language:
                    raise ValueError(f'Pack ID {slug} already belongs to a different source or language')
            if updates:
                inputs = [('translation', path, '*.toml'),
                          ('jp', japanese_source(path.parent), '*.toml'),
                          ('en', english_source(path.parent), '*.toml')]

                def rebuild(stage, meta):
                    candidate = stage / 'Packs' / slug
                    install(path.parent, candidate, path, language)
                    attach_references(path, candidate)

                updates.check(slug, SOURCE, inputs, rebuild)
            attach_references(path, target)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f'{path}: {error}', file=sys.stderr)
            failed = True
    return failed
