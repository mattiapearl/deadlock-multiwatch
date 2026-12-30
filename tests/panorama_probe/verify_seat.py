"""Check target identity and image variation in a modified-seat.js local run."""
from pathlib import Path
import re
import sys

from PIL import Image

# One-based portrait numbers in the driver. Each match has its own slot ordering.
SEQUENCE = {'A': (1, 7), 'B': (1, 8), 'C': (6, 8), 'D': (8, 8), 'E': (8, 7)}
SAMPLE = re.compile(r'sample ([A-E]) main=(\d+) inset=(\d+) shown=true eye=true free=0 rect=(\d+),(\d+),(\d+),(\d+)')


def targets(log):
    messages = [line.partition('[MW-Panorama] ')[2].strip() for line in log.splitlines() if '[MW-Panorama] ' in line]
    if not messages or messages[-1] != 'done' or any(m.startswith('Error') for m in messages):
        raise ValueError('Missing completion or diagnostic error')
    orders = [m.removeprefix('Start slots=') for m in messages if m.startswith('Start slots=')]
    if len(orders) != 1 or messages.count('Ready') != 1:
        raise ValueError('Expected exactly one spectator session')
    slots = list(map(int, orders[0].split(',')))
    if len(slots) < 8 or min(slots) < 1 or len(set(slots)) != len(slots):
        raise ValueError('Incomplete or ambiguous roster')
    records = [SAMPLE.fullmatch(m) for m in messages if m.startswith('sample ') and not m.startswith('sample AUTO ')]
    if [m[1] if m else None for m in records] != list(SEQUENCE):
        raise ValueError('Missing, hidden, or invalid monitor')
    result = {}
    for match in records:
        phase = match[1]
        main, inset, x, y, width, height = map(int, match.groups()[1:])
        if (main, inset) != tuple(slots[n - 1] for n in SEQUENCE[phase]):
            raise ValueError(f'{phase} target mismatch')
        result[phase] = (main, inset, x, y, width, height)
    return result


def verify(folder):
    samples = targets((folder / 'local.log').read_text('utf-8', errors='replace'))
    previous = None
    for phase, (main, inset, x, y, width, height) in samples.items():
        with Image.open(folder / f'{phase}.png') as frame:
            if min(width, height) < 1 or x + width > frame.width or y + height > frame.height:
                raise ValueError(f'{phase} monitor outside capture')
            # Exclude window controls and lower HUD. Motion alone cannot prove
            # the correct player was drawn. Check the actual pictures too.
            region = frame.crop((x + width // 4, y + height // 5, x + width * 3 // 4, y + height * 3 // 4))
            if region.getcolors(256) is not None or previous == region.tobytes():
                raise ValueError(f'{phase} empty or repeated inset')
            previous = region.tobytes()
            print(f'{phase} main {main}, inset {inset}, {width} x {height}')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
