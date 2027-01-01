"""Stands in for Unity assets in the importer tests."""
import struct
from types import SimpleNamespace


class Asset:
    """The parts of a UnityPy object that the importer uses."""
    def __init__(self, kind, name, image=None, raw=b''):
        self.type = SimpleNamespace(name=kind)
        self.name, self.image, self.raw = name, image, raw

    def peek_name(self):
        return self.name

    def read(self):
        return self

    def get_raw_data(self):
        return self.raw


def sprite(name, *bounds):
    text = struct.pack('<I', len(name)) + name.encode()
    return text + b'\0' * (-len(text) % 4) + struct.pack('<4i', *bounds)
