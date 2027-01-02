"""Integration test against the installed Global extract. Run from the project root."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def compile_fan(lines, timeout=None, **groups):
    runtime = 'dotnet-win-x64/dotnet.exe' if os.name == 'nt' else 'dotnet-linux-x64/dotnet'
    dotnet = Path('.tools') / runtime
    with tempfile.TemporaryDirectory() as tmp:
        request, result = Path(tmp) / 'input.json', Path(tmp) / 'output.json'
        request.write_text(json.dumps(dict(groups={'1000006': lines, **groups}, fallback='en')), encoding='utf8')
        subprocess.run([str(dotnet) if dotnet.is_file() else 'dotnet', 'app/StoryViewer.dll',
                        '--compile-fan', request, result], check=True, timeout=timeout)
        return json.loads(result.read_text('utf8'))


def check():
    # The first displayed answer can select a later branch.
    reordered = '[s16]First[s15]Second'
    data = compile_fan({}, **{
        '10034070': {138: reordered},
        '10030060': {177: '[s] "[s] "Answer"'},
        '10049140': {110: '#clearSt'},
        '90000155': {25: 'Hello [USERNAME]'},
    })
    assert not data['rejected']
    def texts(group):
        return [row['text'] for row in data['scenes'][group]['lines'].values()]
    assert texts('10034070') == [reordered]
    assert texts('10030060') == ['[s] "Answer"']
    assert texts('90000155') == ['Hello [USERNAME]']
    assert '10049140' not in data['scenes']
    # The translator may leave the player's name out, but not add one that no source has.
    data = compile_fan({}, **{'90000155': {25: 'Hello Sensei'}})
    assert not data['rejected']
    assert texts('90000155') == ['Hello Sensei']
    data = compile_fan({}, **{'90000155': {25: '[USERNAME], [USERNAME] and [USERNAME]'}})
    assert data['rejected'] == {'90000155': [25]}
    data = compile_fan({}, **{
        '10034070': {138: '[s16]First[s16]Second'},
        '10030060': {177: '[s]Meaningful[s]Answer'},
        '10049140': {110: '#wait'},
    })
    assert data['rejected'] == {'10034070': [138], '10049140': [110]}
    assert texts('10030060') == ['[s]Meaningful[s]Answer']
    assert data['adaptedChoices'] == {'10030060': [177]}

    data = compile_fan({}, **{
        '10034070': {26: 'Only response', 34: '[s6]Second', 138: '[s16]B[s99]Extra[s15]A',
                     153: '[s99]Only', 165: '[as1]Quiz', 190: '#clearSt', 205: '[s23]'},
        '901010400430': {30: 'Never collapse a quiz'},
    })
    assert data['adaptedChoices'] == {'10034070': [26, 34, 138, 153]}
    assert data['rejected'] == {'10034070': [165, 190, 205], '901010400430': [30]}
    assert texts('10034070') == ['[s3]Only response', '[s6]Second', '[s16]B[s15]Extra[s15]A', '[s17]Only']
    assert all(line['adaptedChoices'] for line in data['scenes']['10034070']['lines'].values())

    # Two complete names can occupy fewer slots than the original glyphs.
    fragments = {54: 'I', 62: 'Ki', 113: 'Kura', 117: 'Mo', 121: 'E',
                 174: 'Sawa', 178: 'Mi', 180: 'Yu', 255: 'Yuki', 259: 'Mi', 261: 'Ya'}
    data = compile_fan({}, **{'41030': fragments})
    # Sawa differs from the installed spelling Kasumizawa.
    assert data['rejected'] == {'41030': [174]}, data['rejected']
    assert '41030' not in data['scenes']
    # A changed name, incomplete pair, reversed fragments and extra markup
    # must stay visible in diagnostics. Keep the valid name replacement.
    data = compile_fan({}, **{'41030': {
        52: 'Other', 54: 'I', 62: 'Ki', 113: 'Kura',
        174: 'Sawa', 178: 'Yu', 180: 'Mi', 255: 'Yuki', 259: 'Mi', 261: 'Ya[wa:10]',
    }})
    assert sorted(data['rejected']['41030']) == [54, 62, 113, 174, 178, 180, 255, 259, 261]
    assert texts('41030') == ['Other']

    # Aru's timed captions have a single trailing wait in Global.
    lines = {
        33: 'First[wa:800] second[wa:1500] third',
        37: 'No pauses',
        39: '[wa:50][b]Leading[/b][wa:10][wa:25] end[wa:300]',
        42: 'Different[wa:222]',
        47: 'Invalid[wa:-1]',
        52: 'Too long[wa:60001]',
        57: 'Broken[wa:150',
        59: '[USERNAME] added',
        62: '[s1]Unexpected choice',
        65: 'Limit[wa:60000]',
    }
    data = compile_fan(lines)
    assert sorted(data['rejected']['1000006']) == [47, 52, 57, 59, 62]
    compiled = data['scenes']['1000006']['lines'].values()
    parts = {line['text']: line['timed']['parts'] for line in compiled}
    assert [(p.get('wait', 0), p['text']) for p in parts['First second third']] == [
        (0, 'First'), (800, ' second'), (1500, ' third')]
    assert not any(p.get('wait') for p in parts['No pauses'])
    assert [p['wait'] for p in parts['Leading end']] == [50, 10, 25, 300]
    assert parts['Different'][-1]['wait'] == 222
    assert parts['Limit'][-1]['wait'] == 60000

    # Unclosed tags used to take minutes. A closed one still supplies the log.
    lines = {33: '[log]' * 13000 + 'Unclosed', 37: '[wa:10]Shown [LOG=]odd[log=Aru]kept\nline[/log] end'}
    data = compile_fan(lines, timeout=60)
    logs = {line['text']: line['timed'].get('log') for line in data['scenes']['1000006']['lines'].values()}
    assert logs['Unclosed'] is None
    assert [entry['text'] for entry in logs['Shown [LOG=]oddkept\nline end']] == ['kept\nline']


if __name__ == '__main__':
    check()
