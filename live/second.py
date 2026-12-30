"""Multiwatch Live, for every PC with a second game:

    "Multiwatch Seat.bat"                          asks for the address and the code that the main PC shows, and remembers them
    "Multiwatch Seat.bat" 192.168.1.20 K7QF-9XMP-2RTD

Starts Deadlock with VAC, takes a spectator slot as soon as you have joined the match, watches the player that the main PC asks for, and sends
the picture there.
"""
import os
import secrets
import sys
import threading
import time

import browser
import game
import link
import picture
import wire
from game import play


class Link:
    """between the main PC, the game in this folder and the page that sends its picture"""

    def __init__(self, folder, window, address, code, name, key, port=wire.PORT):
        """window(): the game's window"""
        self.window = window
        self.second, self.to = link.Second(folder), (address, code, name, key, port)
        self.orders, self.changed, self.over, self.error, self.lifted = {}, threading.Condition(), False, None, None
        self.telling, self.lock = wire.Call(*self.to), threading.Lock()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        call = wire.Call(*self.to)
        while not self.over:
            try:
                orders, self.error = call.ask('/hear', version=self.orders.get('version')), None
            except (OSError, wire.Refused) as e:
                orders, self.error = {}, e
                time.sleep(1)
            with self.changed:
                self.orders = orders
                self.changed.notify_all()

    def tell(self, **news):
        with self.lock:
            self.telling.ask('/say', **news)

    def ready(self, _):
        """the page is about to capture the game. A browser takes the first window with the title, so for this moment the game is above all others"""
        window = self.window()
        if not window or not picture.area(window):                              # no window yet, or minimized
            return {'ready': False}
        if not self.lifted:
            self.lifted, timer = picture.lift(window), threading.Timer(10, self.lower)
            timer.daemon = True
            timer.start()                                                       # in case the browser waits for a click
        return {'ready': True}

    def lower(self):
        back, self.lifted = self.lifted, None
        if back:
            back()

    def need(self, data):
        """the page: is there a wish for a new connection? Never sends another window than the game's"""
        self.lower()
        if f':{self.window()}:' not in f':{data.get("source")}':
            return {'wrong': 'This was not the game. Close other windows with "Deadlock" in their title.'}
        with self.changed:
            self.changed.wait_for(lambda: self.orders.get('need', 0) not in (0, data.get('number')), wire.WAIT)
            return {'need': self.orders.get('need', 0)}

    def offer(self, data):
        """the page: how to reach it; the reply is how to reach the main PC's page"""
        self.tell(offer={'number': data.get('number'), 'sdp': data.get('sdp')})
        fits = lambda: (self.orders.get('answer') or {}).get('number') == data.get('number')
        with self.changed:
            self.changed.wait_for(fits, wire.WAIT)
            return {'answer': self.orders['answer']['sdp'] if fits() else None}

    def run(self, going, say=print):
        """until going() is false"""
        last, told, state = None, 0, None
        while going():
            now = self.second.reports.read()
            self.second.watch(self.orders.get('watch', 0))
            news = {**{k: int(now.get(k, 0)) for k in ('seat', 'shows', 'of')}, 'who': now.get('who', [])}
            if news != last or time.monotonic() - told > 1:
                try:
                    self.tell(**news)
                    last = news
                except (OSError, wire.Refused):                                 # listen() reports it
                    pass
                told = time.monotonic()
            text = f'Not connected: {self.error}' if self.error else 'Connected to the main PC. ' + (
                'In the spectator slot.' if news['seat'] else 'Join the match now; the free spectator slot is taken by itself.')
            if text != state:
                say(text)
                state = text
            time.sleep(0.03)
        self.over = True


def main(args):
    if args and args[0] in ('-h', '--help', '/?', 'help'):
        return print(__doc__)
    settings, kept = game.settings(), game.kept()
    address, code = (args + ['', ''])[:2] if args else (kept.get('address', ''), kept.get('seat_code', ''))
    key = kept.get('seat_id') or secrets.token_hex(8)                           # two PCs may have the same name
    if not (address and code) and sys.stdin.isatty():
        print('Start "Multiwatch Live.bat" on the main PC. It shows an address and a code.')
        address, code = input('Address: ').strip(), input('Code: ').strip()
    if not address or len(wire.plain(code)) != 12:
        raise play.Problem('The address or the code of the main PC is missing: "Multiwatch Seat.bat" 192.168.1.20 K7QF-9XMP-2RTD')
    if not browser.program():
        raise play.Problem('Microsoft Edge or Google Chrome is needed to send the picture.')
    folder = game.prepare(settings, 'seat')
    link.order(folder, 0)
    running = []
    seat = Link(folder, lambda: running and picture.window(running[0].pid), address, code,
                'this PC' if address == '127.0.0.1' else os.environ.get('COMPUTERNAME', 'seat'), key)
    page = browser.Page('send', 'Multiwatch sends this picture', 'Waiting for the game ...', (900, 600),
                        {'ready': seat.ready, 'need': seat.need, 'offer': seat.offer}, capture='Deadlock')
    try:
        running.append(game.start(settings, folder, 'seat'))                    # after the page, because a new window takes the keyboard
        game.keep(address=address, seat_code=code, seat_id=key)
        seat.run(lambda: running[0].poll() is None)
    except KeyboardInterrupt:
        pass
    finally:
        seat.over = True
        page.close()


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except play.Problem as e:
        raise SystemExit(f'\n{e}')
