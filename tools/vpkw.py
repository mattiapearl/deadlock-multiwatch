"""vpkw.py <out_dir.vpk> <inner path>=<file> ...  - write a small single-file VPK v2 (data embedded)."""
import hashlib, struct, sys, zlib
out, *pairs = sys.argv[1:]
tree, blob = {}, b''
for pair in pairs:
    inner, src = pair.split('=', 1); data = open(src, 'rb').read()
    path, _, fname = inner.rpartition('/'); name, _, ext = fname.rpartition('.')
    tree.setdefault(ext, {}).setdefault(path, []).append((name, zlib.crc32(data), len(blob), len(data))); blob += data
t = b''
for ext, paths in tree.items():
    t += ext.encode() + b'\0'
    for path, files in paths.items():
        t += path.encode() + b'\0'
        for name, crc, off, ln in files:
            t += name.encode() + b'\0' + struct.pack('<IHHIIH', crc, 0, 0x7FFF, off, ln, 0xFFFF)
        t += b'\0'
    t += b'\0'
t += b'\0'
head = struct.pack('<IIIIIII', 0x55AA1234, 2, len(t), len(blob), 0, 48, 0)
body = head + t + blob
other = hashlib.md5(t).digest() + hashlib.md5(b'').digest()
other += hashlib.md5(body + other).digest()
open(out, 'wb').write(body + other); print('wrote', out, len(body) + 48)
