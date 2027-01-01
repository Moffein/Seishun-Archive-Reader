"""Check startup conversion, deferred activation, and source changes."""
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import decagrammaton as sod
import decagrammaton_alignment as alignment
from decagrammaton_normalization import normalize, same_japanese
from fan_translations.files import read_table
from fan_translations.pack_files import read_pack


def check_alignment():
    script = [('A', 'First'), ('B', 'Second')]
    refs = {'42-1': 'B', '42-2': 'A'}
    lines = {1: 'Two', 2: 'One'}
    assert alignment.shifted_rows(42, lines, script, refs, [0, 0], {}) == {1: 2, 2: 1}
    assert not alignment.shifted_rows(42, lines, script, refs, [0, 1], {})
    assert same_japanese('A B', 'A\nB')

    def duplicate(lines, branches=(0, 0), joins=(), moves=None):
        return alignment.duplicate_rows(42, lines, [('A', ''), ('A', 'First')], {'42-1': 'A'},
                                  {'42-1': [2]}, branches, joins, moves or {})

    assert duplicate({1: 'New'}) == {1: 2}
    assert duplicate({1: 'New'}, (1, 0), {1}) == {1: 2}
    assert not duplicate({1: 'New'}, (1, 0))
    assert not duplicate({1: 'New', 2: 'Other'})
    assert not duplicate({1: 'New'}, moves={3: 2})
    assert not duplicate({1: ' #wait;100'})

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / 'Reference').mkdir()
        (folder / 'Reference/japanese.json').write_text(json.dumps({'script': refs, 'menus': {}}))
        row = Mock()
        row.int64.return_value = 42
        row.int32.return_value = 0
        row.text.side_effect = {10: 'B', 13: 'Second'}.__getitem__
        report = dict(matched={}, unresolved={})
        groups = {42: {1: ' #wait;100'}}
        with patch.object(alignment, 'rows', return_value=[row]):
            sod.reconcile(folder, groups, {}, report)
        assert not groups and report['commands'] == {42: [1]}


def check():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        packs = root / 'Packs'
        packs.mkdir()
        for name, text in [('TL-TEXT', 'Hello'), ('RAW-TEXT-JP-Jp', 'Original')]:
            folder = root / 'Imports' / 'sod' / name / 'ScenarioScript'
            folder.mkdir(parents=True)
            (folder / '42.toml').write_text(f'[translation]\n42-2 = "{text}"\n', encoding='utf8')
        assert not sod.discover(root / 'Imports', packs)
        target = packs / 'sod'
        (target / 'ScenarioScript/42.toml').write_text('[translation]\n42-2 = "Edited"\n', encoding='utf8')
        assert not sod.discover(root / 'Imports', packs)
        row = Mock()
        row.int64.return_value = 42
        row.int32.return_value = 0
        for source in (None, 'Original', 'Changed'):
            row.text.return_value = source
            report = dict(matched={}, unresolved={})
            groups = read_pack(target).groups
            with patch.object(alignment, 'rows', return_value=[] if source is None else [row, row]):
                sod.reconcile(target, groups, {}, report)
            if source is None:
                assert report['absentGroups'] == {42: 1} and not groups
            elif source == 'Original':
                assert groups == {42: {2: 'Edited'}}
            else:
                assert not groups and report['unresolved'] == {42: [2]}

        # A later English snapshot must preserve edits and reject unrelated rows.
        english = root / 'Imports/sod/RAW-TEXT-GL-En/ScenarioScript'
        english.mkdir(parents=True)
        (english / '42.toml').write_text('[translation]\n42-2 = "Official"\n', encoding='utf8')
        assert not sod.discover(root / 'Imports', packs)
        for current, expected in [('Official', {42: {2: 'Edited'}}), ('Different', {})]:
            row.text.side_effect = {10: 'Changed', 13: current}.__getitem__
            groups = read_pack(target).groups
            report = dict(matched={}, unresolved={})
            with patch.object(alignment, 'rows', return_value=[row, row]):
                sod.reconcile(target, groups, {}, report)
            assert groups == expected

        moved = Mock()
        moved.int64.return_value = 42
        moved.int32.return_value = 0
        moved.text.side_effect = {10: 'Original', 13: 'Edited'}.__getitem__
        groups = read_pack(target).groups
        report = dict(matched={}, unresolved={})
        with patch.object(alignment, 'rows', return_value=[row, row, moved]):
            sod.reconcile(target, groups, {}, report)
        assert not groups and report['redundant'] == {42: [2]}

    script = [('A', 'What happened?'), ('', ''), ('B', 'Good morning!')]
    anchors = {'42-1': 'A', '42-3': 'B'}

    def match(lines, branches=(0, 0, 0)):
        return alignment.neighbors(42, lines, script, {}, anchors, branches)

    assert match({2: 'What happened!'}) == {2: 1}
    assert not match({1: 'Occupied', 2: 'What happened!'})
    assert not match({2: 'What happened!'}, (1, 0, 0))
    assert not match({2: '...'})
    assert not match({2: 'Good morning!', 4: 'Good morning!'})
    script[0] = ('Changed', 'What happened?')
    assert not match({2: 'What happened!'})
    script[1] = ('B', '')
    assert match({2: 'Hello!'}) == {2: 3}
    script[0] = ('B', 'Another greeting')
    anchors['42-1'] = 'B'
    assert not match({2: 'Hello!'})

    assert normalize('One\nTwo', '[ns1] A\n[ns2] B') == '[ns1] One\n[ns2] Two'
    assert normalize('One', '[ns1] A\n[ns2] B') == 'One'
    assert normalize('Hi Sensei!', '[USERNAME] Sensei') == 'Hi [USERNAME] Sensei!'
    assert normalize('Sensei, Sensei', '[USERNAME] Sensei') == 'Sensei, Sensei'
    caption = '[wa:10][log]Hi[wa:20]![/log]'
    assert normalize(caption, '[log]Hello[/log][wa:50]') == caption
    assert normalize('Hi!', 'Hello[wa:50]') == 'Hi!'
    assert normalize(caption, 'Hello') == caption
    assert normalize(caption, '[log]Hello[wa:30][/log][wa:50]') == caption


def check_regions():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        packs = root / 'Packs'
        packs.mkdir()
        base = root / 'Imports' / 'sod'

        def put(branch, name, text):
            path = base / branch / (name + '.toml')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('[translation]\n' + text + '\n', encoding='utf8')

        for branch in ('RAW-TEXT-JP-Jp', 'TL-TEXT', 'TL-TEXT-pt-br', 'TL-TEXT-ru-ru'):
            put(branch, 'ScenarioScript/42', '42-1 = "日本語"')
        ru = 'TL-TEXT-ru-ru'
        put(ru, 'ScenarioScript/42', '42-1 = "日本語"\n40-1 = "Other"\n42-3 = 123')
        put(ru, 'ScenarioScript/43', '43-1 = "Valid"\n43-2 = "Unclosed')
        put(ru, 'LocalizeExcel', '123 = "Label"\n4294967296 = "Overflow"')
        put(ru, 'ScenarioCharacterNameExcel', '1-NameJP = "Name",')
        put(ru, 'AcademyMessangerExcel/123', '123-1 = "Chat"\nabc = "Bad"')
        assert not sod.discover(root / 'Imports', packs)
        assert {p.name for p in packs.iterdir()} == {'sod', 'sod-pt-br', 'sod-ru-ru'}
        for slug, lang in [('sod', 'en'), ('sod-pt-br', 'pt-BR'), ('sod-ru-ru', 'ru-RU')]:
            pack = read_pack(packs / slug)
            meta, groups = pack.settings, pack.groups
            assert meta['language'] == lang and meta['fallback'] == 'en'
            assert groups == {42: {1: '日本語'}}
        target = packs / 'sod-ru-ru'
        assert not (target / 'ScenarioCharacterNameExcel.toml').exists()
        assert read_table(target / 'LocalizeExcel.toml') == {'123-Text': 'Label'}
        assert read_table(target / 'Reference/TL-TEXT/AcademyMessangerExcel/123.toml') == {'123-1': 'Chat'}
        warnings = json.loads((target / 'Reference/import-warnings.json').read_text('utf8'))
        assert len(warnings) == 6
        assert {v['key'] for v in warnings if 'key' in v} == {'40-1', '42-3', '4294967296', 'abc'}
        assert 'Unclosed' in (base / ru / 'ScenarioScript/43.toml').read_text('utf8')
        put(ru, 'ScenarioScript/42', '42-1 = "Updated"')
        assert not sod.discover(root / 'Imports', packs)
        assert read_pack(target).groups[42][1] == '日本語'

        # Folder names in another letter case must work on Linux too.
        base = root / 'Imports' / 'lower'
        for branch in ('raw-text-jp-jp', 'tl-text'):
            put(branch, 'ScenarioScript/42', '42-1 = "日本語"')
        assert not sod.discover(root / 'Imports', packs)
        assert read_pack(packs / 'lower').groups == {42: {1: '日本語'}}


if __name__ == '__main__':
    check()
    check_regions()
    check_alignment()
