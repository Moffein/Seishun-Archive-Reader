"""Verify overlay alignment without editing the installed library."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_translations.viewer import dotnet


def check(work):
    shutil.copytree('.import', work / '.import')
    scenes = work / 'Assets/scenes'
    scenes.mkdir(parents=True)
    for name in ('1000006.json', 't10000.json'):
        shutil.copyfile(Path('Assets/scenes') / name, scenes / name)
    chat = scenes / 't10000.json'
    thread = chat.read_bytes()
    messages = json.loads(thread)
    for message in messages:
        if message.get('image'):
            images = work / 'Assets/images'
            images.mkdir(exist_ok=True)
            (images / Path(message['image']).name).touch()
    request = dict(groups={1000006: {33: 'Caption'}}, fallback='en',
                   messages={'10000-100000010-327': 'Message'})
    (work / 'input.json').write_text(json.dumps(request))
    runtime = dotnet()
    if runtime != 'dotnet':
        runtime = str(Path(runtime).resolve())

    def compile_overlays():
        subprocess.run([runtime, Path('app/StoryViewer.dll').resolve(), '--compile-fan',
                        'input.json', 'result.json'], cwd=work, check=True)
        data = json.loads((work / 'result.json').read_bytes())
        return '1000006' in data['scenes'], 't10000' in data['chats']

    assert compile_overlays() == (True, True)
    messages[0]['next'] += 1
    chat.write_text(json.dumps(messages))
    assert compile_overlays() == (True, False)
    chat.write_bytes(thread)
    scene = scenes / '1000006.json'
    original = scene.read_bytes()
    steps = json.loads(original)
    steps[0]['bg'] = 'alternate'
    scene.write_text(json.dumps(steps))
    assert compile_overlays() == (True, True)
    accepted = []
    for field in ('speaker', 'branch', 'timed', 'name', 'retry', 'type'):
        steps = json.loads(original)
        if field == 'timed':
            next(step for step in steps if step.get('timed'))['timed']['parts'][0]['wait'] = 999
        else:
            next(step for step in steps if step.get('name'))[field] = 'changed' if field in ('name', 'type') else 999
        scene.write_text(json.dumps(steps))
        story_ok, chat_ok = compile_overlays()
        assert chat_ok
        if story_ok:
            accepted.append(field)
    assert not accepted, accepted


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp))
