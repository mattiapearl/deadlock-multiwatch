"""Multiwatch games: one page that says who is watched on several computers at once. For servers with VAC, where the extra views must stay away.

  python games.py 192.168.1.21 192.168.1.22                  the page is http://127.0.0.1:8791/
  python games.py Left=192.168.1.21 Right=192.168.1.22       with names of your own

On each of these computers runs the Deadlock that Steam installed, unchanged, with a Steam account and a spectator slot of its own, and beside it seat.py,
which presses the keys. OBS puts their pictures together. The password is the one given to seat.py.

Every button is also an address of its own, for a Stream Deck and the like: http://127.0.0.1:8791/do/2/watch/7 shows player 7 on the second computer.
The players are counted as in the bar at the top of the game, 1 to 12 from the left. A click on the page takes the front from a Deadlock on the same
computer: open it on another one, or on a tablet (--password)."""
import argparse, json, os, re, sys, threading, time
from pathlib import Path

import art, seat
from dock import ALL, OWN, Handler, Server, policy

here = Path(__file__).resolve().parent
AGAIN = 1                                                                       # seconds until the next look at a seat
WHY = {'on': '', 'off': 'No answer. Does seat.py run there?', 'away': 'Deadlock is not in front there.', 'locked': 'The password there is another one.',
       'what': 'seat.py there is of another version.'}                          # what seat.ask can say


class Game:
    """an unchanged Deadlock on some computer, and the seat.py beside it"""
    def __init__(self, name, place, password):
        self.name, self.place, self.password = name, place, password
        self.state, self.player = 'off', 0                                      # player: the last one chosen here

    def keep(self):
        """knows how it is there for as long as this program runs"""
        while True:
            self.tell('hello')
            time.sleep(AGAIN)

    def tell(self, order):
        answer = self.state = seat.ask(self.place, self.password, order)
        if answer == 'off':
            self.player = 0
        return answer


class Games:
    """what the page (dock.Handler) asks for: is anything there, what is on the screen, do this"""
    def __init__(self, games, pictures):
        self.games, self.pictures = games, pictures

    def live(self, patience=0):
        return any(game.state != 'off' for game in self.games)

    def screen(self):
        return json.dumps({'art': self.pictures, 'games': [{'name': g.name, 'state': g.state, 'why': WHY[g.state], 'player': g.player} for g in self.games]})

    def order(self, words):
        """does it. Returns None, or why not: (status, reason)"""
        found = re.fullmatch('([1-9]) (watch ([1-9]|1[0-2])|previous|next|camera)', words)
        if not found or int(found[1]) > len(self.games):
            return 400, 'There is no such order.'
        game = self.games[int(found[1]) - 1]
        answer = game.tell(found[2])
        if answer != 'on':
            return 409, f'{game.name}: {WHY[answer]}'
        if found[2] != 'camera':
            game.player = int(found[3] or 0)                                    # after next and previous nobody here knows who it is
        return None


def address(text):
    """'Left=192.168.1.21' -> ('Left', ('192.168.1.21', 29001)). The name can be missing, and a port can follow: 192.168.1.21:29002"""
    found = re.fullmatch(r'(?:(.*)=)?([\w.-]+)(?::([0-9]{1,5}))?', text)
    if not found or not 0 < int(found[3] or seat.PORT) < 65536:
        raise argparse.ArgumentTypeError(f'{text}: an address looks like 192.168.1.21')
    return (found[1] or '').strip(), (found[2], int(found[3] or seat.PORT))


def installed(game):
    """where the pictures come from. A computer without Deadlock shows plain numbers"""
    try:
        return game or str(seat.play.find_game({}))
    except seat.play.Problem:
        return ''


def start(places, port=8791, password='', games_password='', game=''):
    """the running server. Raises OSError if the port is taken"""
    page = (here / 'games.html').read_bytes().replace(b'\r\n', b'\n')           # browsers check the script as if it had these line ends
    server = Server((ALL if password else OWN, port), Handler)
    games = [Game(name or f'Game {number}', place, games_password) for number, (name, place) in enumerate(places, 1)]
    server.art = art.Art(game)
    server.game, server.page, server.policy = Games(games, bool(server.art.get('part/coin'))), page, policy(page)
    server.password, server.guesses, server.open = password, threading.Lock(), True
    for each in games:
        threading.Thread(target=each.keep, daemon=True).start()
    return server


def main(args):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('games', type=address, nargs='+', metavar='[name=]address', help='the computers with seat.py, up to nine')
    parser.add_argument('--port', type=int, default=8791, help='default: 8791')
    parser.add_argument('--password', default=os.environ.get('MULTIWATCH_DOCK_PASSWORD', ''), help='lets other devices open the page, as in dock.py')
    parser.add_argument('--game', default='', help='only if it is not found: folder of the installed Deadlock, …/Deadlock/game')
    a = parser.parse_args(args)
    if len(a.games) > 9:
        parser.error('nine games are the most')
    password = seat.given_password()
    try:
        server = start(a.games, a.port, a.password, password, installed(a.game))
    except (OSError, OverflowError):
        print(f'Port {a.port} is taken by another program.', file=sys.stderr)
        return 3
    print(f'http://{OWN}:{server.server_address[1]}/', flush=True)
    try:
        server.serve_forever(.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.open = False
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
