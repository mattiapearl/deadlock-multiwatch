"""Multiwatch dock: a web page with buttons for the extra views, for OBS (custom browser dock), a second screen or a tablet.

  python dock.py --pid 1234                      for the game with this process id; the page is http://127.0.0.1:8790/
  python dock.py --pid 1234 --port 8800          on another port
  python dock.py --pid 1234 --password secret    other devices may use it too; they open http://<this computer>:8790/?key=secret once
                                                 (nothing is encrypted on the way: only for your own network)
  python dock.py --pid 1234 --game "D:/…/game"   takes the pictures from the Deadlock in this folder (art.py). Without them the page shows words

Every button is also an address of its own, for a Stream Deck and the like: http://127.0.0.1:8790/do/setup/2. The dock ends with the game.
Pictures that are added on the page as team logos go into the folder logos/ (tools/logos.py); the game has them after its next start.

It talks to the game (native/multiwatch.c) through a piece of shared memory. The game writes down what is on the screen; the dock writes one order
at a time, up to four plain words (names as hexadecimal digits). Nothing else gets from here to the game."""
import argparse, base64, ctypes, hashlib, hmac, http.server, io, json, mmap, os, re, select, socket, socketserver, sys, threading, time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / 'tools'))
import art, logos

here = Path(__file__).resolve().parent
MEMORY, SIZE = r'Local\DeadlockMultiwatch', 32768
BEAT, ORDERS, TAKEN, STATES, LENGTH, PORT, OTHERS, CLAIMED, REFUSED, GIVEN_UP = range(1, 11)     # 32-bit numbers at the start of the memory (0 is the game's mark)
ORDER, STATE = 64, 4096                                                         # the two texts begin here
OWN, ALL = '127.0.0.1', '0.0.0.0'                                               # addresses to answer on: for this computer only, for other devices too
LATE = 1.5                                                                      # seconds: without a beat for so long the game shows no match; an order must be taken by then
# what an order looks like: up to four words, or a longer third one: the name of a team, scene or camera (UTF-8 in hexadecimal digits) or the number of a logo
ORDER_PATH = re.compile('/do((?:/[a-z0-9]{1,14}){1,4}|/(?:(?:team|logo)/[12]|(?:setupname|cameraname)/[0-9]{1,2})/[0-9a-f]{15,192})')
SENT = 5                                                                        # seconds in which a client has to send its whole request
NO_MATCH, REFUSAL = (503, 'The game shows no match at the moment.'), (409, 'That is not possible at the moment.')
SLOW = 504, 'The game has not answered yet. It may still do this.'


class Game:
    """the game, as seen through the shared memory"""
    def __init__(self, memory):
        self.memory = mmap.mmap(-1, SIZE, tagname=memory)
        self.numbers = memoryview(self.memory)[:44].cast('I')                   # reads and writes a number in one piece
        self.row, self.lock = threading.Lock(), threading.Lock()                # row: for orders; lock: for what is remembered here
        self.beat, self.moves, self.since, self.looked = 0, None, 0, float('-inf')
        self.number, self.state = 0, 'null'

    def live(self, patience=0):
        """does the game show a match? If nobody has looked for a while, that takes until its next beat to know: at most `patience` seconds"""
        end = time.monotonic() + patience
        while True:
            with self.lock:
                now, beat = time.monotonic(), self.numbers[BEAT]
                if now - self.looked > LATE:
                    self.beat, self.since, self.moves = beat, now, None         # not known yet
                elif beat != self.beat:
                    self.beat, self.since, self.moves = beat, now, True
                elif now - self.since > LATE:
                    self.moves = False
                self.looked, moves = now, self.moves
            if moves is not None or now >= end:
                return bool(moves)
            time.sleep(.005)

    def screen(self):
        """what is on the screen, as JSON: the last state that was complete, or null"""
        with self.lock:
            number = self.numbers[STATES]
            if number != self.number and number % 2 == 0:                       # odd: the game is writing
                text = self.memory[STATE:STATE + self.numbers[LENGTH]]
                if self.numbers[STATES] == number:                              # else the game has begun to write while we were reading
                    self.number = number
                    try:
                        state = json.loads(text.decode('utf-8', 'replace'))     # half a letter at the end of a cut name must not cost the whole state
                        if isinstance(state, dict):
                            self.state = json.dumps(state, allow_nan=False)     # on one line, which the events need
                    except (ValueError, RecursionError):
                        pass
            return self.state

    def dealt_with(self, number, patience=LATE):
        """waits until the game has dealt with this order, but not for long"""
        end = time.monotonic() + patience
        while self.numbers[TAKEN] != number and time.monotonic() < end:
            self.live()
            time.sleep(.002)
        return self.numbers[TAKEN] == number

    def order(self, words):
        """gives the game an order; when it is not carried out: (status, reason)"""
        if not self.live(LATE):
            return NO_MATCH
        with self.row:
            if not self.live():                                                 # the game has stopped while others were waiting for it
                return NO_MATCH
            self.memory[ORDER:ORDER + len(words) + 1] = words.encode('ascii') + b'\0'
            number = self.numbers[ORDERS] = (self.numbers[ORDERS] + 1) % 2 ** 32
            taken = self.dealt_with(number)
            if not taken:
                self.numbers[GIVEN_UP] = number                                 # what is too late must not happen minutes later, in the next match
                time.sleep(.002)
                claimed = self.numbers[CLAIMED] == number                       # but the game was just about to do it, and nothing can stop that any more
                taken = claimed and self.dealt_with(number, 4)
            self.memory[ORDER] = 0
            if not taken:
                return SLOW if claimed else NO_MATCH
            if self.numbers[REFUSED] != number:
                return None
            said = (json.loads(self.screen()) or {}).get('said')                # the game has a reason for some of them
            return REFUSAL[0], said if said and isinstance(said, str) else REFUSAL[1]


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads, request_queue_size = True, 64

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)    # Windows would let two programs share a port
        super().server_bind()

    def verify_request(self, request, client):
        return threading.active_count() < (100 if client[0] == OWN else 60)     # nobody in the network can fill this computer or keep it from its own dock

    def handle_error(self, request, client):
        if not isinstance(sys.exc_info()[1], OSError):                          # a client that has gone away is nothing special
            super().handle_error(request, client)


class Request(io.RawIOBase):
    """what a client sends. One that takes its time, letter by letter, must not keep its place for long"""
    def __init__(self, connection):
        self.connection, self.end = connection, time.monotonic() + SENT

    def readable(self):
        return True

    def readinto(self, room):
        self.connection.settimeout(max(self.end - time.monotonic(), .001))
        return self.connection.recv_into(room)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout, disable_nagle_algorithm, cookie = 10, True, None                   # 10 seconds for a client that takes nothing; each has its own thread
    keep = 'no-store'                                                           # how long the browser may keep an answer

    def setup(self):
        super().setup()
        self.rfile.close()
        self.rfile = io.BufferedReader(Request(self.connection))

    def log_message(self, *args):
        pass

    def version_string(self):
        return 'Multiwatch'

    def end_headers(self):
        headers = {'Cache-Control': self.keep, 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                   'Cross-Origin-Resource-Policy': 'same-origin', 'Content-Security-Policy': self.server.policy}
        if self.cookie:
            headers['Set-Cookie'] = f'multiwatch={self.cookie}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict'
        for name, value in headers.items():
            self.send_header(name, value)
        super().end_headers()

    def answer(self, status, body, kind='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', kind if kind.startswith(('image/', 'font/')) else f'{kind}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, reason):
        self.answer(status, json.dumps({'ok': False, 'error': reason}).encode())

    def refusal(self, query):
        """why this request is refused: (status, reason), or None

        Every web page that is open in a browser on this computer can send requests to this address too. The browser marks them (Origin,
        Sec-Fetch-Site), or they come under a name that is not ours (a page can let its own name point to this computer). Only under
        127.0.0.1 and localhost do browsers always mark them, so only there does this computer need no password. Under its other names a page from
        another port of this computer gets our cookie along and no mark: for an order the cookie counts only together with our own Origin."""
        header, port, password = self.headers.get, self.server.server_address[1], self.server.password
        host, name = (header('Host') or '').lower(), socket.gethostname().lower()
        known = lambda *names: host in [f'{n}:{port}' for n in names] or port == 80 and host in names
        local = known('127.0.0.1', 'localhost', '[::1]')
        if not local and not (password and known(name, f'{name}.local', self.connection.getsockname()[0])):
            return 403, 'Open this page with the address or the name of this computer.'
        if header('Origin', f'http://{host}').lower() != f'http://{host}' or header('Sec-Fetch-Site', 'none') not in ('none', 'same-origin'):
            return 403, 'Other web pages must not use this address.'
        if header('Sec-Purpose'):
            return 403, 'This address is not for loading ahead.'                # a browser that guesses what you are about to open
        if password:
            secret = lambda text: hashlib.sha256(f'multiwatch {text}'.encode()).hexdigest()
            offers = [secret(unquote(key)) for key in re.findall('(?:^|&)key=([^&]*)', query)[:1]]      # one of each: a request is not to try many
            if header('Origin') or self.command == 'GET' and not self.path.startswith('/do/'):
                offers += re.findall('(?:^|; ?)multiwatch=([0-9a-f]+)', header('Cookie', ''))[:1]
            if any(hmac.compare_digest(offer, secret(password)) for offer in offers):
                self.cookie = secret(password)                                  # good for a year from now
            elif not (local and self.client_address[0].startswith('127.')):
                if offers:
                    with self.server.guesses:                                   # one wrong password after the other, not thousands in a second
                        time.sleep(.5)
                return 401, 'This page needs the password. Open it once with ?key= and the password at the end of the address.'

    def do_GET(self):
        path, _, query = self.path.partition('?')
        length = self.headers.get('Content-Length', '')
        body = b''
        if re.fullmatch('[0-9]{1,7}', length) and int(length) <= logos.SIZE:
            body = self.rfile.read(int(length))                                 # only a picture needs it, but left unread it could cost the client our answer
        self.connection.settimeout(self.timeout)
        game, refusal, order = self.server.game, self.refusal(query), ORDER_PATH.fullmatch(path)
        if refusal and path == '/':
            self.answer(refusal[0], refusal[1].encode(), 'text/plain')
        elif refusal:
            self.fail(*refusal)
        elif path == '/':
            self.answer(200, self.server.page, 'text/html')
        elif path == '/state':
            self.answer(200, self.message(game.live(LATE), game.screen()))
        elif path == '/events':
            self.events(game)
        elif order:
            failure = game.order(order[1][1:].replace('/', ' '))
            self.fail(*failure) if failure else self.answer(200, b'{"ok":true}')
        elif path.startswith('/do/'):
            self.fail(400, 'An order is one to four words of small letters and digits.')
        elif path.startswith('/logos/'):
            self.logo(path[7:], body)
        elif path.startswith('/art/'):
            found = self.server.art.get(path[5:])
            if found:
                self.keep = 'private, max-age=86400'                            # a day: the pictures only change with an update of the game
                self.answer(200, found[1], found[0])
            else:
                self.fail(404, 'The game has no such picture.')
        else:
            self.fail(404, 'There is nothing here.')
    do_POST = do_GET

    def logo(self, name, picture):
        """answers a request for /logos/<name>; name: the number of a logo, for a new one its name in hexadecimal digits (UTF-8), for the list nothing"""
        folder = self.server.logos
        if self.command == 'POST':
            try:
                folder.add(bytes.fromhex(name).decode('utf-8'), picture)
            except (ValueError, OSError) as problem:
                return self.fail(400, 'The picture could not be saved.' if isinstance(problem, (OSError, UnicodeError)) else str(problem))
            self.answer(200, b'{"ok":true}')
        elif not name:
            self.answer(200, json.dumps({'logos': folder.list()}).encode())
        elif folder.picture(name):
            self.keep = 'private, max-age=86400'
            self.answer(200, folder.picture(name), 'image/png')
        else:
            self.fail(404, 'There is no such logo.')

    def message(self, live, state):
        return f'{{"live":{json.dumps(live)},"state":{state}}}'.encode()

    def events(self, game):
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        last, told, now = None, 0, (game.live(.2), game.screen())
        while self.server.open:
            if now != last:
                self.wfile.write(b'data: ' + self.message(*now) + b'\n\n')
                last, told = now, time.monotonic()
            elif time.monotonic() - told > 10:
                self.wfile.write(b': still here\n\n')
                told = time.monotonic()
            if select.select([self.connection], [], [], .04)[0]:                # a pause; there is only something to read when the page was closed
                break
            now = game.live(), game.screen()


def policy(page):
    """what the browser lets the page do: run its own script and style, and talk to this server"""
    own = [' '.join(f"'sha256-{base64.b64encode(hashlib.sha256(text).digest()).decode()}'" for text in re.findall(f'<{tag}>(.*?)</{tag}>'.encode(), page, re.S))
           for tag in ('script', 'style')]
    return (f"default-src 'none'; script-src {own[0]}; style-src {own[1]}; img-src 'self'; font-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def serve(pid, port=8790, password='', memory=MEMORY, game='', folder=None):
    """answers until the process `pid` has ended. Returns the exit code: 0, 1 = there is no such process, 3 = the port is taken"""
    k = ctypes.WinDLL('kernel32')
    k.OpenProcess.argtypes, k.OpenProcess.restype = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), wintypes.HANDLE
    k.WaitForSingleObject.argtypes = wintypes.HANDLE, wintypes.DWORD
    process = k.OpenProcess(0x100000, False, pid)                               # only the right to wait for it
    if not process:
        print(f'There is no process {pid}.', file=sys.stderr)
        return 1
    page = (here / 'dock.html').read_bytes().replace(b'\r\n', b'\n')            # browsers check the script as if it had these line ends
    try:
        server = Server((ALL if password else OWN, port), Handler)
    except (OSError, OverflowError):
        print(f'Port {port} is taken by another program.', file=sys.stderr)
        return 3
    server.game, server.page, server.policy, server.password, server.guesses, server.open = Game(memory), page, policy(page), password, threading.Lock(), True
    server.art, server.logos, numbers = art.Art(game), logos.Folder(folder), server.game.numbers
    numbers[OTHERS], numbers[PORT] = bool(password), server.server_address[1]
    threading.Thread(target=server.serve_forever, args=[.1], daemon=True).start()     # .1: how soon it notices the end
    print(f'http://{OWN}:{server.server_address[1]}/', flush=True)              # play.py waits for this
    try:
        while k.WaitForSingleObject(process, 500) == 0x102:                     # still running; in short steps, so that Ctrl+C works
            pass
    except KeyboardInterrupt:
        pass
    finally:
        numbers[PORT] = numbers[OTHERS] = 0
        server.open = False
        server.shutdown()
        server.server_close()
    return 0


def main(args):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pid', type=int, required=True, help='process id of the game')
    parser.add_argument('--port', type=int, default=8790, help='default: 8790')
    parser.add_argument('--password', default=os.environ.get('MULTIWATCH_DOCK_PASSWORD', ''),
                        help='lets other devices use the dock. Every program can read command lines; MULTIWATCH_DOCK_PASSWORD in the environment does the same')
    parser.add_argument('--game', default='', help='folder of the installed Deadlock, for its pictures: …/Deadlock/game')
    parser.add_argument('--logos', default='', help='folder for the logos of teams that are added on the page')
    parser.add_argument('--memory', default=MEMORY, help=argparse.SUPPRESS)     # for tests beside a running game
    a = parser.parse_args(args)
    return serve(a.pid, a.port, a.password, a.memory, a.game, a.logos)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
