"""The connection between the PCs of Multiwatch Live. The main PC listens, every seat (a PC with a second game) calls it.

Both sides know a code and sign every message with it, in both directions, so nobody else in the network can give orders or put another picture
into the main game. The messages are not secret: which player is wanted, and what the two browsers need to find each other. The pictures
themselves go directly from browser to browser (WebRTC, always encrypted).
"""
import hmac
import http.client
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 29170
WAIT = 5                                                                        # seconds a question stays open when there is nothing new
LARGEST = 1 << 17
FRESH = 3                                                                       # seconds until a report is too old; a seat sends at least one a second
LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'                                    # without I, O, 0 and 1


def new_code():
    """a code that can be read out: 12 letters, 60 bits"""
    return '-'.join(''.join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3))


def plain(code):
    return ''.join(c for c in code.upper() if c in LETTERS)


def sign(code, *parts):
    text = b''.join(len(p).to_bytes(4, 'big') + p for p in (p if isinstance(p, bytes) else str(p).encode() for p in parts))
    return hmac.new(plain(code).encode(), text, 'sha256').hexdigest()


class Refused(Exception):
    """the other side has another code, or something else answers there"""


class Seat:
    """what the main PC knows about one seat, and what it wants from it"""

    def __init__(self, name):
        self.name, self.heard, self.told = name, 0, {}
        self.changed, self.version = threading.Condition(), 0
        self.orders = {'watch': 0, 'need': 0, 'answer': None}
        self.offer = None

    def here(self):
        """does it still report what it shows? Only asking for orders does not count"""
        return time.monotonic() - self.heard < FRESH

    def want(self, **orders):
        with self.changed:
            if any(self.orders[k] != v for k, v in orders.items()):
                self.orders.update(orders)
                self.version += 1
                self.changed.notify_all()

    def hear(self, last):
        """the orders, as soon as they are newer than what the seat has"""
        with self.changed:
            self.changed.wait_for(lambda: self.version != last, WAIT)
            return {'version': self.version, **self.orders}

    def say(self, news):
        with self.changed:
            if 'seat' in news:
                who = news.get('who')
                self.told = {k: v for k, v in news.items() if k in ('seat', 'shows', 'of') and isinstance(v, int)}
                self.told['who'] = who if isinstance(who, list) and len(who) < 100 and all(isinstance(n, int) for n in who) else []
                self.heard = time.monotonic()
            offer = news.get('offer')
            if isinstance(offer, dict) and isinstance(offer.get('sdp'), str) and offer.get('number') == self.orders['need']:
                self.offer = offer
            self.changed.notify_all()
        return {}

    def next_offer(self):
        """asks the seat for a new picture connection; None if the seat does not answer in time"""
        with self.changed:
            self.offer = None
            self.orders.update(need=self.orders['need'] + 1, answer=None)
            self.version += 1
            self.changed.notify_all()
            self.changed.wait_for(lambda: self.offer, WAIT)
            return self.offer


class Main:
    """the main PC's side: seats[id] is there as soon as a seat has called with the right code"""

    def __init__(self, code, port=PORT, address='0.0.0.0', limit=5):
        self.code, self.limit, self.seats, self.lock, self.sessions = code, limit, {}, threading.Lock(), {}
        main = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version, timeout, server_version, sys_version = 'HTTP/1.1', 4 * WAIT, 'Multiwatch', ''

            def log_message(self, *_):
                pass

            def answer(self, status, data, signature=''):
                body = json.dumps(data).encode()
                self.send_response(status)
                for name, value in (('Content-Type', 'application/json'), ('Content-Length', len(body)), ('X-Sign', signature or sign(main.code, 'answer', self.path, body))):
                    self.send_header(name, str(value))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                """/hello: a new session, whose number has to be signed with every message, so that no old message can be sent again"""
                if self.path != '/hello':
                    return self.answer(404, {}, '-')
                with main.lock:
                    if len(main.sessions) > 200:                                # somebody without the code, or many starts
                        main.sessions = {s: v for s, v in main.sessions.items() if v[1]}
                    session = secrets.token_hex(16)
                    main.sessions[session] = [0, 0]                             # the last message's number; signed at least once
                self.answer(200, {'session': session}, '-')

            def do_POST(self):
                try:
                    size, count = int(self.headers.get('Content-Length', '')), int(self.headers.get('X-Count', ''))
                except ValueError:
                    return self.answer(400, {}, '-')
                if not 0 <= size <= LARGEST:
                    self.close_connection = True
                    return self.answer(413, {}, '-')
                body, session = self.rfile.read(size), self.headers.get('X-Session', '')
                right = hmac.compare_digest(self.headers.get('X-Sign', '').encode(), sign(main.code, session, count, self.path, body).encode())
                with main.lock:
                    known = main.sessions.get(session)
                    if not right or not known or count <= known[0]:
                        return self.answer(403, {}, '-')
                    known[:] = count, 1
                try:
                    news = json.loads(body)
                    name, key = str(news['name'])[:40], str(news['id'])[:40]
                except (ValueError, KeyError, TypeError):
                    return self.answer(400, {}, '-')
                with main.lock:
                    seat = main.seats.get(key)
                    if not seat:
                        seat, places = Seat(name), list(main.seats.items())
                        if len(places) < main.limit:
                            places.append((key, seat))
                        else:                                                   # in place of one that is gone; the others keep theirs, the receiving page counts them
                            gone = next((n for n, (_, s) in enumerate(places) if not s.here()), None)
                            if gone is None:
                                return self.answer(409, {}, '-')
                            places[gone] = key, seat
                        main.seats = dict(places)
                reply = {'/hear': lambda: seat.hear(news.get('version')), '/say': lambda: seat.say(news)}.get(self.path)
                data = json.dumps(reply()).encode() if reply else None
                if data is None:
                    return self.answer(404, {}, '-')
                self.send_response(200)
                for key, value in (('Content-Type', 'application/json'), ('Content-Length', len(data)), ('X-Sign', sign(main.code, 'answer', session, count, data))):
                    self.send_header(key, str(value))
                self.end_headers()
                self.wfile.write(data)

        class Server(ThreadingHTTPServer):
            daemon_threads, allow_reuse_address = True, False

            def handle_error(self, *_):
                pass                                                            # a seat that was switched off

        self.server = Server((address, port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Call:
    """a seat's side; use one for every thread"""

    def __init__(self, address, code, name, key, port=PORT):
        """name: for people; key: the same at every start, and different on every PC"""
        self.to, self.code, self.me, self.line, self.session, self.count = (address, port), code, {'name': name, 'id': key}, None, '', 0

    def ask(self, path, **news):
        """the answer; OSError when the main PC cannot be reached, Refused when the codes differ"""
        try:
            if not self.line:
                self.line = http.client.HTTPConnection(*self.to, timeout=3 * WAIT)
                self.line.request('GET', '/hello')
                self.session, self.count = str(json.loads(self.line.getresponse().read(LARGEST))['session']), 0
            self.count += 1
            body = json.dumps({**news, **self.me}).encode()
            self.line.request('POST', path, body, {'X-Session': self.session, 'X-Count': str(self.count), 'X-Sign': sign(self.code, self.session, self.count, path, body)})
            reply = self.line.getresponse()
            data = reply.read(LARGEST)
            if reply.status == 409:
                raise Refused('the main PC has no window left for another seat')
            if reply.status != 200 or not hmac.compare_digest(reply.getheader('X-Sign', '').encode(), sign(self.code, 'answer', self.session, self.count, data).encode()):
                raise Refused('the main PC does not accept this code')
            return json.loads(data)
        except (http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            self.close()
            raise OSError(f'no Multiwatch answers at {self.to[0]}') from e
        except (OSError, Refused):
            self.close()
            raise

    def close(self):
        if self.line:
            self.line.close()
        self.line = None
