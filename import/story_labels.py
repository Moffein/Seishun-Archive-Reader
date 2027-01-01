import json
from pathlib import Path
import struct

import ui_keys
from fan_translations.localized_fields import build
from fan_translations.models import LANGUAGES
from fan_translations.tables import localized

from extract import out
from flatbuffer import rows


def write_catalog(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    temp.replace(path)


def ui_labels(source=None):
    config = json.loads(ui_keys.CONFIG.read_text(encoding='utf-8'))
    table = {row.int32(1): localized(row, 2)
             for row in rows(source or out / 'localization' / 'Localize.bin') if row.count == 6}
    resolved = ui_keys.resolve(config['game'], build(table.items()))
    labels = {lang: {name: values.get(lang) or values['en']
                     for name, values in config['viewer'].items()} for lang in LANGUAGES}
    for name, key in resolved.items():
        values = table.get(key, {})
        for lang in LANGUAGES:
            if value := values.get(lang):
                labels[lang][name] = value
        missing = [lang for lang in LANGUAGES if not labels[lang].get(name, '').strip()]
        if missing:
            print(f'Warning: missing localization for {name} (ID {key}) in {", ".join(missing)}')
    write_catalog(out / 'scenes' / 'ui-labels.json', labels)


def localization_tables(db):
    # Preserve the original rows using the same length prefixes as extract.tables.
    import re
    folder = out / 'localization'
    folder.mkdir(parents=True, exist_ok=True)
    tables = [name for name, in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        if re.fullmatch(r'Localize[A-Za-z0-9_]*DBSchema', name)]
    if not tables:
        raise ValueError('No localization tables found')
    for table in tables:
        target = folder / (table.removesuffix('DBSchema') + '.bin')
        temp = target.with_suffix('.bin.tmp')
        with temp.open('wb') as stream:
            for row, in db.execute(f'SELECT Bytes FROM "{table}" ORDER BY rowid'):
                stream.write(struct.pack('<I', len(row)))
                stream.write(row)
        temp.replace(target)
    ui_labels()
    print(f'Localization tables: {len(tables)}', flush=True)
