"""Readers for the one-based Global table slots used by viewer/FlatRow.cs."""
import struct


def rows(path):
    """Yield complete length-prefixed rows from an exported table."""
    with path.open('rb') as stream:
        while prefix := stream.read(4):
            if len(prefix) != 4:
                raise ValueError(f'Truncated row length in {path}')
            size = int.from_bytes(prefix, 'little')
            data = stream.read(size)
            if len(data) != size:
                raise ValueError(f'Truncated row in {path}')
            yield FlatRow(data)


class FlatRow:
    def __init__(self, data):
        self.data = data
        self.root = self._offset(0)
        self.table = self.root - struct.unpack_from('<i', data, self.root)[0]
        self.count = struct.unpack_from('<H', data, self.table)[0] // 2 - 2

    def _offset(self, pos):
        return pos + struct.unpack_from('<I', self.data, pos)[0]

    def _position(self, slot):
        if not 1 <= slot <= self.count:
            return None
        offset = struct.unpack_from('<H', self.data, self.table + 2 + 2 * slot)[0]
        return self.root + offset if offset else None

    def _number(self, slot, fmt, default):
        pos = self._position(slot)
        return default if pos is None else struct.unpack_from(fmt, self.data, pos)[0]

    def int32(self, slot, default=0):
        return self._number(slot, '<i', default)

    def uint32(self, slot, default=0):
        return self._number(slot, '<I', default)

    def int64(self, slot, default=0):
        return self._number(slot, '<q', default)

    def boolean(self, slot):
        return self._number(slot, '<?', False)

    def _vector(self, slot, kind):
        pos = self._position(slot)
        if pos is None:
            return ()
        start = self._offset(pos)
        count = struct.unpack_from('<I', self.data, start)[0]
        return struct.unpack_from(f'<{count}{kind}', self.data, start + 4)

    def ids(self, slot):
        return self._vector(slot, 'q')

    def int32s(self, slot):
        return self._vector(slot, 'i')

    def texts(self, slot):
        """Every entry of a list of strings."""
        pos = self._position(slot)
        if pos is None:
            return []
        start = self._offset(pos)
        count = struct.unpack_from('<I', self.data, start)[0]
        return [self._string(self._offset(start + 4 + 4 * index)) for index in range(count)]

    def text(self, slot, vector=False):
        pos = self._position(slot)
        if pos is None:
            return ''
        start = self._offset(pos)
        if vector:
            # Video tables store a list of paths. Use the first.
            if not struct.unpack_from('<I', self.data, start)[0]:
                return ''
            start = self._offset(start + 4)
        return self._string(start)

    def _string(self, start):
        size = struct.unpack_from('<I', self.data, start)[0]
        return self.data[start + 4:start + 4 + size].decode('utf-8')
