"""Rebuild a compiled Panorama layout (.vxml_c) with extra panels.

laco.py <in.vxml_c> <out.vxml_c> <parent selector> <tag> [attr=value ...]

The layout tree (LaCo block) is read with kv3.py, a PANEL node is appended to the
first PANEL whose tag name (or id attribute) equals <parent selector>, and the tree is written back as an
uncompressed binary KV3 (version 1). Other resource blocks are copied unchanged.
"""
import struct
import sys

import kv3

ENC_UNCOMPRESSED = bytes.fromhex('0005861BD8F7C140AD8275A48267E714')
FMT_GENERIC = bytes.fromhex('7C161274E9069846AFF2E63EB59037E7')


def encode(root):
    strings, index = [], {}

    def sid(s):
        if s not in index:
            index[s] = len(strings); strings.append(s)
        return index[s]

    def val(v):
        if v is None:
            return b'\x01'
        if v is True or v is False:
            return b'\x02' + bytes([v])
        if isinstance(v, int):
            return b'\x03' + struct.pack('<q', v)
        if isinstance(v, float):
            return b'\x05' + struct.pack('<d', v)
        if isinstance(v, str):
            return b'\x06' + struct.pack('<i', sid(v) if v else -1)
        if isinstance(v, list):
            return b'\x08' + struct.pack('<i', len(v)) + b''.join(val(x) for x in v)
        return b'\x09' + struct.pack('<i', len(v)) + b''.join(struct.pack('<i', sid(k)) + val(x) for k, x in v.items())

    body = val(root)
    table = struct.pack('<I', len(strings)) + b''.join(s.encode('utf-8') + b'\0' for s in strings)
    return b'VKV\x03' + ENC_UNCOMPRESSED + FMT_GENERIC + table + body + struct.pack('<I', 0xFFFFFFFF)


def dump_laco(path):
    with open(path, 'rb') as f: data = f.read()
    at, count = struct.unpack_from('<II', data, 8); at += 8
    for i in range(count):
        kind, offset, length = struct.unpack_from('<4sII', data, at + 12 * i); start = at + 12 * i + 4 + offset
        if kind == b'LaCo': return kv3.read(data[start:start + length])
    raise ValueError(f'{path} has no layout tree')


def attr(name, value):
    return {'eType': 'PANEL_ATTRIBUTE', 'name': name, 'child': {'eType': 'PANEL_ATTRIBUTE_VALUE', 'name': value}}


def find_panel(node, selector):
    if isinstance(node, dict):
        if node.get('eType') == 'PANEL':
            ids = [c['child']['name'] for c in node.get('vecChildren', []) if c.get('eType') == 'PANEL_ATTRIBUTE' and c.get('name') == 'id']
            if node.get('name') == selector or selector in ids:
                return node
        for v in node.values():
            found = find_panel(v, selector)
            if found:
                return found
    elif isinstance(node, list):
        for v in node:
            found = find_panel(v, selector)
            if found:
                return found
    return None


def rebuild(src, out, laco):
    data = open(src, 'rb').read()
    size, hver, ver, boff, count = struct.unpack('<IHHII', data[:16])
    blocks = []
    for i in range(count):
        at = 8 + boff + 12 * i
        kind = data[at:at + 4]; off, length = struct.unpack('<II', data[at + 4:at + 12])
        blocks.append((kind, laco if kind == b'LaCo' else data[at + 4 + off:at + 4 + off + length]))
    head = 16 + 12 * count
    body, table, cursor = b'', b'', (head + 15) // 16 * 16
    for i, (kind, blob) in enumerate(blocks):
        at = 16 + 12 * i
        table += kind + struct.pack('<II', cursor - (at + 4), len(blob))
        body += blob
        pad = -(cursor + len(blob)) % 16 if i < count - 1 else 0
        body += b'\0' * pad; cursor += len(blob) + pad
    total = cursor
    result = struct.pack('<IHHII', total, hver, ver, boff, count) + table
    result += b'\0' * ((head + 15) // 16 * 16 - head) + body
    open(out, 'wb').write(result)


if __name__ == '__main__':
    src, out, selector, tag, *attrs = sys.argv[1:]
    tree = dump_laco(src)
    parent = find_panel(tree, selector)
    assert parent, f'no panel {selector}'
    parent.setdefault('vecChildren', []).append(
        {'eType': 'PANEL', 'name': tag, 'vecChildren': [attr(*a.split('=', 1)) for a in attrs], 'sourceLineColumn': [900, 4]})
    rebuild(src, out, encode(tree))
    print('wrote', out)
