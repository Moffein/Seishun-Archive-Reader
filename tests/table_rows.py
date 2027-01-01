"""Builds game table rows for the importer tests."""
import struct


def text(value):
    value = value.encode()
    return struct.pack('<I', len(value)) + value + b'\0' * (-len(value) % 4)


def record(**slots):
    """Encode a row: integers, strings, lists of strings and (type, list) vectors of numbers, as _1=value."""
    slots = {int(name[1:]): value for name, value in slots.items()}
    table = 8 + 2 * max(slots)
    table += -table % 4
    head = bytearray(table + 4 + 8 * len(slots))
    struct.pack_into('<IHH', head, 0, table, 4 + 2 * max(slots), 4 + 8 * len(slots))
    struct.pack_into('<i', head, table, table - 4)
    tail = b''
    for index, (slot, value) in enumerate(sorted(slots.items())):
        pos = table + 4 + 8 * index
        struct.pack_into('<H', head, 6 + 2 * slot, pos - table)
        if isinstance(value, int):
            struct.pack_into('<q', head, pos, value)
            continue
        struct.pack_into('<I', head, pos, len(head) + len(tail) - pos)
        if isinstance(value, str):
            tail += text(value)
        elif isinstance(value, tuple):
            kind, numbers = value
            tail += struct.pack(f'<I{len(numbers)}{kind}', len(numbers), *numbers)
        else:
            offsets = entries = b''
            for i, entry in enumerate(value):
                offsets += struct.pack('<I', 4 * (len(value) - i) + len(entries))
                entries += text(entry)
            tail += struct.pack('<I', len(value)) + offsets + entries
        tail += b'\0' * (-len(tail) % 4)
    return bytes(head + tail)
