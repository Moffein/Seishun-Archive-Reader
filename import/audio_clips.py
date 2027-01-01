"""Decode Unity sound banks to PCM WAV without opening an audio device."""
import io
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import wave

from UnityPy.helpers.ResourceReader import get_resource_data

TOOLS = Path(__file__).resolve().parents[1]/'.tools'
CLI = TOOLS/('vgmstream-win-x64/vgmstream-cli.exe' if os.name == 'nt'
             else 'vgmstream-linux-x64/vgmstream-cli')


class DecodeError(RuntimeError):
    """An import should not silently drop a sound if the decoder fails."""


def decode_bank(bank):
    # vgmstream needs seekable input. Only the compressed bank touches disk.
    with tempfile.TemporaryDirectory(prefix='story-audio-') as folder:
        path = Path(folder)/'clip.fsb'
        path.write_bytes(bank)
        try:
            result = subprocess.run([CLI, '-i', '-p', path], cwd=folder,
                                    capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise DecodeError(f'Cannot run vgmstream: {error}') from error
    if result.returncode or not result.stdout.startswith(b'RIFF'):
        detail = result.stderr.decode(errors='replace').strip()
        raise DecodeError(f'vgmstream failed ({result.returncode}): {detail}')
    return result.stdout


def decode(clip):
    data = clip.read()
    if data.m_AudioData:
        bank = bytes(data.m_AudioData)
    elif data.m_Resource:
        resource = data.m_Resource
        bank = get_resource_data(resource.m_Source, clip.assets_file,
                                 resource.m_Offset, resource.m_Size)
    else:
        raise DecodeError(f'No audio data for {data.m_Name}')
    if bank.startswith(b'RIFF'):
        return bank
    try:
        return decode_bank(bank)
    except DecodeError as error:
        raise DecodeError(f'{data.m_Name}: {error}') from error


def check_decoder():
    """Exercise the installed executable and its libraries with a synthetic FSB5 bank."""
    samples = struct.pack('<256h', *range(256))
    # FSB5 v1, one PCM16 stream, 256 mono frames at frequency index 5 (22050 Hz).
    header = struct.pack('<4s6I32xQ', b'FSB5', 1, 1, 8, 0, len(samples), 2,
                         (256 << 34) | (5 << 1))
    with wave.open(io.BytesIO(decode_bank(header + samples))) as wav:
        if wav.getparams()[:4] != (1, 2, 22050, 256) or wav.readframes(256) != samples:
            raise DecodeError('Unexpected output from vgmstream')
    print('vgmstream audio decoder ready.')


if __name__ == '__main__':
    check_decoder()
