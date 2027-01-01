"""Check who may reach saved settings, and that sprite requests cannot stall the server.

Runs on Linux and Windows with synthetic data. Needs a built viewer.
"""
import base64
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOTNET = os.environ.get('BA_DOTNET', 'dotnet')
PORT = int(os.environ.get('VIEWER_PORT', '48931'))
QUEUE = 64  # MaxQueue in Portrait.cs
PIXEL = base64.b64decode('UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==')
JSON = {'Content-Type': 'application/json'}


class Viewer:
    def __init__(self, folder, *options):
        self.folder = folder
        command = [DOTNET, str(ROOT / 'app/StoryViewer.dll'), '--no-browser', f'--port={PORT}', *options,
                   str(folder / 'library')]
        self.process = subprocess.Popen(command, cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    def __enter__(self):
        for _ in range(300):
            if self.process.poll() is not None:
                raise RuntimeError('Viewer exited before the test')
            try:
                self.get('/index.html')
                return self
            except OSError:
                time.sleep(.1)
        raise RuntimeError('Viewer did not start')

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait(timeout=30)

    def request(self, method, path, body=None, headers=None, timeout=60, host='127.0.0.1'):
        client = http.client.HTTPConnection(host, PORT, timeout=timeout)
        try:
            client.request(method, path, body, {'Host': f'127.0.0.1:{PORT}', **(headers or {})})
            response = client.getresponse()
            return response.status, response.read()
        finally:
            client.close()

    def get(self, path, **options):
        return self.request('GET', path, **options)


def make_library(folder, models):
    cast = folder / 'library/cast'
    cast.mkdir(parents=True)
    (folder / 'library/library.json').write_text('[]')
    # Covering the whole picture several times makes drawing slow enough to observe.
    layer = dict(page='dot', xy=[-1024, 0, 1024, 0, 1024, 1664, -1024, 1664], uv=[0] * 8,
                 triangles=[0, 1, 2, 0, 2, 3] * 6, opacity=1, add=False)
    for number in range(models):
        (cast / f'm{number}.json').write_text(json.dumps(dict(poses={'01': [0]}, layers=[layer])))
    (cast / 'dot.webp').write_bytes(PIXEL)


class Hosting(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='story-hosting-')
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def saved(self, name):
        return json.loads((self.folder / 'UserAssets' / name).read_text('utf8'))

    def test_normal_launch(self):
        make_library(self.folder, 0)
        with Viewer(self.folder) as viewer:
            for name in ('settings', 'progress'):
                path = '/' + name
                self.assertEqual(viewer.request('PUT', path, '{"mine": 1}', JSON)[0], 204)
                self.assertEqual(json.loads(viewer.get(path)[1]), {'mine': 1})
                # Reject forwarded reads and writes before touching local files.
                for header in ('X-Forwarded-For', 'x-forwarded-proto', 'Forwarded', 'Via', 'X-Real-IP', 'CF-Connecting-IP'):
                    with self.subTest(path, header=header):
                        extra = {header: 'x'}
                        self.assertEqual(viewer.get(path, headers=extra)[0], 403)
                        self.assertEqual(viewer.request('PUT', path, '{"mine": 2}', {**JSON, **extra})[0], 403)
                with socket.create_connection(('127.0.0.1', PORT), timeout=30) as old:
                    old.sendall(f'GET {path} HTTP/1.0\r\nHost: 127.0.0.1:{PORT}\r\n\r\n'.encode())
                    self.assertIn(b' 403 ', old.makefile('rb').readline())
                self.assertEqual(self.saved(name + '.json'), {'mine': 1})
            self.assertEqual(viewer.get('/library.json', headers={'Host': 'example.org'})[0], 403)

    def test_local_only(self):
        make_library(self.folder, 0)
        with Viewer(self.folder) as viewer:
            self.assertEqual(viewer.get('/library.json'), (200, b'[]'))
            for path in ('/', '/library.json', '/fan.json', '/pose/m0/01.webp', '/video/demo.mp4'):
                for headers in ({'Host': 'stories.example.org'}, {'Forwarded': 'for=example'},
                                {'X-Forwarded-Host': 'example.org'}, {'Via': 'example'}):
                    with self.subTest(path=path, headers=headers):
                        self.assertEqual(viewer.get(path, headers=headers)[0], 403)
                        self.assertEqual(viewer.request('HEAD', path, headers=headers)[0], 403)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(('192.0.2.1', 9))  # Sends nothing. Finds this computer's address.
                address = probe.getsockname()[0]
            if not address.startswith('127.'):
                with self.assertRaises(OSError):
                    viewer.get('/index.html', host=address, timeout=5)

    def test_removed_options(self):
        make_library(self.folder, 0)
        for option in ('--proxy', '--lan'):
            with self.subTest(option=option):
                viewer = Viewer(self.folder, option)
                try:
                    self.assertEqual(viewer.process.wait(timeout=10), 1)
                finally:
                    viewer.process.kill()
                    viewer.process.wait()

    def test_sprite_requests_do_not_stall_the_server(self):
        make_library(self.folder, QUEUE + 12)
        with Viewer(self.folder) as viewer:
            connections = []
            for number in range(QUEUE + 10):
                link = socket.create_connection(('127.0.0.1', PORT), timeout=60)
                link.sendall(f'GET /pose/m{number}/01.webp?height=3328 HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\n\r\n'.encode())
                connections.append(link)
            refused = 0
            lock = threading.Lock()

            def listen(link):
                nonlocal refused
                try:
                    status = link.recv(12)
                except OSError:
                    return
                with lock:
                    refused += status.endswith(b'503')

            threads = [threading.Thread(target=listen, args=(link,), daemon=True) for link in connections]
            for thread in threads:
                thread.start()
            slowest = 0
            for _ in range(20):
                start = time.monotonic()
                self.assertEqual(viewer.get('/index.html')[0], 200)
                slowest = max(slowest, time.monotonic() - start)
                time.sleep(.05)
            self.assertLess(slowest, 3, 'Pages must open while sprites are drawn')
            self.assertGreater(refused, 0, 'A full queue must refuse more work')
            for link in connections:
                link.shutdown(socket.SHUT_RDWR)
                link.close()
            # Nobody waits for the rest any more, so it must not be drawn first.
            start = time.monotonic()
            status = 503
            while status == 503 and time.monotonic() - start < 15:
                # The server may need a moment to notice that the others have left.
                status, image = viewer.get(f'/pose/m{QUEUE + 11}/01.webp?height=832')
                time.sleep(.05)
            self.assertEqual((status, image[8:12]), (200, b'WEBP'))
            self.assertLess(time.monotonic() - start, 15, 'Abandoned sprites must be dropped')
            print(f'slowest page {slowest:.2f} s, {refused} refused, next sprite {time.monotonic() - start:.2f} s')


if __name__ == '__main__':
    unittest.main()
