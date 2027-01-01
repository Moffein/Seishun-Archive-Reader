"""Run from the project root after building the viewer. All writes use a temporary library."""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'import'))
from translation_packs import library_signature


def check(assets, expected):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    command = ['dotnet', str(ROOT / 'app/StoryViewer.dll'), str(assets), '--no-browser', f'--port={port}']
    process = subprocess.Popen(command)
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError('Viewer exited before the test')
            client = HTTPConnection('127.0.0.1', port, timeout=5)
            try:
                client.connect()
                break
            except ConnectionRefusedError:
                time.sleep(.05)
        else:
            raise RuntimeError('Viewer startup timed out')

        def read(path):
            client.request('GET', '/fan/sample/' + path + '.json')
            response = client.getresponse()
            assert response.status == 200, response.status
            return json.loads(response.read())

        if expected is None or isinstance(expected, list):
            client.request('GET', '/fan.json')
            response = client.getresponse()
            assert response.status == 200
            assert [pack['id'] for pack in json.loads(response.read())] == (expected or [])
            client.close()
            return

        menu = read('library')
        for field in ('entries', 'items', 'labels'):
            assert bool(menu.get(field)) == expected, menu
        assert read('1') and read('t1')
        client.request('GET', '/fan.json')
        sample, = json.loads(client.getresponse().read())
        assert sample['id'] == 'sample' and sample['regular'] and not sample['bold']
        for slot, status in [('regular', 200), ('bold', 404), ('other', 204)]:
            client.request('GET', '/fan/sample/fonts/' + slot)
            response = client.getresponse()
            assert response.status == status and response.getheader('Cache-Control') == 'no-store'
            assert response.read() == (b'font' if slot == 'regular' else b'')
        for name in ('1', 't1'):
            path = Path(assets) / 'scenes' / (name + '.json')
            original = path.read_bytes()
            for change in (lambda: path.write_bytes(b'[]'), path.unlink):
                change()
                client.request('GET', '/fan/sample/' + name + '.json')
                response = client.getresponse()
                assert response.status == 204 and not response.read()
            path.write_bytes(original)
            assert read(name)
        client.close()
    finally:
        process.terminate()
        process.wait(timeout=10)


def main():
    Path('import').mkdir()
    shutil.copy(ROOT / 'import/fan-library-inputs.txt', 'import')
    scenes = Path('Assets/scenes')
    scenes.mkdir(parents=True)
    Path('Assets/library.json').write_bytes(b'[]')
    catalog = scenes / 'items.json'
    catalog.write_bytes(b'{}')
    for name in ('1', 't1'):
        (scenes / (name + '.json')).write_bytes(b'{}')
    root = Path('UserAssets/Translations')
    (root / 'Cache').mkdir(parents=True)
    (root / 'Packs/sample').mkdir(parents=True)
    (root / 'Packs/sample/manifest.json').write_bytes(b'{}')
    fonts = root / 'Packs/sample/Fonts'
    fonts.mkdir()
    (fonts / 'regular.TTF').write_bytes(b'font')  # Any letter case, also on Linux.
    (fonts / 'Other.ttf').write_bytes(b'private')
    scene = dict(digest=hashlib.sha256(b'{}').hexdigest().upper(), lines={'1': dict(text='ok')})
    pack = dict(id='sample', name='Sample', language='en', fallback='en',
                scenes={'1': scene}, chats={'t1': scene}, labels={'Reply': 'test'},
                items={'1': dict(name='test')}, entries={'1': dict(title='test')})
    cache = root / 'Cache/sample.json'
    cache.write_text(json.dumps(pack))
    check('Assets', False)
    pack['librarySignature'] = library_signature()
    cache.write_text(json.dumps(pack))
    check('Assets', True)
    band = scenes / 'band.json'
    band.write_bytes(b'{}')
    check('Assets', False)
    band.unlink()
    check('Assets', True)
    (root / '.pending').mkdir()
    marker = root / '.pending/sample.json'
    marker.write_text('{}')
    check('Assets', None)
    marker.unlink()
    shutil.copytree('Assets', 'Other')
    Path('Other/library.json').write_bytes(b'{}')
    check('Other', False)
    catalog.write_bytes(b'[]')
    check('Assets', False)
    # The menu lists packs by ID, whatever order the drive returns.
    names = ['sample-2', 'zulu', 'alpha', 'mike', 'bravo', 'yankee', 'charlie']
    for name in names:
        shutil.copytree(root / 'Packs/sample', root / 'Packs' / name)
        (root / 'Cache' / (name + '.json')).write_text(json.dumps(dict(pack, id=name)))
    check('Assets', ['alpha', 'bravo', 'charlie', 'mike', 'sample-2', 'sample', 'yankee', 'zulu'])


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.chdir(temp)
        try:
            main()
        finally:
            os.chdir(ROOT)
