"""logos.py - team logos: PNG files in the folder logos/, and the form in which the game takes them.

The game keeps small pictures as a header with a PNG file behind it. A logo gets the header of one of the game's own pictures (STOCK), so the game has to be
there. All of those are PNG files with 8 bits for each of red, green, blue and transparency, so a logo has to be one too; the dock page turns other pictures into
that by itself. Nothing but the picture is kept: no comments, no place or program where it was made."""
import hashlib, re, struct, threading, zlib
from pathlib import Path

STOCK = 'panorama/images/hud/objectives/healthbar_mask_png.vtex_c'
INSIDE = 'panorama/images/multiwatch/{}_png.vtex_c'                             # in the package and in the game folder; {}: the number of the logo
MOST, SIDE, SIZE = 32, 512, 1 << 20                                             # logos, pixels, bytes
MARK = b'\x89PNG\r\n\x1a\n'


def clean(data):
    """the picture alone, as a PNG file; ValueError says why the game could not show it"""
    if not data.startswith(MARK):
        raise ValueError('This is not a PNG file.')
    if len(data) > SIZE:
        raise ValueError(f'A logo can have {SIZE >> 20} MB at most.')
    at, parts = len(MARK), []
    while not parts or parts[-1][0] != b'IEND':
        head = data[at:at + 8]
        size, kind = struct.unpack('>I4s', head) if len(head) == 8 else (0, b'')
        body, check = data[at + 8:at + 8 + size], data[at + 8 + size:at + 12 + size]
        if len(check) != 4 or struct.unpack('>I', check)[0] != zlib.crc32(kind + body):
            raise ValueError('This PNG file is damaged.')
        parts.append((kind, body))
        at += 12 + size
    if parts[0][0] != b'IHDR' or len(parts[0][1]) != 13:
        raise ValueError('This PNG file is damaged.')
    width, height, *kind = struct.unpack('>IIBBBBB', parts[0][1])
    if not (0 < width <= SIDE and 0 < height <= SIDE):
        raise ValueError(f'A logo can be {SIDE} pixels wide and high at most; this one is {width} x {height}.')
    if kind != [8, 6, 0, 0, 0]:
        raise ValueError('The logo has to be a PNG with transparency (RGBA, 8 bits, not interlaced).')
    rows, unpack = height * (width * 4 + 1), zlib.decompressobj()
    try:
        pixels = unpack.decompress(b''.join(body for name, body in parts if name == b'IDAT'), rows + 1)
    except zlib.error:
        pixels = b''
    if len(pixels) != rows or not unpack.eof or max(pixels[::width * 4 + 1]) > 4:
        raise ValueError('This PNG file is damaged.')
    chunk = lambda name, body: struct.pack('>I', len(body)) + name + body + struct.pack('>I', zlib.crc32(name + body))
    return MARK + chunk(b'IHDR', parts[0][1]) + chunk(b'IDAT', zlib.compress(pixels, 9)) + chunk(b'IEND', b'')


def number(picture):
    """what the game and the settings call this picture"""
    return hashlib.sha256(picture).hexdigest()[:16]


def texture(picture, stock):
    """the picture as a file of the game. stock: STOCK from the installed game"""
    first, count = struct.unpack_from('<II', stock, 8)
    for at in range(8 + first, 8 + first + 12 * count, 12):
        if stock[at:at + 4] == b'DATA':
            offset, size = struct.unpack_from('<II', stock, at + 4)
            start = at + 4 + offset
            break
    else:
        raise ValueError('the game stores its pictures in a new way')
    if size < 1024 + 40 or stock[start + 26] != 16 or not stock[start + size:].startswith(MARK):
        raise ValueError('the game stores its pictures in a new way')
    head = bytearray(stock[:start + size])
    head[start + 20:start + 24] = struct.pack('<HH', *struct.unpack_from('>II', picture, 16))
    head[-1024:] = bytes(1024)                                                  # a tiny copy of the game's own picture, to be shown until the real one is there
    return bytes(head) + picture


def found(folder):
    """the logos in a folder: [(number, name, picture)], and what is wrong with the other files there"""
    good, bad = [], []
    for path in sorted(Path(folder).glob('*.png'), key=lambda path: path.stem.lower()):
        try:
            picture = clean(path.read_bytes() if path.stat().st_size <= SIZE else MARK + bytes(SIZE))
        except (OSError, ValueError) as reason:
            bad.append(f'{path.name}: {reason}')
            continue
        if number(picture) not in [one[0] for one in good]:
            good.append((number(picture), called(path.stem), picture))
    return good[:MOST], bad + [f'{name}: only the first {MOST} logos are used.' for _, name, _ in good[MOST:]]


def called(text):
    """a name for a logo that is safe as a file name too"""
    name = ' '.join(re.sub(r'[^\w-]+', ' ', text).split())[:40].strip() or 'logo'
    return f'logo {name}' if re.fullmatch('(?i)con|prn|aux|nul|(com|lpt).', name) else name     # Windows keeps these for devices


class Folder:
    """the folder as the dock page uses it. The game knows the logos that were there when it started"""
    def __init__(self, path):
        self.path, self.pictures, self.one = path and Path(path), {}, threading.Lock()

    def list(self):
        good = found(self.path)[0] if self.path else []
        self.pictures = {number: picture for number, _, picture in good}
        return [[number, name] for number, name, _ in good]

    def picture(self, number):
        if number not in self.pictures:
            self.list()
        return self.pictures.get(number)

    def add(self, name, data):
        """ValueError: a sentence that says why it is not possible"""
        picture, name = clean(data), called(name)
        with self.one:                                                          # two at the same time would both take the last place
            self.keep(picture, name)

    def keep(self, picture, name):
        there = self.list()
        if number(picture) in self.pictures:
            return
        if not self.path or len(there) >= MOST:
            raise ValueError(f'There is room for {MOST} logos.' if self.path else 'There is no folder for logos.')
        self.path.mkdir(exist_ok=True)
        for free in (name, *(f'{name} {i}' for i in range(2, 100))):
            try:
                with open(self.path / f'{free}.png', 'xb') as file:             # x: never over a file that is there
                    file.write(picture)
                return
            except FileExistsError:
                continue
        raise ValueError(f'There are too many logos with the name {name}.')
