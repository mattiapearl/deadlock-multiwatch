"""mkres.py: make a compiled Panorama script (.vts_c) or stylesheet (.vcss_c) from plain text.
Both kinds keep their text readable in the DATA block, so a stock file of the same kind serves as the envelope: every other block
is copied unchanged and only DATA is replaced. The template comes from the user's own game files; none is shipped here."""
import re, struct


def make(template, data, out):
    d = open(template, 'rb').read()
    size, header_version, version, table_at, count = struct.unpack('<IHHII', d[:16])
    blocks = []
    for i in range(count):
        at = 8 + table_at + 12 * i
        offset, length = struct.unpack('<II', d[at + 4:at + 12])                        # offset counts from its own position
        kind = d[at:at + 4]
        blocks.append((kind, data if kind == b'DATA' else d[at + 4 + offset:at + 4 + offset + length]))
    assert any(kind == b'DATA' for kind, _ in blocks), f'{template} has no DATA block'
    head = 16 + 12 * count
    start = (head + 15) // 16 * 16
    table, body, cur = b'', b'', start
    for i, (kind, blob) in enumerate(blocks):
        at = 16 + 12 * i
        table += kind + struct.pack('<II', cur - (at + 4), len(blob))
        pad = -(cur + len(blob)) % 16 if i < count - 1 else 0
        body += blob + b'\0' * pad
        cur += len(blob) + pad
    open(out, 'wb').write(struct.pack('<IHHII', cur, header_version, version, 8, count) + table + b'\0' * (start - head) + body)


def script(template, text, out):
    make(template, text.encode(), out)


def style(template, text, out):
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)                                 # the stock files carry no comments or line breaks
    text = re.sub(r'\s*([{};])\s*', r'\1', re.sub(r'\s+', ' ', text)).strip()
    make(template, b'\0' * 6 + text.encode(), out)      # DATA of a stylesheet: u32, u16 number of referenced files (none), then the text
