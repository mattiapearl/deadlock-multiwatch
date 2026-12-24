"""Reader for Valve's binary KV3 data (version 5, as in compiled Panorama layouts). read(bytes) -> dict / list / str / int / float / bool / None"""
import struct

NULL, BOOL, INT64, UINT64, DOUBLE, STRING, BLOB, ARRAY, OBJECT, ARRAY_TYPED, INT32, UINT32, TRUE, FALSE, ZERO, ONE, ZERO_F, ONE_F, FLOAT, INT16, UINT16 = range(1, 22)
INT32_AS_BYTE, ARRAY_BYTE_LENGTH, ARRAY_AUXILIARY = 23, 24, 25


def lz4(data, size):
    out, i = bytearray(), 0
    while i < len(data):
        token = data[i]; i += 1
        n = token >> 4
        if n == 15:
            while True:
                b = data[i]; i += 1; n += b
                if b != 255: break
        out += data[i:i + n]; i += n
        if i >= len(data): break
        back = data[i] | data[i + 1] << 8; i += 2
        n = token & 15
        if n == 15:
            while True:
                b = data[i]; i += 1; n += b
                if b != 255: break
        for _ in range(n + 4): out.append(out[-back])
    if len(out) != size: raise ValueError(f'LZ4: {len(out)} bytes instead of {size}')
    return bytes(out)


class Streams:
    """one buffer: the values of 1, 2, 4 and 8 bytes lie in four separate stretches"""
    def __init__(self, data, at, *counts):
        self.data, self.at = data, {}
        for width, count in zip((1, 2, 4, 8), counts):
            if count: at = (at + width - 1) // width * width
            self.at[width] = at; at += width * count
        self.end = at

    def take(self, code):
        width = struct.calcsize(code); value, = struct.unpack_from('<' + code, self.data, self.at[width]); self.at[width] += width
        return value

    def text(self):
        end = self.data.index(0, self.at[1]); value = self.data[self.at[1]:end].decode('utf-8'); self.at[1] = end + 1
        return value


SIMPLE = {NULL: lambda s: None, BOOL: lambda s: s.take('B') == 1, INT64: lambda s: s.take('q'), UINT64: lambda s: s.take('Q'), DOUBLE: lambda s: s.take('d'),
          INT32: lambda s: s.take('i'), UINT32: lambda s: s.take('I'), TRUE: lambda s: True, FALSE: lambda s: False, ZERO: lambda s: 0, ONE: lambda s: 1,
          ZERO_F: lambda s: 0.0, ONE_F: lambda s: 1.0, FLOAT: lambda s: s.take('f'), INT16: lambda s: s.take('h'), UINT16: lambda s: s.take('H'),
          INT32_AS_BYTE: lambda s: s.take('B')}


def read(data):
    if data[:4] != b'\x05\x33VK': raise ValueError(f'KV3 version {data[0]} is not supported')
    head = struct.unpack_from('<IHHIIIIHHIIIIII12I', data, 20)
    method, _, _, bytes1, bytes4, bytes8, types, _, _, _, _, blobs, _, bytes2, _ = head[:15]
    size1, packed1, size2, packed2, b1, b2, b4, b8, _, objects, _, _ = head[15:]
    at = 20 + struct.calcsize('<IHHIIIIHHIIIIII12I')
    if blobs or method not in (0, 1): raise ValueError(f'KV3 data with {blobs} binary parts, compression {method}, is not supported')
    if method: first = lz4(data[at:at + packed1], size1); second = lz4(data[at + packed1:at + packed1 + packed2], size2)
    else: first = data[at:at + size1]; second = data[at + size1:at + size1 + size2]
    side = Streams(first, 0, bytes1, bytes2, bytes4, bytes8)
    strings = [side.text() for _ in range(side.take('i'))]
    lengths = iter(struct.unpack_from(f'<{objects}i', second, 0))
    main = Streams(second, objects * 4, b1, b2, b4, b8)
    kinds = iter(second[main.end:main.end + types])

    def kind():
        value = next(kinds)
        if value & 0x80: value &= 0x3F; next(kinds)                             # a flag such as "resource:" follows
        return value

    def value(k, s):
        if k in SIMPLE: return SIMPLE[k](s)
        if k == STRING:
            i = s.take('i'); return '' if i < 0 else strings[i]
        if k == ARRAY: return [value(kind(), s) for _ in range(s.take('i'))]
        if k in (ARRAY_TYPED, ARRAY_BYTE_LENGTH, ARRAY_AUXILIARY):
            n = s.take('i' if k == ARRAY_TYPED else 'B'); each = kind()
            return [value(each, side if k == ARRAY_AUXILIARY else s) for _ in range(n)]
        if k == OBJECT: return {strings[main.take('i')]: value(kind(), s) for _ in range(next(lengths))}
        raise ValueError(f'unknown KV3 value type {k}')
    result = value(kind(), main)
    left = len(list(kinds)), len(list(lengths)), main.end - main.at[8]
    if left != (0, 0, 0): raise ValueError(f'KV3 data not read to its end: {left}')
    return result
