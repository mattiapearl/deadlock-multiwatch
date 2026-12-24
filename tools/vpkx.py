"""vpkx.py <pak_dir.vpk> <inner path> <out file> - extract one file from a VPK (v1/v2)."""
import struct, sys
def entries(p):
    f = open(p, 'rb'); sig, ver, tree = struct.unpack('<III', f.read(12))
    hdr = 12
    if ver == 2: f.read(16); hdr = 28
    def rs():
        b = bytearray()
        while True:
            c = f.read(1)
            if c in (b'\0', b''): return b.decode('latin1')
            b += c
    while True:
        ext = rs()
        if not ext: break
        while True:
            path = rs()
            if not path: break
            while True:
                name = rs()
                if not name: break
                crc, pre, arc, off, ln, term = struct.unpack('<IHHIIH', f.read(18))
                yield f'{path}/{name}.{ext}', arc, off, ln, f.read(pre), hdr + tree
if __name__ == '__main__':
    pak, inner, out = sys.argv[1:4]
    for name, arc, off, ln, pre, base in entries(pak):
        if name == inner:
            if arc == 0x7FFF:
                f = open(pak, 'rb'); f.seek(base + off)
            else:
                f = open(pak.replace('_dir.vpk', f'_{arc:03d}.vpk'), 'rb'); f.seek(off)
            open(out, 'wb').write(pre + f.read(ln)); print('ok', name, len(pre) + ln); break
    else:
        print('not found')
