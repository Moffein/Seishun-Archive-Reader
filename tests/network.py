"""Check local playback and isolation from the network."""
import ipaddress
import fcntl
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import time
import urllib.request

root = Path(__file__).resolve().parents[1]
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
port = os.environ.get('VIEWER_PORT', '48931')
local = f'http://127.0.0.1:{port}/'
addresses = []
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
    for _, interface in socket.if_nameindex():
        try:
            data = fcntl.ioctl(probe.fileno(), 0x8915, struct.pack('256s', interface.encode()[:15]))
            addresses.append(socket.inet_ntoa(data[20:24]))
        except OSError:
            pass
address = next(a for a in addresses if ipaddress.ip_address(a).version == 4
               and not ipaddress.ip_address(a).is_loopback)


def get(url, headers=None):
    return client.open(urllib.request.Request(url, headers=headers or {}), timeout=2)


def ready():
    try:
        with get(local) as response:
            return response.status == 200
    except OSError:
        return False


assert not ready(), 'Close the existing viewer before testing network startup.'
args = [str(root/'run.sh'), '--no-browser', '--port='+port]
# No PTY and DISPLAY can be set. Server mode must stay in the foreground.
proc = subprocess.Popen(args, cwd='/tmp', stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
try:
    deadline = time.monotonic() + 10
    while not ready() and time.monotonic() < deadline and proc.poll() is None:
        time.sleep(.1)
    assert ready(), 'Viewer did not start'
    assert os.readlink(f'/proc/{proc.pid}/exe').endswith('/dotnet'), 'Headless startup opened a terminal'
    try:
        with socket.create_connection((address, int(port)), timeout=2):
            raise AssertionError('Viewer accepted a non-loopback connection')
    except OSError:
        pass
    for path, content in [('', b'Seishun Archive Reader'), ('library.json', b'Foreclosure Task Force'),
                          ('app.js', b'commitCast')]:
        with get(local+path) as response:
            assert response.status == 200 and content in response.read(), path
    with get(local+'video/10000_title_video_en.mp4', {'Range': 'bytes=0-63'}) as response:
        assert response.status == 206 and len(response.read()) == 64
    print('Local library, reader, video ranges and network isolation passed')
finally:
    proc.send_signal(signal.SIGTERM)
    log, _ = proc.communicate(timeout=10)
    assert proc.returncode == 0, log.decode(errors='replace')
