"""Multiwatch seat: runs on an observer's computer beside the Deadlock that Steam installed, unchanged and in a spectator slot. When the page of games.py
asks for a player, it presses the key for that. This is how it works on servers with VAC, where the extra views must stay away.

  python seat.py                                                 or a double-click on this file

It puts a list of keys into Deadlock's cfg folder. Steam has to hand it to the game: Deadlock, Properties, Launch Options:
  +exec multiwatch_observer
From then on F13 to F24 show player 1 to 12, counted as in the bar at the top of the game, Page Up the previous player, Page Down the next, Home the next
kind of camera. A Stream Deck can send these keys itself; then this program isn't needed any more.

The password is the same on all computers: typed at the start, or from the environment variable MULTIWATCH_GAMES_PASSWORD. Without one, only this computer
can ask. It never goes over the line, but the orders can be read there: only for your own network.

Only the keys in KEYS are ever pressed, and only while Deadlock is the window in front. Nothing here reads or changes the game."""
import argparse, ctypes, functools, getpass, hashlib, hmac, os, secrets, socket, socketserver, sys, threading, time
from ctypes import wintypes
from pathlib import Path

from dock import ALL, OWN, Server

sys.path.append(str(Path(__file__).resolve().parent.parent))
import play

PORT = 29001
NAME = 'multiwatch_observer'
PAUSE = 1                                                                       # seconds in which nothing counts after a wrong password
WAIT = 3                                                                        # seconds for all of one order
# order: name of the key, what the game does with it, its number in Windows, its number on the keyboard, 1 for keys that keyboards got later
KEYS = {
    **{f'watch {n}': (f'F{n + 12}', f'citadel_spectate_topbar_player {n}', 0x7B + n, 0x63 + n if n < 12 else 0x76, 0) for n in range(1, 13)},
    'previous': ('PGUP', 'spec_prev', 0x21, 0x49, 1),
    'next': ('PGDN', 'spec_next', 0x22, 0x51, 1),
    'camera': ('HOME', 'spec_mode', 0x24, 0x47, 1),
}
LIST = '// written by Multiwatch (dock/seat.py)\n' + ''.join(f'bind {key} "{command}"\n' for key, command, *_ in KEYS.values())
user, kernel = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32')
user.GetForegroundWindow.restype = kernel.OpenProcess.restype = kernel.GetStdHandle.restype = wintypes.HANDLE
user.GetWindowThreadProcessId.argtypes = wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
kernel.QueryFullProcessImageNameW.argtypes = wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
kernel.CloseHandle.argtypes = wintypes.HANDLE,
kernel.GetConsoleMode.argtypes = wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)


def front():
    """the program whose window gets the keys now"""
    process, name, size = wintypes.DWORD(), ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(process))
    handle = kernel.OpenProcess(0x1000, False, process.value)                   # allows no more than to ask for the name
    if handle:
        kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))
        kernel.CloseHandle(handle)
    return Path(name.value).name.lower()


def press(number, place, later):
    user.keybd_event(number, place, later, 0)
    time.sleep(.05)                                                             # the game looks once in every picture
    user.keybd_event(number, place, later | 2, 0)


@functools.lru_cache(8)
def key(password):
    """slow on purpose: who listens on the line can try passwords at home"""
    return hashlib.pbkdf2_hmac('sha256', password.encode(), b'multiwatch seat', 600_000)


def seal(password, once, order):
    """shows that the sender knows the password, for this order and this one time"""
    return hmac.new(key(password), f'{once} {order}'.encode(), hashlib.sha256).hexdigest()


def hear(line, end):
    """one short line of text, complete before the time `end`. A timeout alone would begin again with every byte"""
    said = b''
    while not said.endswith(b'\n'):
        line.settimeout(max(end - time.monotonic(), .001))
        more = line.recv(200 - len(said))
        if not more:
            raise OSError('no complete line')
        said += more
    return said.decode('ascii', 'replace').strip()


class Seat(socketserver.StreamRequestHandler):
    """one order: we say a number that never comes again, the page answers with the seal and the order, we say how it went"""
    def handle(self):
        end, once = time.monotonic() + WAIT, secrets.token_hex(16)
        self.wfile.write(f'{once}\n'.encode())
        proof, _, order = hear(self.connection, end).partition(' ')
        self.wfile.write(f'{self.obey(once, proof, order)}\n'.encode())

    def obey(self, once, proof, order):
        right = hmac.compare_digest(proof.encode(), seal(self.server.password, once, order).encode())
        sender, now = self.client_address[0], time.monotonic()
        with self.server.guesses:                                               # who guesses has to wait, and nobody else
            late = self.server.late = {who: end for who, end in self.server.late.items() if end > now}
            if not right:
                late[sender] = now + PAUSE
            if sender in late:
                return 'locked'
        if order != 'hello' and order not in KEYS:
            return 'what'
        with self.server.hand:
            if front() != 'deadlock.exe':
                return 'away'
            if order in KEYS:
                press(*KEYS[order][2:])
        return 'on'


def ask(place, password, order):
    """gives the seat at (host, port) an order; 'hello' presses nothing. Returns on, away (another window is in front there), locked (it has another
    password), what (it doesn't know the order) or off (no answer)"""
    try:
        with socket.create_connection(place, 2) as line:
            end = time.monotonic() + WAIT
            line.sendall(f'{seal(password, hear(line, end), order)} {order}\n'.encode())
            answer = hear(line, end)
            return answer if answer in ('on', 'away', 'locked', 'what') else 'off'
    except (OSError, ValueError):
        return 'off'


def console():
    """can somebody type here? Python's isatty says yes even when there is no input at all"""
    return bool(kernel.GetConsoleMode(kernel.GetStdHandle(-10), ctypes.byref(wintypes.DWORD())))


def given_password():
    password = os.environ.get('MULTIWATCH_GAMES_PASSWORD')
    if password is None and console():
        password = getpass.getpass('Password, the same on all computers (you will not see it; empty: only this computer): ')
    return password or ''


def address():
    """where the page finds this computer"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            line.connect(('192.0.2.1', 9))                                      # sends nothing: Windows only picks the network it would use
            return line.getsockname()[0]
    except OSError:                                                             # a network without a way out
        return ' or '.join(socket.gethostbyname_ex(socket.gethostname())[2])


def write_list(game=''):
    """puts the keys where Deadlock reads them. Returns the file"""
    file = play.find_game({'game': game}) / f'citadel/cfg/{NAME}.cfg'
    if not file.is_file() or file.read_bytes() != LIST.encode():
        file.write_bytes(LIST.encode())
    return file


def start(port=PORT, password=''):
    """the running server. Raises OSError if the port is taken"""
    server = Server((ALL if password else OWN, port), Seat)
    server.password, server.guesses, server.late, server.hand = password, threading.Lock(), {}, threading.Lock()
    return server


def main(args):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port', type=int, default=PORT, help=f'default: {PORT}')
    parser.add_argument('--game', default='', help='folder of the installed Deadlock, if it isn\'t found: …/Deadlock/game')
    a = parser.parse_args(args)
    try:
        print(f'Keys for Deadlock: {write_list(a.game)}\nOnce, in Steam: Deadlock > Properties > Launch Options:  +exec {NAME}\n')
        password = given_password()
        server = start(a.port, password)
    except (play.Problem, OSError, OverflowError) as problem:
        print(problem if isinstance(problem, (play.Problem, PermissionError)) else f'Port {a.port} is taken by another program.', file=sys.stderr)
        if console():
            input('Press Enter.')                                               # after a double-click the window would be gone at once
        return 3
    print(f'Ready for games.py at {address() if password else OWN}, port {server.server_address[1]}. Keep this window open and Deadlock in front.', flush=True)
    try:
        server.serve_forever(.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
