"""Checks of the page for several unchanged games, and of the program beside each game:  python -m pytest tests/test_games.py

The page is the real program. The seats are the real ones too, but no key is pressed here: they only note it."""
import base64, contextlib, hashlib, http.client, json, os, re, socket, subprocess, sys, threading, time
from pathlib import Path
from unittest import mock
import pytest

GAMES = Path(__file__).resolve().parents[1] / 'dock' / 'games.py'
sys.path[:0] = [str(GAMES.parent)]
import games, seat

PASSWORD = 'let me in, Schlüssel'
SEAT = GAMES.with_name('seat.py')
windows = seat.user


class Keyboard:
    """in place of Windows, so that no check ever presses a real key"""
    def __init__(self):
        self.keys = []

    def keybd_event(self, *key):
        self.keys.append(key)


@pytest.fixture(autouse=True)
def keyboard(monkeypatch):
    stand_in = Keyboard()
    monkeypatch.setattr(seat, 'user', stand_in)
    monkeypatch.setattr(seat, 'front', lambda: 'deadlock.exe')
    monkeypatch.setattr(seat, 'PAUSE', 0)
    yield stand_in
    while Seat.started:                                                         # also after a check that failed
        Seat.started.pop().end()


class Noted(seat.Seat):
    def obey(self, once, proof, order):
        answer = super().obey(once, proof, order)
        if order != 'hello' and answer == 'on':
            self.server.orders.append(order)
        return answer


class Seat:
    """an observer's computer. It listens on 127.0.0.1 also with a password, so that no check opens a port to the network"""
    started = []

    def __init__(self, password=PASSWORD, port=0):
        with mock.patch.object(seat, 'ALL', seat.OWN):
            self.server = seat.start(port, password)
        self.started.append(self)
        self.server.RequestHandlerClass, self.server.orders = Noted, []
        self.orders, self.port = self.server.orders, self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=[.02], daemon=True).start()

    def end(self):
        self.server.shutdown()
        self.server.server_close()


class Page:
    """the real program, on a free port"""
    def __init__(self, *arguments, password=PASSWORD, program=(GAMES,), **environment):
        self.process = subprocess.Popen([sys.executable, *program, '--port', '0', *arguments], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                        env={**os.environ, 'MULTIWATCH_DOCK_PASSWORD': '', 'MULTIWATCH_GAMES_PASSWORD': password, **environment})
        self.port = int(self.process.stdout.readline().rstrip('/\n').rpartition(':')[2])

    def ask(self, path, how='GET', **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        connection.request(how, path, headers=headers)
        answer = connection.getresponse()
        return answer.status, answer.headers, answer.read().decode()

    def games(self):
        return json.loads(self.ask('/state')[2])['state']['games']

    def until(self, *states):
        end = time.monotonic() + 10
        while [game['state'] for game in self.games()] != list(states):
            assert time.monotonic() < end, self.games()
            time.sleep(.02)

    def end(self):
        self.process.kill()
        return self.process.communicate()[1]


@pytest.fixture
def two():
    """two observers and the page for them"""
    seats = Seat(), Seat()
    page = Page(f'Left=127.0.0.1:{seats[0].port}', f'127.0.0.1:{seats[1].port}')
    page.until('on', 'on')
    yield page, *seats
    assert page.end() == ''                                                     # no check may leave an error message behind
    for each in seats:
        each.end()


@pytest.fixture
def installed(tmp_path):
    """a folder that looks like an installed Deadlock"""
    for name in 'citadel/bin/win64/client.dll', 'citadel/cfg/autoexec.cfg':
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b'')
    return tmp_path


def test_each_game_gets_its_own_orders_and_no_other(two):
    page, left, right = two
    for path in '/do/1/watch/1', '/do/2/watch/12', '/do/1/next', '/do/1/previous', '/do/2/camera':
        assert page.ask(path)[0] == 200, path
    assert left.orders == ['watch 1', 'next', 'previous'] and right.orders == ['watch 12', 'camera']


def test_nothing_but_the_known_orders_gets_to_a_game(two, keyboard):
    page, left, right = two
    for path in ('/do/1/watch/0', '/do/1/watch/13', '/do/1/watch/01', '/do/1/watch', '/do/3/next', '/do/0/next', '/do/1/quit', '/do/next', '/do/1/next/2', '/do/1/camera/1',
                 '/do/1/watch/1%0Aquit', '/do/1/watch/1;quit', '/do/1/watch/1%20quit', '/do/quit', '/do/', '/do/1/watch/1/quit', '/do/1/say/hello', '/do/1/hello'):
        assert page.ask(path)[0] in (400, 404), path
    for order in 'quit', 'watch 0', 'watch 13', 'watch', 'watch 1 ', 'F13', '', 'next\nnext', 'HELLO':    # somebody who knows the password, without the page
        assert seat.ask(('127.0.0.1', left.port), PASSWORD, order) in ('what', 'locked'), order
    assert left.orders == right.orders == keyboard.keys == []


def test_page_shows_who_was_chosen_until_someone_else_may_be_watched(two):
    page, left, right = two
    assert page.games() == [{'name': 'Left', 'state': 'on', 'why': '', 'player': 0}, {'name': 'Game 2', 'state': 'on', 'why': '', 'player': 0}]
    page.ask('/do/2/watch/7')
    assert [game['player'] for game in page.games()] == [0, 7]
    page.ask('/do/2/camera')
    assert [game['player'] for game in page.games()] == [0, 7]
    page.ask('/do/2/next')
    assert [game['player'] for game in page.games()] == [0, 0]


def test_a_seat_that_ends_and_comes_back_is_found_again():
    first = Seat()
    page = Page(f'127.0.0.1:{first.port}')
    page.until('on')
    first.end()
    page.until('off')
    status, _, text = page.ask('/do/1/next')
    assert status == 409 and 'No answer' in text
    second = Seat(port=first.port)
    page.until('on')
    assert page.ask('/do/1/next')[0] == 200 and second.orders == ['next']
    assert page.end() == ''
    second.end()


def test_no_key_is_pressed_while_another_window_is_in_front(two, keyboard, monkeypatch):
    page, left, right = two
    for program in 'msedge.exe', 'notdeadlock.exe', '':
        monkeypatch.setattr(seat, 'front', lambda: program)
        status, _, text = page.ask('/do/1/watch/3')
        assert status == 409 and 'not in front' in text and keyboard.keys == []
    page.until('away', 'away')
    assert [game['player'] for game in page.games()] == [0, 0]


def test_a_wrong_password_is_told_and_no_key_is_pressed(keyboard):
    other = Seat('something else')
    page = Page(f'Left=127.0.0.1:{other.port}')
    page.until('locked')
    status, _, text = page.ask('/do/1/next')
    assert status == 409 and 'password' in text and keyboard.keys == []
    assert PASSWORD not in page.ask('/')[2] + page.ask('/state')[2]
    page.end()
    other.end()


def by_hand(one, what, computer='127.0.0.1'):
    """talks to a seat without seat.ask; any address that begins with 127. can play another computer"""
    with socket.create_connection(('127.0.0.1', one.port), 5, (computer, 0)) as line, line.makefile('rb') as said:
        once = said.readline().decode().strip()
        line.sendall(what(once).encode() + b'\n')
        return once, said.readline().decode().strip()


def test_what_was_overheard_opens_nothing(keyboard):
    """the seal belongs to one order and one number, and no number comes twice"""
    one, heard = Seat(), []

    def say(what):
        once, answer = by_hand(one, what)
        heard.append(once)
        return answer

    assert say(lambda once: f'{seat.seal(PASSWORD, once, "next")} next') == 'on'
    keyboard.keys.clear()
    assert say(lambda once: f'{seat.seal(PASSWORD, heard[0], "next")} next') == 'locked'
    assert say(lambda once: f'{seat.seal(PASSWORD, once, "next")} previous') == 'locked'
    assert say(lambda once: f'{PASSWORD} next') == 'locked'
    assert len(set(heard)) == 4 and keyboard.keys == []
    one.end()


def test_a_tablet_with_the_password_can_press_the_buttons():
    """like a browser on another device: opened once with ?key=, from then on the cookie has to do. For an order it counts only if the browser says which page
    the order comes from, and browsers say that with POST"""
    one, quiet = Seat(), 'import sys, games; games.ALL = games.OWN; sys.exit(games.main(sys.argv[1:]))'     # opens no port to the network
    page = Page(f'127.0.0.1:{one.port}', program=('-c', quiet), MULTIWATCH_DOCK_PASSWORD='tablet', PYTHONPATH=str(GAMES.parent))
    page.until('on')
    there = f'{socket.gethostname()}:{page.port}'
    assert page.ask('/', Host=there)[0] == 401
    status, headers, text = page.ask('/?key=tablet', Host=there)
    assert status == 200 and re.search(r"fetch\('/do/'.*'POST'", text)
    mine = {'Host': there, 'Cookie': headers['Set-Cookie'].partition(';')[0]}
    assert page.ask('/do/1/next', 'POST', **mine)[0] == 401
    assert page.ask('/do/1/next', 'POST', **mine, Origin=f'http://{there}')[0] == 200 and one.orders == ['next']
    assert page.end() == ''


def test_an_overheard_seal_is_slow_to_guess_from():
    """a listener has the number, the order and the seal, and can try passwords at home"""
    began = time.perf_counter()
    seat.seal('nobody used this one yet', 'number', 'next')
    assert time.perf_counter() - began > .02


def test_a_wrong_password_holds_up_nobody_else(monkeypatch):
    monkeypatch.setattr(seat, 'PAUSE', 60)
    one, right = Seat(), lambda once: f'{seat.seal(PASSWORD, once, "next")} next'
    assert by_hand(one, lambda once: 'wrong next', '127.0.0.2')[1] == 'locked'
    assert by_hand(one, right, '127.0.0.2')[1] == 'locked'                      # its next guess has to wait
    assert by_hand(one, right)[1] == 'on'
    one.end()


def test_nobody_is_kept_waiting_byte_by_byte(monkeypatch):
    monkeypatch.setattr(seat, 'WAIT', .3)
    one, began = Seat(), time.monotonic()
    with socket.create_connection(('127.0.0.1', one.port), 5) as line, pytest.raises(OSError):
        while time.monotonic() - began < 4:
            line.sendall(b'x')
            time.sleep(.05)
    assert time.monotonic() - began < 2
    one.end()

    def drip():
        line = slow.accept()[0]
        with line, contextlib.suppress(OSError):
            while True:
                line.sendall(b'x')
                time.sleep(.05)

    with socket.create_server(('127.0.0.1', 0)) as slow:
        threading.Thread(target=drip, daemon=True).start()
        began = time.monotonic()
        assert seat.ask(slow.getsockname(), PASSWORD, 'hello') == 'off' and time.monotonic() - began < 2


def test_without_a_password_only_this_computer_can_ask():
    for password, address in ('', '127.0.0.1'), (PASSWORD, '0.0.0.0'):
        server = seat.start(0, password)
        assert server.server_address[0] == address
        server.server_close()


def test_every_order_presses_the_key_that_stands_in_the_list(keyboard):
    names = {**{f'F{n}': 0x6F + n for n in range(13, 25)}, 'PGUP': 0x21, 'PGDN': 0x22, 'HOME': 0x24}        # Windows' numbers, from winuser.h
    one = Seat()
    for order, (name, command, number, place, later) in seat.KEYS.items():
        assert names[name] == number and windows.MapVirtualKeyW(number, 0) == place, name
        assert f'bind {name} "{command}"\n' in seat.LIST and (not order.startswith('watch') or order.split()[1] == command.split()[1])
        keyboard.keys.clear()
        assert seat.ask(('127.0.0.1', one.port), PASSWORD, order) == 'on'
        assert keyboard.keys == [(number, place, later, 0), (number, place, later | 2, 0)]                   # down and up again
    assert len(seat.KEYS) == len({key[0] for key in seat.KEYS.values()}) == seat.LIST.count('bind ') == 15
    one.end()


def test_the_list_of_keys_goes_into_the_games_folder_and_nothing_else_changes(installed):
    file = seat.write_list(str(installed))
    assert file == installed / 'citadel/cfg/multiwatch_observer.cfg' and file.read_text() == seat.LIST
    os.utime(file, (1, 1))
    seat.write_list(str(installed))
    assert file.stat().st_mtime == 1                                            # already right: not written again
    file.write_text('old')
    seat.write_list(str(installed))
    assert file.read_text() == seat.LIST
    assert sorted(f.name for f in installed.rglob('*') if f.is_file()) == ['autoexec.cfg', 'client.dll', 'multiwatch_observer.cfg']


def test_the_program_beside_the_game_says_what_to_do_and_answers(installed):
    surroundings = {**os.environ, 'MULTIWATCH_GAMES_PASSWORD': ''}
    process = subprocess.Popen([sys.executable, SEAT, '--port', '0', '--game', installed], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=surroundings)
    said = ''
    while 'Ready' not in said:
        said += (line := process.stdout.readline())
        assert line, process.communicate()
    port = re.search(r'port (\d+)', said)[1]
    assert '+exec multiwatch_observer' in said and (installed / 'citadel/cfg/multiwatch_observer.cfg').is_file()
    assert seat.ask(('127.0.0.1', int(port)), '', 'hello') in ('on', 'away')    # hello presses nothing
    second = subprocess.run([sys.executable, SEAT, '--port', port, '--game', installed], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20, env=surroundings)
    assert second.returncode == 3 and f'Port {port} is taken' in second.stderr
    process.kill()
    assert process.communicate()[1] == ''


def test_pictures_come_from_the_installed_game_if_there_is_one(monkeypatch):
    monkeypatch.setattr(seat.play, 'find_game', lambda settings: 'D:/Deadlock/game')
    assert (games.installed(''), games.installed('E:/other')) == ('D:/Deadlock/game', 'E:/other')
    monkeypatch.setattr(seat.play, 'find_game', lambda settings: (_ for _ in ()).throw(seat.play.Problem('not found')))
    assert games.installed('') == ''


def test_a_missing_game_is_told(tmp_path):
    done = subprocess.run([sys.executable, SEAT, '--game', tmp_path], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20, env={**os.environ, 'MULTIWATCH_GAMES_PASSWORD': ''})
    assert done.returncode == 3 and 'Deadlock was not found' in done.stderr


def test_other_web_pages_are_refused(two):
    page, left, right = two
    for headers in {'Host': f'evil.example:{page.port}'}, {'Origin': 'http://evil.example'}, {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Purpose': 'prefetch'}:
        for path in '/', '/state', '/events', '/do/1/next':
            assert page.ask(path, **headers)[0] == 403, (path, headers)
    assert left.orders == []


def test_page_is_served_with_strict_headers(two):
    status, headers, text = two[0].ask('/')
    assert status == 200 and text.startswith('<!doctype html>')
    for tag in 'script', 'style':
        [part] = re.findall(f'<{tag}>(.*?)</{tag}>', text, re.S)
        assert f"{tag}-src 'sha256-{base64.b64encode(hashlib.sha256(part.encode()).digest()).decode()}'" in headers['Content-Security-Policy']
    assert not re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|new Function', text) and not re.search(r'<[^>]*\s(style|on[a-z]+)=', text.split('<script>')[0])


@pytest.mark.parametrize('text, meant', [('192.168.1.21', ('', ('192.168.1.21', 29001))), ('Left=192.168.1.21', ('Left', ('192.168.1.21', 29001))),
                                         ('My PC = 2=pc-2.lan:29005', ('My PC = 2', ('pc-2.lan', 29005)))])
def test_addresses(text, meant):
    assert games.address(text) == meant


@pytest.mark.parametrize('text', ['127.0.0.1:', ':29001', '127.0.0.1:0', '127.0.0.1:65536', '127.0.0.1:x', 'Left=', '', 'two words', '1.2.3.4/5'])
def test_address_that_makes_no_sense_is_refused(text):
    with pytest.raises(games.argparse.ArgumentTypeError):
        games.address(text)
