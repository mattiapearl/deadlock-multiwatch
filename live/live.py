"""Multiwatch Live, for the main PC: the extra views in a match on any server, also one with VAC.

    "Multiwatch Live.bat"

Starts Deadlock with VAC and the mod's interface. Every extra view is the live picture of another Deadlock that sits in a spectator slot of its
own ("Multiwatch Seat.bat", see second.py). Windows itself draws that picture over the frame in the main game; nothing is changed in either game.
"""
import contextlib
import ctypes
import sys
import threading
import time
from ctypes import wintypes

import browser
import game
import link
import picture
import wire
from game import play

SETTLE = 0.25                                                                   # seconds after a change of player until the old picture is gone for certain
user = ctypes.WinDLL('user32')
user.WindowFromPoint.restype = user.GetAncestor.restype = wintypes.HWND
user.WindowFromPoint.argtypes, user.GetAncestor.argtypes = (wintypes.POINT,), (wintypes.HWND, wintypes.UINT)


def share(wanted, had, seats):
    """{player: seat} for the players in the open windows. A seat keeps its player as long as possible, so that swapping two windows changes nothing"""
    result = {p: s for p, s in had.items() if p in wanted and s in seats}
    free = [s for s in seats if s not in result.values()]
    for player in wanted:                                                       # first the seats that need not change
        seat = next((s for s in free if shows(s) == player), None)
        if player not in result and seat:
            result[player] = seat
            free.remove(seat)
    for player in wanted:
        if player not in result and free:
            result[player] = free.pop(0)
    return result


def on_top(window, x, y, w, h):
    """is this part of the window visible? The pictures themselves do not count, the mouse and this question go through them"""
    points = [(x + w // 2, y + h // 2), (x + 8, y + 8), (x + w - 8, y + 8), (x + 8, y + h - 8), (x + w - 8, y + h - 8)]
    return all(user.GetAncestor(user.WindowFromPoint(wintypes.POINT(*p)), 2) == window for p in points)


class Received:
    """the pictures of all seats: the page that receives them side by side, and their places in the main game"""

    def __init__(self, wired):
        self.wired, self.state, self.pictures, self.since, self.moved, self.lock = wired, {}, {}, {}, 0, threading.Lock()
        size = [max(user.GetSystemMetrics(n), least) for n, least in ((0, 1920), (1, 1080))]            # all frames together are never larger than the screen
        below = user.GetSystemMetrics(77) + user.GetSystemMetrics(79)           # under the lowest monitor: never in the way, but still drawn
        self.page = browser.Page('view', 'Multiwatch receives here', 'No second game yet.', size, {
            'seats': lambda _: {'seats': len(self.seats())}, 'state': self.hear,
            'offer': lambda data: self.ask(data, lambda seat: seat.next_offer() if seat.here() else None),
            'answer': lambda data: self.ask(data, lambda seat: seat.want(answer={'number': data.get('number'), 'sdp': data.get('sdp')}))}, (0, below + 50))

    def seats(self):
        return list(self.wired.seats.values())

    def ask(self, data, what):
        seats, n = self.seats(), data.get('seat')
        return what(seats[n]) if isinstance(n, int) and 0 <= n < len(seats) else None

    def hear(self, state):
        places = [[c.get(k) for k in 'xywh'] for c in state['cells']]
        with self.lock:
            if state['at'] < self.state.get('at', 0):                           # overtaken by a newer one
                return
            if places != [[c.get(k) for k in 'xywh'] for c in self.state.get('cells', [])]:
                self.moved = time.monotonic()
            self.state = state

    def part(self, n):
        """where in the page's window the picture of seat n is (left, top, right, bottom; 0 to 1); None if there is none"""
        outer, state = picture.area(self.page.window), self.state
        cell = dict(enumerate(state.get('cells', []))).get(n)
        if not outer or not cell or not cell['live'] or cell['number'] != self.seats()[n].orders['need'] or time.monotonic() - self.moved < SETTLE:
            return None
        left, top = (outer[2] - state['w']) / 2, outer[3] - state['h']           # the title bar is part of the window
        return ((left + cell['x']) / outer[2], (top + cell['y']) / outer[3], (left + cell['x'] + cell['w']) / outer[2], (top + cell['y'] + cell['h']) / outer[3])

    def place(self, n, frame, main):
        """frame: (player, x, y, w, h, visible) or None. Only ever shows the player whose name is on the frame"""
        now, right = time.monotonic(), bool(frame) and shows(self.seats()[n]) == frame[0]
        if not right:
            self.since.pop(n, None)
        elif self.since.get(n, (0,))[0] != frame[0]:
            self.since[n] = frame[0], now
        part = self.part(n) if right and frame[5] and now - self.since[n][1] > SETTLE and on_top(main, *frame[1:5]) else None
        if part:
            if n not in self.pictures:
                self.pictures[n] = picture.Picture(self.page.window)
            self.pictures[n].show(*frame[1:5], part=part, over=main)
        elif n in self.pictures:
            self.pictures[n].hide()

    def close(self):
        for one in self.pictures.values():
            one.close()
        self.page.close()


def shows(seat):
    """the player whom this seat watches; 0 if none"""
    return seat.told.get('shows', 0) if seat.here() and seat.told.get('seat') else 0


def same_match(a, b):
    """the same players on the same cards? A card has two numbers, for the hero and for the name; one may differ (another language, hidden names)"""
    if not any(a) or not any(b):
        return True                                                             # not known, or not yet: nothing speaks against it
    for hero, name, other, another in zip(a[::2], a[1::2], b[::2], b[1::2]):
        known = [x == y for x, y in ((hero, other), (name, another)) if x and y]
        if known and not any(known):
            return False
    return len(a) == len(b)


GONE, LOBBY, OTHER, READY = 'disconnected', 'connected, not in the match yet', 'connected, but in another match', 'connected, in the spectator slot'


def state(seat, who):
    """who: the players in the main game; empty while it is in no match"""
    if not seat.here():
        return GONE
    if not seat.told.get('seat'):
        return LOBBY
    return READY if same_match(who, seat.told.get('who', [])) else OTHER


def run(folder, received, going, find, say=print):
    """until going() is false. find(): the main game's window"""
    reports, had, told = link.Reports(folder), {}, {}
    while going():
        picture.pump()
        main, now = find(), reports.read()
        if reports.kept:
            with contextlib.suppress(OSError):                                  # somebody reads the file: again in the next round
                (folder / play.WINDOWS).write_text(reports.kept, encoding='utf-8')
                reports.kept = ''
        area = picture.area(main) if main else None
        frames = [f for f in link.places(now, area) if f[0]] if area else []
        seats = received.seats()
        states = [state(s, now.get('who', [])) for s in seats]
        had = share([f[0] for f in frames], had, [s for s, how in zip(seats, states) if how == READY])
        for n, seat in enumerate(seats):
            player = next((p for p, s in had.items() if s is seat), 0)
            seat.want(watch=player)
            received.place(n, next((f for f in frames if f[0] == player), None), main)
            if told.get(seat, GONE) != states[n]:
                say(f'{"".join(c for c in seat.name if c.isprintable())}: {states[n]}')
                told[seat] = states[n]
        time.sleep(1 / 60)


def main(args):
    if args and args[0] in ('-h', '--help', '/?', 'help'):
        return print(__doc__)
    picture.exact_pixels()
    settings, code = game.settings(), game.kept().get('code')
    if not browser.program():
        raise play.Problem('Microsoft Edge or Google Chrome is needed to receive the pictures.')
    folder = game.prepare(settings, 'main')
    if not code or 'newcode' in args:
        code = wire.new_code()
        game.keep(code=code)
    try:
        wired = wire.Main(code)
    except OSError:
        raise play.Problem('Multiwatch Live is already running.')
    received = Received(wired)                                                  # before the game, because a new window takes the keyboard
    try:
        deadlock = game.start(settings, folder, 'main')
        print('\nFor every extra view start "Multiwatch Seat.bat" on another PC and enter there:\n')
        print(f'    Address: {" or ".join(play.addresses()) or "none, this PC is in no network"}\n    Code:    {code}\n')
        print('Then join the same match on every PC, each with its own Steam account and spectator slot. Leave this window open.\n')
        run(folder, received, lambda: deadlock.poll() is None, lambda: picture.window(deadlock.pid))
    except KeyboardInterrupt:
        pass
    finally:
        received.close()
        wired.close()


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except play.Problem as e:
        raise SystemExit(f'\n{e}')
