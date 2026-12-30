"""The logos of the teams: which files are taken, and what the game gets. Needs no game; the header of the game's own picture is made here."""
import struct, sys, threading, time, zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'dock')]
import art, logos


def chunk(name, body): return struct.pack('>I', len(body)) + name + body + struct.pack('>I', zlib.crc32(name + body))


def png(width=3, height=2, kind=(8, 6, 0, 0, 0), rows=None, extra=b'', red=200):
    data = (b'\0' + bytes([red, 10, 20, 255]) * width) * height if rows is None else rows
    return logos.MARK + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, *kind)) + extra + chunk(b'IDAT', zlib.compress(data)) + chunk(b'IEND', b'')


def stock():
    """a picture of the game: its header, the small versions of the picture and the PNG file"""
    body = bytes([1, 0, 0x88, 0]) + bytes(16) + struct.pack('<HHHBB', 846, 58, 1, 16, 1) + bytes(1076 - 28 - 1024) + b'\xAA' * 1024
    return struct.pack('<IHHII', 0, 12, 1, 8, 1) + struct.pack('<4sII', b'DATA', 8, len(body)) + body + png(846, 58)


PLAIN = logos.clean(png())


def test_a_good_logo_is_taken():
    assert PLAIN.startswith(logos.MARK) and struct.unpack_from('>II', PLAIN, 16) == (3, 2)


@pytest.mark.parametrize('data', [png(extra=chunk(b'tEXt', b'Author\0Somebody')), png(extra=chunk(b'tIME', bytes(7))), png() + b'MZ something else'], ids=['a comment', 'a date', 'something behind the picture'])
def test_only_the_picture_itself_is_kept(data):
    assert logos.clean(data) == PLAIN


def test_the_number_is_that_of_the_picture():
    assert len(logos.number(PLAIN)) == 16 and logos.number(PLAIN) != logos.number(logos.clean(png(red=1)))


@pytest.mark.parametrize('data', [pytest.param(data, id=what) for what, data in {
    'another kind of file': b'GIF89a' + bytes(40), 'nothing': b'', 'only the mark': logos.MARK, 'cut off': png()[:-9], 'a changed byte': png()[:45] + b'\x7f' + png()[46:],
    'without transparency': png(kind=(8, 2, 0, 0, 0)), '16 bits': png(kind=(16, 6, 0, 0, 0)), 'interlaced': png(kind=(8, 6, 0, 0, 1)), 'no size': png(width=0),
    'too wide': png(width=logos.SIDE + 1), 'enormous on paper': png(width=2 ** 31, height=1, rows=b''), 'too few rows': png(rows=bytes(13)), 'too many rows': png(rows=bytes(13 * 9)),
    'an unknown filter': png(rows=b'\x09' + bytes(25)), 'too large a file': logos.MARK + bytes(logos.SIZE)}.items()])
def test_what_the_game_could_not_show_is_refused_with_the_reason(data):
    with pytest.raises(ValueError, match=r'\.$'):
        logos.clean(data)


def test_the_file_for_the_game():
    file = logos.texture(PLAIN, stock())
    start, end = art.content(file)
    assert art.picture(file) == ('image/png', PLAIN)
    assert struct.unpack_from('<HHHB', file, start + 20) == (3, 2, 1, 16)
    assert b'\xAA' not in file[start:end] and file[end:] == PLAIN, 'something of the other picture is left'


@pytest.mark.parametrize('data', [stock()[:54] + b'\x1c' + stock()[55:], struct.pack('<IHHII', 0, 12, 1, 8, 0)], ids=['another format', 'no content'])
def test_a_changed_game_is_noticed(data):
    with pytest.raises(ValueError, match='new way'):
        logos.texture(PLAIN, data)


def test_every_picture_of_the_folder_once_and_what_is_wrong_with_the_others(tmp_path):
    for name, data in {'b team.png': png(4, 4), 'A&B (x).png': png(), 'copy.png': png(), 'broken.png': b'no', 'notes.txt': b'x'}.items():
        (tmp_path / name).write_bytes(data)
    good, bad = logos.found(tmp_path)
    assert [name for _, name, _ in good] == ['A B x', 'b team'] and bad == ['broken.png: This is not a PNG file.']


def test_no_folder_no_logos(tmp_path):
    assert logos.found(tmp_path / 'none') == ([], [])


@pytest.mark.parametrize('text, name', [('../../x', 'x'), ('C:\\y', 'C y'), ('', 'logo'), ('...', 'logo'), ('Ä 1_-', 'Ä 1_-'), ('a' * 99, 'a' * 40), ('NUL', 'logo NUL'), ('com1', 'logo com1'), ('Com', 'Com')])
def test_a_name_can_always_be_a_file_name(text, name):
    assert logos.called(text) == name


def test_a_logo_never_takes_the_place_of_another_file(tmp_path):
    folder = logos.Folder(tmp_path / 'logos')
    for red in (1, 2, 1):                       # the third is there already
        folder.add('../Rats', png(red=red))
    assert [name for _, name in folder.list()] == ['Rats', 'Rats 2'] and [path.name for path in tmp_path.rglob('*')] == ['logos', 'Rats 2.png', 'Rats.png']
    assert [folder.picture(number) for number, _ in folder.list()] == [logos.clean(png(red=1)), logos.clean(png(red=2))]


def test_a_refused_logo_leaves_no_file(tmp_path):
    with pytest.raises(ValueError):
        logos.Folder(tmp_path / 'logos').add('Rats', b'no')
    assert not list(tmp_path.iterdir())


def test_the_folder_gives_out_nothing_but_logos(tmp_path):
    (tmp_path / 'secret.txt').write_text('x')
    assert logos.Folder(tmp_path).picture('../secret') is None and logos.Folder(None).list() == []


def test_there_is_an_end_to_the_logos(tmp_path, monkeypatch):
    monkeypatch.setattr(logos, 'MOST', 2)
    folder = logos.Folder(tmp_path)
    for red in (1, 2):
        folder.add('Rats', png(red=red))
    with pytest.raises(ValueError, match='room for 2'):
        folder.add('Rats', png(red=3))
    with pytest.raises(ValueError, match='no folder'):
        logos.Folder(None).add('Rats', png())


def test_two_logos_at_the_same_time_do_not_both_take_the_last_place(tmp_path, monkeypatch):
    found, folder, refused = logos.found, logos.Folder(tmp_path), []

    def slow(path):
        there = found(path)
        time.sleep(.1)                                                          # the other one looks meanwhile
        return there

    def add(red):
        try:
            folder.add('Rats', png(red=red))
        except ValueError as error:
            refused.append(str(error))
    monkeypatch.setattr(logos, 'MOST', 1)
    monkeypatch.setattr(logos, 'found', slow)
    both = [threading.Thread(target=add, args=(red,)) for red in (1, 2)]
    for one in both:
        one.start()
    for one in both:
        one.join()
    assert len(list(tmp_path.iterdir())) == 1 and refused == ['There is room for 1 logos.']
