"""Checks of the dock that need no running game:  python -m pytest tests/test_dock.py

Each check starts the real dock as a program of its own. A stand-in plays the game's side in the shared memory, under another name than the
game's, so that a dock in use is left alone."""
import base64, collections, hashlib, http.client, itertools, json, mmap, os, re, shutil, socket, struct, subprocess, sys, threading, time, zlib
from pathlib import Path
import pytest

DOCK = Path(__file__).resolve().parents[1] / 'dock' / 'dock.py'
sys.path[:0] = [str(DOCK.parent), str(DOCK.parents[1]), str(DOCK.parents[1] / 'tools')]
import art, build, kv3, play

MARK, BEAT, ORDERS, TAKEN, STATES, LENGTH, PORT, OTHERS, CLAIMED, REFUSED, GIVEN_UP = range(11)
STATE = {'players': [{'n': 1, 'hero': 'Haze', 'name': 'Zoë', 'team': 0, 'dead': False}], 'views': [{'k': 0, 'player': 1, 'x': 0, 'y': 0, 'w': 240, 'h': 240}]}
PASSWORD = 'open sesame+1'
counter = itertools.count()


class Game:
    """the game's side of the shared memory: a beat 100 times a second, and orders are taken as long as `takes` is on; "setup 99" makes no sense"""
    def __init__(self):
        self.name = f'Local\\DeadlockMultiwatchTest{os.getpid()}-{next(counter)}'
        self.memory = mmap.mmap(-1, 32768, tagname=self.name)
        self.numbers = memoryview(self.memory)[:44].cast('I')
        self.numbers[MARK] = 0x3144574D
        self.orders, self.beats, self.takes, self.slow, self.over = [], True, True, 0, False
        self.write(STATE)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.over:
            self.numbers[BEAT] += self.beats
            number = self.numbers[ORDERS]
            if self.takes and number != self.numbers[TAKEN]:
                self.numbers[CLAIMED] = number
                if self.numbers[GIVEN_UP] == number:
                    self.numbers[REFUSED] = self.numbers[TAKEN] = number
                    continue
                text, end = self.order(), time.monotonic() + self.slow
                while time.monotonic() < end:                                   # the game goes on meanwhile
                    self.numbers[BEAT] += self.beats
                    time.sleep(.01)
                if text == 'setup 99':
                    self.numbers[REFUSED] = number
                alone = self.numbers[ORDERS] == number == self.numbers[TAKEN] + 1 and self.order() == text
                self.orders.append(text if alone else f'{text} (not alone)')
                self.numbers[TAKEN] = number
            time.sleep(.01)

    def order(self):
        return self.memory[64:4096].split(b'\0')[0].decode('ascii')

    def write(self, state):
        text = state if isinstance(state, bytes) else json.dumps(state, ensure_ascii=False).encode()
        self.numbers[STATES] += 1
        self.memory[4096:4096 + len(text)] = text
        self.numbers[LENGTH] = len(text)
        self.numbers[STATES] += 1


class Dock:
    """the real dock, on a free port, for a process that only sleeps"""
    def __init__(self, game, *options, code=None, password=''):
        self.game = game
        self.sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(100)'])
        self.process = subprocess.Popen([sys.executable, *(['-c', code] if code else [DOCK]), '--pid', str(self.sleeper.pid), '--port', '0', '--memory', game.name, *options],
                                        cwd=DOCK.parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, 'MULTIWATCH_DOCK_PASSWORD': password})
        wait(lambda: game.numbers[PORT] or self.process.poll() is not None)
        self.port = game.numbers[PORT]
        assert self.port, self.process.stderr.read()

    def ask(self, path, method='GET', body=None, **headers):
        """-> status, headers, text"""
        status, headers, content = self.fetch(path, method, body, **headers)
        return status, headers, content.decode()

    def fetch(self, path, method='GET', body=None, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        connection.request(method, path, body, {name.replace('_', '-'): value for name, value in headers.items()})
        answer = connection.getresponse()
        return answer.status, answer.headers, answer.read()

    def raw(self, text):
        """sends exactly this and gives the whole answer"""
        with socket.create_connection(('127.0.0.1', self.port), timeout=10) as s:
            s.sendall(text)
            return b''.join(iter(lambda: s.recv(65536), b'')).decode()

    def events(self, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        connection.request('GET', '/events', headers=headers)
        answer = connection.getresponse()
        assert answer.status == 200 and answer.headers['Content-Type'].startswith('text/event-stream')
        return (json.loads(line[6:]) for line in answer if line.startswith(b'data: '))

    def end(self):
        self.sleeper.kill()
        try:
            self.process.wait(5)
        finally:
            self.process.kill()
        assert self.process.stderr.read() == ''                                 # no check may leave an error message behind


def wait(condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, 'that takes too long'
        time.sleep(.005)


@pytest.fixture
def game():
    game = Game()
    yield game
    game.over = True
    game.thread.join()


@pytest.fixture
def dock(game):
    dock = Dock(game)
    yield dock
    dock.end()


@pytest.fixture
def open_dock(game):
    """with a password; here it listens on 127.0.0.1 all the same, so that no check opens a port to the network"""
    dock = Dock(game, password=PASSWORD, code='import sys, dock; dock.ALL = dock.OWN; sys.exit(dock.main(sys.argv[1:]))')
    yield dock
    dock.end()


# ---- the page

def test_page_is_served_with_strict_headers(dock):
    status, headers, page = dock.ask('/')
    assert status == 200 and headers['Content-Type'] == 'text/html; charset=utf-8' and page.startswith('<!doctype html>')
    assert (headers['Cache-Control'], headers['X-Content-Type-Options'], headers['Referrer-Policy']) == ('no-store', 'nosniff', 'no-referrer')
    policy = headers['Content-Security-Policy']
    assert policy.startswith("default-src 'none'; ") and "connect-src 'self'" in policy and 'unsafe' not in policy and 'http' not in policy and '*' not in policy
    for tag in 'script', 'style':
        [text] = re.findall(f'<{tag}>(.*?)</{tag}>', page, re.S)
        assert f"{tag}-src 'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'" in policy


def test_page_has_nothing_that_its_own_headers_forbid_or_that_could_run_a_name_as_code():
    page = (DOCK.parent / 'dock.html').read_text(encoding='utf-8')
    assert not re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|srcdoc|DOMParser|createContextualFragment|\beval\b|new Function', page)
    assert not re.search(r'<[^>]*\s(style|on[a-z]+)=', page.split('<script>')[0]) and not re.search(r'<(link|script|img|iframe)[^>]*(src|href)="(?!/art/)', page)


# ---- the state

def test_state_is_given_once(dock):
    status, headers, text = dock.ask('/state')
    assert status == 200 and headers['Content-Type'].startswith('application/json') and json.loads(text) == {'live': True, 'state': STATE}


def test_events_give_the_state_at_once_and_each_change_within_200_ms(dock, game):
    start = time.monotonic()
    events = dock.events()
    assert next(events) == {'live': True, 'state': STATE} and time.monotonic() - start < 1
    delays = []
    for number in range(9):
        time.sleep(.03)
        start = time.monotonic()
        game.write({'setup': number})
        assert next(events) == {'live': True, 'state': {'setup': number}}
        delays.append(time.monotonic() - start)
    assert sorted(delays)[4] < .2, delays                                       # the middle one: a single late one only says that this computer is busy


def test_state_before_the_game_has_written_one(game):
    game.numbers[STATES] = 0
    dock = Dock(game)
    assert json.loads(dock.ask('/state')[2]) == {'live': True, 'state': None}
    dock.end()


def test_half_written_or_broken_state_is_never_passed_on(dock, game):
    events, now = dock.events(), lambda: json.loads(dock.ask('/state')[2])['state']
    assert next(events)['state'] == now() == STATE
    game.numbers[STATES] += 1                                                   # the game begins to write
    game.memory[4096:4108] = b'{"setup": 5}'
    game.numbers[LENGTH] = 12
    time.sleep(.1)
    assert now() == STATE
    game.numbers[STATES] += 1                                                   # and is done
    assert next(events)['state'] == now() == {'setup': 5}
    for broken in b'{"setup": 6', b'[1, 2]', b'6', b'', b'{"setup": NaN}', b'\0' * 50, b'[' * 28000:
        game.write(broken)
        assert now() == {'setup': 5}, broken
    game.numbers[LENGTH] = 0xFFFFFFFF
    game.numbers[STATES] += 2
    assert now() == {'setup': 5}
    game.write('{"name":\n"Zoë'.encode()[:-1] + b'"}')                          # half a letter in a cut name costs only this letter; line ends do not break the events
    assert next(events)['state'] == now() == {'name': 'Zo\ufffd'}


def test_state_read_while_the_game_keeps_writing_is_always_whole(dock, game):
    done = threading.Event()

    def write():
        for number in itertools.cycle(range(1000, 10000)):                      # always the same length: a mixture of two states would be good JSON
            text = json.dumps({'views': [number] * 4000}).encode()
            game.numbers[STATES] += 1
            game.memory[4096:14096] = text[:10000]
            time.sleep(0)
            game.memory[14096:4096 + len(text)] = text[10000:]
            game.numbers[LENGTH] = len(text)
            game.numbers[STATES] += 1
            if done.wait(.0005):
                return
    game.write({'views': [1] * 4000})
    writer = threading.Thread(target=write)
    writer.start()
    try:
        seen = [set(event['state']['views']) for event in itertools.islice(dock.events(), 20)]
    finally:
        done.set()
        writer.join()
    assert all(len(numbers) == 1 for numbers in seen) and len(set.union(*seen)) > 10


# ---- orders

def test_order_reaches_the_game_and_is_answered_once_it_is_carried_out(dock, game):
    game.slow = .3
    start = time.monotonic()
    status, headers, text = dock.ask('/do/setup/2')
    assert (status, json.loads(text)) == (200, {'ok': True}) and time.monotonic() - start >= .3
    game.slow = 0
    assert dock.ask('/do/split')[0] == dock.ask('/do/player/12/5', 'POST')[0] == dock.ask('/do/hud', 'POST', b'x' * 5000)[0] == 200
    assert game.orders == ['setup 2', 'split', 'player 12 5', 'hud']


def test_order_that_makes_no_sense_to_the_game_is_no_success(dock, game):
    status, headers, text = dock.ask('/do/setup/99')
    assert (status, json.loads(text)) == (409, {'ok': False, 'error': 'That is not possible at the moment.'})
    assert dock.ask('/do/setup/2')[0] == 200


def test_plain_get_of_a_stream_deck_works(dock, game):
    assert '200 OK' in dock.raw(f'GET /do/setup/3 HTTP/1.1\r\nHost: 127.0.0.1:{dock.port}\r\n\r\n'.encode())
    assert '200 OK' in dock.raw(f'GET /do/setup/4 HTTP/1.1\r\nHost: localhost:{dock.port}\r\nUser-Agent: x\r\nSec-Fetch-Site: none\r\n\r\n'.encode())    # through a browser
    assert game.orders == ['setup 3', 'setup 4']


@pytest.mark.parametrize('state, reason', [({'said': 'Haze is dead'}, 'Haze is dead'), ({'said': ''}, None), ({'said': 5}, None), ({}, None)])
def test_an_order_that_is_not_possible_is_answered_with_the_reason_the_game_gives(dock, game, state, reason):
    game.write(state)
    status, _, body = dock.ask('/do/setup/99')
    assert status == 409 and json.loads(body)['error'] == (reason or 'That is not possible at the moment.')


def test_bad_words_are_refused_and_nothing_is_written(dock, game):
    for words in ('', '/', 'Setup/1', 'camera/save/1/2/3', 'setup//1', 'setup/1/', 'abcdefghijklmno', 'a%20b', 'a%00', 'a+b', 'a/../b', '..', 'close;quit', 'say"x"',
                  'sétup'.encode().decode('latin-1'), 'setup/1\x0bquit', 'x' * 5000):
        answer = dock.raw(f'GET /do/{words} HTTP/1.1\r\nHost: 127.0.0.1:{dock.port}\r\n\r\n'.encode('latin-1'))
        assert ' 400 ' in answer.splitlines()[0], words
    assert dock.ask('/do')[0] == dock.ask('/dock.py')[0] == dock.ask('/../dock.py')[0] == dock.ask('/%2e%2e/dock.py')[0] == 404
    assert game.numbers[ORDERS] == 0 and game.order() == ''


def test_a_name_may_be_longer_than_other_words(dock, game):
    name, logo = 'テ' * 24, '04d72d183a735730'
    assert [dock.ask(f'/do/{words}')[0] for words in (f'team/1/{name.encode().hex()}', f'logo/2/{logo}', 'team/2', 'teams/swap')] == [200] * 4
    assert game.orders == [f'team 1 {name.encode().hex()}', f'logo 2 {logo}', 'team 2', 'teams swap']
    for what in 'setupname', 'cameraname':                                      # of a scene and of a saved camera
        assert dock.ask(f'/do/{what}/12/{name.encode().hex()}')[0] == 200 and game.orders.pop() == f'{what} 12 {name.encode().hex()}'
    for words in 'team/1/' + 'ab' * 97, 'team/3/' + 'ab' * 20, 'team/1/' + 'AB' * 20, 'team/1/' + 'xy' * 20, 'name/1/' + 'ab' * 20, 'team/1/' + 'ab' * 20 + '/1':
        assert dock.ask(f'/do/{words}')[0] == 400, words
    assert len(game.orders) == 4


def test_orders_are_refused_when_the_game_stands_still(dock, game):
    events = dock.events()
    assert next(events) == {'live': True, 'state': STATE}
    game.beats = False
    assert next(events) == {'live': False, 'state': STATE}                      # the page keeps its picture
    status, headers, text = dock.ask('/do/setup/2')
    assert (status, json.loads(text)) == (503, {'ok': False, 'error': 'The game shows no match at the moment.'})
    assert game.numbers[ORDERS] == 0 and game.order() == ''
    game.beats = True
    assert next(events) == {'live': True, 'state': STATE} and dock.ask('/do/setup/2')[0] == 200


def test_order_that_the_game_does_not_take_in_time_is_withdrawn(dock, game):
    game.takes = False
    start = time.monotonic()
    assert dock.ask('/do/setup/2')[0] == 503 and 1.4 < time.monotonic() - start < 4
    game.takes = True
    wait(lambda: game.numbers[TAKEN] == 1)
    assert dock.ask('/do/setup/3')[0] == 200 and game.orders == ['setup 3']


def test_order_that_the_game_is_just_carrying_out_is_waited_for(dock, game):
    """to say that it failed would be wrong, and the next one must not get in between"""
    game.slow = 3.2
    answers = []
    clients = [threading.Thread(target=lambda n=n: answers.append(dock.ask(f'/do/setup/{n}')[0])) for n in (2, 3)]
    for client in clients:
        client.start()
    for client in clients:
        client.join()
    assert answers == [200, 200] and sorted(game.orders) == ['setup 2', 'setup 3']


def test_order_that_the_game_has_begun_is_never_called_a_failure(dock, game):
    """nothing can take it back any more: it happens as soon as the game goes on"""
    game.slow = 6
    status, headers, text = dock.ask('/do/setup/2')
    assert (status, json.loads(text)['error']) == (504, 'The game has not answered yet. It may still do this.')


def test_orders_of_several_clients_arrive_one_at_a_time(dock, game):
    game.slow = .01
    answers = []
    clients = [threading.Thread(target=lambda c=c: answers.extend(dock.ask(f'/do/player/{n}/{c}')[0] for n in range(1, 6))) for c in range(4)]
    for client in clients:
        client.start()
    for client in clients:
        client.join()
    assert answers == [200] * 20 and collections.Counter(game.orders) == collections.Counter(f'player {n} {c}' for n in range(1, 6) for c in range(4))


def test_client_that_sends_letter_by_letter_loses_its_place(game):
    dock = Dock(game, code='import sys, dock; dock.SENT = 1; sys.exit(dock.main(sys.argv[1:]))')
    try:
        with socket.create_connection(('127.0.0.1', dock.port), timeout=.2) as s:
            start = time.monotonic()
            with pytest.raises(ConnectionError):
                while time.monotonic() - start < 5:
                    s.sendall(b'G')
                    try:
                        if not s.recv(1):
                            raise ConnectionError
                    except TimeoutError:
                        pass
            assert time.monotonic() - start < 2
    finally:
        dock.end()


def test_dead_clients_do_not_block_the_others(dock, game):
    dead = [socket.create_connection(('127.0.0.1', dock.port)) for _ in range(30)]
    for number, s in enumerate(dead):
        s.sendall([b'', b'GET /do/setup', b'GET /events HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % dock.port][number % 3])
    start = time.monotonic()
    assert dock.ask('/do/setup/2')[0] == dock.ask('/state')[0] == 200 and time.monotonic() - start < 1.5
    for s in dead:
        s.close()


# ---- who may use it

def test_other_web_pages_are_refused_everywhere(dock, game):
    port = dock.port
    foreign = [{'Host': host} for host in (
                   f'evil.example:{port}', f'127.0.0.1.evil.example:{port}', 'evil.example', f'127.0.0.1:{port}.evil.example',      # a page that lets its own name point to this computer
                   f'127.0.0.1:{port + 1}', '127.0.0.1', '', f'{socket.gethostname()}:{port}', f'0.0.0.0:{port}')]
    foreign += [{'Origin': origin} for origin in ('http://evil.example', 'null', f'http://127.0.0.1:{port + 1}', f'https://127.0.0.1:{port}', f'http://localhost:{port}')]
    foreign += [{'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'}, {'Sec-Fetch-Site': 'none', 'Sec-Purpose': 'prefetch;prerender'}]
    for path in '/', '/state', '/events', '/do/setup/1', '/nothing':
        for headers in foreign:
            status, answer, text = dock.ask(path, **headers)
            assert status == 403 and 'Haze' not in text and not any(name.lower().startswith('access-control') for name in answer), (path, headers)
        for request in f'GET {path} HTTP/1.1\r\n\r\n', f'GET {path}\r\n\r\n':                                                  # no Host at all
            assert 'Open this page with the address or the name of this computer.' in dock.raw(request.encode()), path
        assert dock.ask(path, 'POST', b'x', Origin='http://evil.example')[0] == 403 and dock.ask(path, 'OPTIONS', Origin='http://evil.example')[0] == 501, path
    assert game.numbers[ORDERS] == 0


def test_own_page_may_use_it(dock, game):
    for host in f'127.0.0.1:{dock.port}', f'localhost:{dock.port}', f'LOCALHOST:{dock.port}', f'[::1]:{dock.port}':
        assert dock.ask('/do/split', 'POST', Host=host, Origin=f'http://{host.lower()}', Sec_Fetch_Site='same-origin')[0] == 200
    assert next(dock.events(**{'Sec-Fetch-Site': 'same-origin'}))['state'] == STATE


def test_without_a_password_only_this_computer_can_connect(dock, game):
    assert game.numbers[OTHERS] == 0
    with pytest.raises(OSError):
        socket.create_connection(('127.0.0.2', dock.port), timeout=.3)          # another address of this computer: it would answer if the dock listened on all of them


def test_password_opens_the_dock_for_other_devices(open_dock, game):
    dock, other = open_dock, f'{socket.gethostname()}:{open_dock.port}'         # the name that another device uses
    assert game.numbers[OTHERS] == 1
    for path, wrong in ('/', '?key='), ('/state', '?key=open'), ('/events', '?key=open%20sesame%2b1%20'), ('/do/setup/1', '?kex=open%20sesame%2B1'):
        for address in path, path + wrong:
            status, headers, text = dock.ask(address, Host=other)
            assert status == 401 and 'Set-Cookie' not in headers and 'Haze' not in text, address
    assert dock.ask('/state', Host=other, Cookie='multiwatch=' + '0' * 64)[0] == 401 and game.numbers[ORDERS] == 0
    for key in '?key=open%20sesame%2B1', '?x=1&key=open%20sesame+1':
        status, headers, page = dock.ask('/' + key, Host=other)
        cookie, *rules = headers['Set-Cookie'].split('; ')
        assert status == 200 and {'HttpOnly', 'SameSite=Strict', 'Path=/'} <= set(rules) and 'sesame' not in cookie
    assert next(dock.events(Host=other, Cookie=f'a=b; {cookie}; c=d'))['state'] == STATE and dock.ask('/', Host=other, Cookie=cookie)[0] == 200
    assert dock.ask('/do/setup/1', 'POST', Host=other, Cookie=cookie, Origin=f'http://{other}')[0] == 200                  # a button of the page
    assert dock.ask('/do/setup/3', Host=other, Cookie=cookie)[0] == 401         # a page from another port of this computer: the browser sends the cookie along, but no mark
    assert dock.ask('/do/setup/2?key=open%20sesame%2B1', Host=other)[0] == 200 and game.orders == ['setup 1', 'setup 2']    # a tool on another device
    for headers in {'Host': f'evil.example:{dock.port}'}, {'Origin': 'http://evil.example'}, {'Sec-Fetch-Site': 'cross-site'}:
        assert dock.ask('/do/setup/3', **{'Host': other, 'Cookie': cookie, **headers})[0] == 403
    assert dock.ask('/do/setup/4')[0] == dock.ask('/')[0] == dock.ask('/state', Host=f'localhost:{dock.port}')[0] == 200    # this computer needs no password


def test_passwords_cannot_be_tried_by_the_thousand(open_dock):
    other, start = f'{socket.gethostname()}:{open_dock.port}', time.monotonic()
    tries = [dict(path='/state?key=1'), dict(path='/state', Cookie='multiwatch=' + '1' * 64), dict(path='/state?' + 'key=1&' * 1000 + 'key=open%20sesame%2B1')]
    answers = []
    threads = [threading.Thread(target=lambda t=t: answers.append(open_dock.ask(Host=other, **t)[0])) for t in tries]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert answers == [401] * 3 and time.monotonic() - start > 1.4


# ---- start and end

def test_dock_ends_with_the_game(dock, game):
    events = dock.events()
    next(events)
    start = time.monotonic()
    dock.sleeper.kill()
    assert dock.process.wait(5) == 0 and time.monotonic() - start < 2
    assert game.numbers[PORT] == game.numbers[OTHERS] == 0 and list(events) == []


def test_port_that_is_taken_gives_exit_code_3(dock, game):
    with socket.create_server(('127.0.0.1', 0)) as other:
        for port in dock.port, other.getsockname()[1]:
            second = subprocess.run([sys.executable, DOCK, '--pid', str(dock.sleeper.pid), '--port', str(port), '--memory', game.name], capture_output=True, text=True, timeout=10)
            assert (second.returncode, second.stdout, len(second.stderr.splitlines())) == (3, '', 1) and str(port) in second.stderr
    assert game.numbers[PORT] == dock.port and dock.ask('/state')[0] == 200


def test_process_that_does_not_exist_gives_exit_code_1(game):
    result = subprocess.run([sys.executable, DOCK, '--pid', '3', '--port', '0', '--memory', game.name], capture_output=True, text=True, timeout=10)
    assert (result.returncode, len(result.stderr.splitlines())) == (1, 1) and game.numbers[PORT] == 0


# ---- pictures and typefaces of the installed game

try:
    INSTALLED = Path(play.find_game({'game': os.environ.get('MW_GAME')}))
except play.Problem:
    INSTALLED = None
ELSEWHERE = ['/art/', '/art/part', '/art/part/', '/art/part/room/', '/art/part/../../dock.py', '/art/part/%2e%2e/%2e%2e/dock.py', '/art/font/C:/Windows/win.ini',
             '/art/hero/haze', '/art/hero/haze/m_strIconHeroCard', '/art/hero/haze/../../part/room', '/art/scripts/heroes.vdata_c']


@pytest.fixture(scope='module')
def shelf():
    if not INSTALLED:
        pytest.skip('needs an installed Deadlock')
    shelf = art.Art(INSTALLED)
    if os.environ.get('MW_GAME') and not shelf.get('heroes'):
        pytest.skip('this older version packs its list of heroes in a way that Python cannot open; the page shows words')
    return shelf


@pytest.fixture
def dock_with_art(game, shelf):
    dock = Dock(game, f'--game={INSTALLED}')
    yield dock
    dock.end()


def test_the_page_has_a_control_for_everything_in_the_overlay():
    page, plain = DOCK.with_name('dock.html').read_text('utf-8'), lambda name: name.replace('_', '')
    look = {plain(name): rule for name, rule in build.SETUPS['look'].items()}
    choices = {'box': look['box'], 'teamnames': build.CHOICES['teams']['names']}
    switches = [name for name, rule in look.items() if type(rule['default']) is bool]
    assert sorted(re.findall(r'data-option="(\w+)" aria-pressed', page)) == sorted([*switches, 'purchases', 'border', 'teamlogos', 'buttons', 'guide'])        # purchases: in the drawing and with its time
    assert set(look) == {*switches, 'border', 'bordercolor', 'box', 'purchasetime'}
    for name, rule in choices.items():
        assert sorted(re.findall(rf'data-option="{name}" data-value="(\w+)"', page)) == sorted(map(plain, rule['values'])), name
    for name in ('border', 'purchasetime'):
        assert f'data-range="{name}" min="{look[name]["min"]}" max="{look[name]["max"]}"' in page
    assert re.findall(r'data-colors="(\w+)"', page) == re.findall(r'data-pick="(\w+)"', page) == ['bordercolor']


def test_the_page_says_which_version_of_the_game_this_is():
    page = DOCK.with_name('dock.html').read_text('utf-8')
    assert '<p id="version">Observer version</p>' in page and re.search(r'<p id="notice">Observer version of Deadlock\b.+</p>', page)


def test_every_part_of_the_drawing_can_be_clicked():
    """A part below another one could not be switched from the drawing."""
    page = DOCK.with_name('dock.html').read_text('utf-8')
    areas = [(part, *map(float, area)) for part, line in re.findall(r'<g data-part="(\w+)">(.*)', page)
             for area in re.findall(r'<rect class="hit" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', line)]
    assert {part for part, *_ in areas} == set(re.findall(r'data-part="(\w+)"', page))
    for part, x, y, width, height in areas:
        for other, left, top, across, down in areas:
            apart = x + width <= left or left + across <= x or y + height <= top or top + down <= y
            assert part == other or apart, f'{part} and {other} cover each other'


@pytest.mark.parametrize('words', ['style/stream', 'style/2/all', 'set/items', 'look/scene/items/off', 'look/2/bordercolor/ffefd740', 'source/1/c12', 'camera/update/3/1'])
def test_an_option_reaches_the_game(dock, game, words):
    assert dock.ask('/do/' + words)[0] == 200 and game.orders == [words.replace('/', ' ')]


def test_the_page_asks_only_for_what_is_on_the_list():
    asked = set(re.findall(r'/art/((?:part|font)/[\w-]+)', (DOCK.parent / 'dock.html').read_text(encoding='utf-8')))
    assert asked == {f'part/{name}' for name in art.PARTS} | {f'font/{name}' for name in art.FONTS}


def test_without_a_game_folder_there_are_no_pictures(dock):
    assert [dock.ask(path)[0] for path in ('/', '/art/heroes', '/art/part/room', '/art/font/pulp')] == [200, 404, 404, 404]


def test_pictures_reach_the_page(dock_with_art):
    kinds = {'/art/heroes': 'application/json; charset=utf-8', '/art/part/room': 'image/png', '/art/part/coin': 'image/svg+xml', '/art/font/pulp': 'font/ttf', '/art/hero/haze/face': 'image/png'}
    for path, kind in kinds.items():
        status, headers, content = dock_with_art.fetch(path)
        assert (status, headers['Content-Type'], headers['X-Content-Type-Options']) == (200, kind, 'nosniff') and len(content) == int(headers['Content-Length']) > 100
        assert headers['Cache-Control'] == 'private, max-age=86400'
    assert [dock_with_art.ask(path)[0] for path in ELSEWHERE] == [404] * len(ELSEWHERE)


def test_pictures_stand_behind_the_same_checks(dock_with_art):
    assert dock_with_art.ask('/art/part/coin', Host='evil.example')[0] == 403
    assert dock_with_art.ask('/art/part/coin', Origin='http://evil.example')[0] == 403
    assert dock_with_art.ask('/art/part/coin', Sec_Fetch_Site='cross-site')[0] == 403


def test_pictures_need_the_password(open_dock):
    other = f'{socket.gethostname()}:{open_dock.port}'
    assert [open_dock.ask(path, Host=other)[0] for path in ('/art/heroes', '/art/part/room', '/art/nothing')] == [401] * 3


@pytest.mark.skipif(not INSTALLED, reason='needs an installed Deadlock')
def test_every_part_and_typeface_is_in_the_game():
    shelf = art.Art(INSTALLED)
    missing = [address for address in [*(f'part/{name}' for name in art.PARTS), *(f'font/{name}' for name in art.FONTS)] if not shelf.get(address)]
    assert not missing


def test_every_hero_has_pictures_and_is_found_by_name(shelf):
    names = json.loads(shelf.get('heroes')[1])
    heroes = kv3.read((lambda file: file[slice(*art.content(file))])(shelf.read('scripts/heroes.vdata_c')))
    playable = {key[5:] for key, hero in heroes.items() if isinstance(hero, dict) and not hero.get('m_bDisabled') and not hero.get('m_bInDevelopment')} - {'base', 'targetdummy'}
    assert len(playable) >= 38 and playable <= {key for key, _ in names.values()}
    assert not [f'{key} {kind}' for key in playable for kind in art.HERO if not shelf.get(f'hero/{key}/{kind}')]
    assert {names[name][0] for name in ('Haze', 'Grey Talon', 'Mo & Krill')} == {'haze', 'orion', 'krill'}
    assert not [name for name in names if '#' in name or '|' in name] and all(re.fullmatch('#[0-9a-f]{6}', color) for _, color in names.values())


@pytest.mark.skipif(not shutil.which('node'), reason='needs Node.js')
def test_the_page_knows_the_heroes_by_the_names_that_the_game_sends(shelf):
    """in capitals: VYPER, MO & KRILL"""
    names = json.loads(shelf.get('heroes')[1])
    plain = re.search(r'^const plain = .*$', (DOCK.parent / 'dock.html').read_text(encoding='utf-8'), re.M)[0]
    code = f'{plain}\nconst names = {json.dumps(names)}, list = Object.keys(names), heroes = new Map(list.map(name => [plain(name), names[name][0]]));\n'
    code += "console.log(list.filter(name => [name, name.toUpperCase(), name.toLowerCase()].some(sent => heroes.get(plain(sent)) !== names[name][0])).length)"
    assert subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8').stdout.strip() == '0'


def test_a_folder_without_the_game_gives_nothing(tmp_path, capsys):
    empty = art.Art(tmp_path)
    assert [empty.get(address) for address in ('heroes', 'part/room', 'font/pulp')] == [None] * 3
    assert 'Not available' in capsys.readouterr().err


def test_a_picture_of_the_game_becomes_a_png():
    pixels = bytes([1, 2, 3, 4, 5, 6, 7, 8])                                    # two pixels: blue, green, red, opacity
    head = struct.pack('<HHHB', 2, 1, 1, 28)
    file = lambda body, head=head: struct.pack('<IHHII4sII', 0, 12, 1, 8, 1, b'DATA', 8, 20 + len(head)) + bytes(20) + head + body
    kind, made = art.picture(file(b'smaller versions' + pixels))
    size, body = struct.unpack('>II', made[16:24]), made[made.index(b'IDAT') + 4:]
    assert (kind, size) == ('image/png', (2, 1)) and zlib.decompressobj().decompress(body) == bytes([0, 3, 2, 1, 4, 7, 6, 5, 8])
    for broken in (file(pixels[:7]), file(pixels, struct.pack('<HHHB', 2, 1, 1, 2))):
        with pytest.raises(ValueError):
            art.picture(broken)


# ---- the logos of teams

def png(red, side=40, kind=6):
    """a picture in one colour; kind 6: with transparency, 2: without"""
    chunk = lambda name, data: struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    line = b'\0' + bytes([red, 0, 0, 255][:4 if kind == 6 else 3]) * side
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', side, side, 8, kind, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(line * side)) + chunk(b'IEND', b'')


@pytest.fixture
def dock_with_logos(game, tmp_path):
    dock = Dock(game, '--logos', str(tmp_path / 'logos'))
    dock.folder = tmp_path / 'logos'
    yield dock
    dock.end()


def test_a_logo_from_the_page_is_put_into_the_folder(dock_with_logos):
    dock, add = dock_with_logos, lambda name, picture: json.loads(dock.ask(f'/logos/{name.encode().hex()}', 'POST', picture, Origin=f'http://127.0.0.1:{dock_with_logos.port}')[2])
    listed = lambda: json.loads(dock.ask('/logos/')[2])['logos']
    assert listed() == [] and not dock.folder.exists()
    assert add('Räts', png(1)) == add('../../Räts', png(2)) == add('Räts', png(3)) == add('the first one again', png(1)) == {'ok': True}
    names = ['Räts', 'Räts 2', 'Räts 3']
    assert sorted(name for _, name in listed()) == sorted(path.stem for path in dock.folder.parent.rglob('*.*')) == sorted(path.stem for path in dock.folder.iterdir()) == names
    for number, name in listed():
        status, headers, picture = dock.fetch(f'/logos/{number}')
        assert (status, headers['Content-Type'], picture) == (200, 'image/png', (dock.folder / f'{name}.png').read_bytes())
    assert dock.ask('/logos/0123456789abcdef')[0] == dock.ask('/logos/../dock.py')[0] == 404


@pytest.mark.parametrize('picture, reason', [(b'', 'PNG'), (b'<svg/>', 'PNG'), (png(1)[:-20], 'PNG'), (png(1, kind=2), 'transparency'), (png(1, side=513), '512')])
def test_what_is_no_logo_is_refused_with_the_reason(dock_with_logos, picture, reason):
    status, _, text = dock_with_logos.ask('/logos/61', 'POST', picture)
    assert status == 400 and reason in json.loads(text)['error'] and not list(dock_with_logos.folder.glob('*'))


def test_logos_have_an_end(dock_with_logos):
    dock = dock_with_logos
    assert [dock.ask('/logos/61', 'POST', png(red))[0] for red in range(33)] == [200] * 32 + [400]
    assert len(list(dock.folder.iterdir())) == 32


def test_no_other_page_can_add_a_logo(dock_with_logos):
    dock = dock_with_logos
    for headers in {'Origin': 'http://evil.example'}, {'Origin': f'http://127.0.0.1:{dock.port + 1}'}, {'Sec-Fetch-Site': 'cross-site'}, {'Host': f'evil.example:{dock.port}'}:
        assert dock.ask('/logos/61', 'POST', png(1), **headers)[0] == 403, headers
    assert dock.ask('/logos/61')[0] == 404 and not dock.folder.exists()          # opening the address adds nothing either


def test_without_a_folder_there_are_no_logos(dock):
    assert json.loads(dock.ask('/logos/')[2]) == {'logos': []} and dock.ask('/logos/61', 'POST', png(1))[0] == 400
