"""The link between the games of Multiwatch Live: reads what their add-ons write to console.log, lays the live picture of every second game over
its window in the main game, and tells the second games whom to watch. It never touches the games themselves: it reads their log files, writes a
config file that they run on their own, and lets Windows draw the pictures (see picture.py).
"""
import json
import os
import re
import time
from pathlib import Path

LOG, ORDER = 'citadel/console.log', 'citadel/cfg/multiwatch_order.cfg'
SILENT = 3                                                                      # seconds without a line: the match, or the game, is over
LINE = re.compile(rb'\d\d/\d\d \d\d:\d\d:\d\d \[PanoramaScript\] \[mwl\] (\{.*\})\s*')   # only a script's line starts like this; a chat message or a name does not
AGAIN = 1                                                                       # seconds until an order is repeated that had no effect


class Reports:
    """the newest line that an add-on wrote to its game's console.log"""

    def __init__(self, folder):
        self.path, self.at, self.rest, self.last, self.heard = Path(folder) / LOG, None, b'', {}, 0
        self.pieces, self.kept = [], ''                                         # kept: the choices for the next start, complete

    def read(self):
        """the last report; {} if there is none, or none any more"""
        try:
            size = self.path.stat().st_size
            if self.at is None or size < self.at:                               # first look, or a new log: what is old doesn't count
                self.at, self.rest = (max(0, size - 65536) if self.at is None else 0), b''
            if size > self.at:
                with open(self.path, 'rb') as f:
                    f.seek(self.at)
                    data = self.rest + f.read(1 << 20)
                self.at += len(data) - len(self.rest)
                *lines, self.rest = data.split(b'\n')
                for line in lines:
                    self.take(line)
        except OSError:
            pass
        return self.last if time.monotonic() - self.heard < SILENT else {}

    def take(self, line):
        found = LINE.fullmatch(line)
        if found:
            try:
                news = json.loads(found[1])
            except ValueError:
                return                                                          # a line that another one was written into
            if 'keep' not in news:
                self.last, self.heard = news, time.monotonic()
                return
            try:
                n, of, piece = news['keep']
                self.pieces = [*(self.pieces if n > 1 else []), str(piece)]
            except (TypeError, ValueError):
                return
            if n == of == len(self.pieces):
                self.kept = ''.join(self.pieces)


def places(report, area):
    """[(player, x, y, w, h, visible)] on the desktop, from the main game's report and the place of its window"""
    left, top, wide, high = area
    try:
        across, down = report['size']
        fx, fy = wide / across, high / down
        return [(n, left + round(x * fx), top + round(y * fy), round(w * fx), round(h * fy), bool(seen)) for n, x, y, w, h, seen in report['main']]
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return []                                                               # nothing reported yet, or a line that is not ours


def order(folder, player):
    """what the second game does next: watch this player, or nothing. False if the file could not be changed"""
    path = Path(folder) / ORDER
    new = path.with_suffix('.new')
    path.parent.mkdir(parents=True, exist_ok=True)
    new.write_text(f'citadel_spectate_topbar_player {int(player)}\n' if player else '// nothing to do\n', encoding='ascii')
    for _ in range(20):
        try:
            os.replace(new, path)
            return True
        except PermissionError:                                                 # the game is reading it
            time.sleep(0.005)
    return False


class Second:
    """one second game: its folder, whom it shows, whom it should show"""

    def __init__(self, folder):
        self.folder, self.reports, self.asked, self.since = Path(folder), Reports(folder), 0, 0

    def watch(self, player):
        """returns True once the game shows this player"""
        now = self.reports.read()
        able = bool(now.get('seat')) and 1 <= player <= now.get('of', 0)
        there = able and now['shows'] == player
        if self.asked and (there or not able):                                  # done, or not wanted any more
            if order(self.folder, 0):
                self.asked = 0
        elif able and not there and (self.asked != player or time.monotonic() - self.since > AGAIN):
            if order(self.folder, player):
                self.asked, self.since = player, time.monotonic()
        return there
