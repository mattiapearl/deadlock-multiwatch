"""Checks of Multiwatch Live, the other views from games of their own:  python -m pytest tests/test_live.py

The programs are the real ones. There is no game, browser or second computer here: stand-ins take their places."""
import contextlib, http.client, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
from types import SimpleNamespace
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'live'), str(ROOT)]
import browser, build, game, link, live, picture, play, second, wire
from test_offline import STOCK, apart

CODE = 'ABCD-EFGH-JKLM'
SHOWN = dict(seat=1, shows=4, of=12, who=[11, 12, 21, 22])


def wait(true, seconds=5):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(.01)
    return bool(true())


# ---- between the PCs ----------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def main(monkeypatch):
    monkeypatch.setattr(wire, 'WAIT', .3)
    monkeypatch.setattr(wire, 'FRESH', .4)
    server = wire.Main(CODE, port=0, address='127.0.0.1', limit=2)
    server.port = server.server.server_address[1]
    yield server
    server.close()


def call(main, key='a', code=CODE, name='PC'):
    return wire.Call('127.0.0.1', code, name, key, main.port)


def test_a_code_is_long_and_easy_to_read_out():
    codes = {wire.new_code() for _ in range(200)}
    assert len(codes) == 200 and all(len(wire.plain(code)) == 12 and not set('IO01') & set(code) for code in codes)


def test_the_code_may_be_typed_without_dashes_and_in_small_letters(main):
    assert call(main, code='abcdefgh jklm').ask('/say', **SHOWN) == {}


def test_the_main_pc_knows_what_a_seat_shows(main):
    call(main, name='Observer 2').ask('/say', **SHOWN)
    seat = main.seats['a']
    assert (seat.name, seat.told, seat.here()) == ('Observer 2', SHOWN, True)


def test_a_wrong_code_is_refused_and_makes_no_seat(main):
    with pytest.raises(wire.Refused):
        call(main, code='ABCD-EFGH-JKLN').ask('/say', **SHOWN)
    assert main.seats == {}


def test_a_message_cannot_be_sent_twice_or_changed(main):
    line = http.client.HTTPConnection('127.0.0.1', main.port, timeout=5)
    line.request('GET', '/hello')
    session = json.loads(line.getresponse().read())['session']

    def send(body, count, signed):
        line.request('POST', '/say', body, {'X-Session': session, 'X-Count': str(count), 'X-Sign': wire.sign(CODE, session, count, '/say', signed)})
        reply = line.getresponse()
        reply.read()
        return reply.status
    body = json.dumps({'name': 'PC', 'id': 'a', **SHOWN}).encode()
    assert [send(body, 1, body), send(body, 1, body), send(body.replace(b'4', b'5'), 2, body), send(body, 3, body)] == [200, 403, 403, 200]


def test_a_foreign_main_pc_is_noticed(main, monkeypatch):
    line = call(main)
    line.ask('/say', **SHOWN)
    main.code = 'ABCD-EFGH-JKLN'                                                # answers, but cannot sign
    with pytest.raises(wire.Refused):
        line.ask('/say', **SHOWN)


def test_nobody_there_is_an_error_of_the_connection():
    with pytest.raises(OSError):
        wire.Call('127.0.0.1', CODE, 'PC', 'a', port=9).ask('/say')


def test_an_order_arrives_at_once(main):
    line, got = call(main), []
    version = line.ask('/hear', version=-1)['version']
    thread = threading.Thread(target=lambda: got.append(line.ask('/hear', version=version)), daemon=True)
    thread.start()
    time.sleep(.05)
    began = time.monotonic()
    main.seats['a'].want(watch=7)
    thread.join(5)
    assert got[0]['watch'] == 7 and time.monotonic() - began < .2


def test_a_seat_that_only_asks_for_orders_is_not_there(main):
    line = call(main)
    line.ask('/say', **SHOWN)
    for _ in range(2):
        line.ask('/hear', version=main.seats['a'].version)                      # waits for .3 seconds each
    assert not main.seats['a'].here()


def test_two_pcs_with_the_same_name_are_two_seats(main):
    for key in 'ab':
        call(main, key).ask('/say', **SHOWN)
    assert [seat.name for seat in main.seats.values()] == ['PC', 'PC']


def test_a_full_house_refuses_one_more(main):
    for key in 'ab':
        call(main, key).ask('/say', **SHOWN)
    with pytest.raises(wire.Refused, match='no window left'):
        call(main, 'c').ask('/say', **SHOWN)


def test_a_new_seat_takes_the_place_of_one_that_is_gone(main):
    call(main, 'a').ask('/say', **SHOWN)
    time.sleep(.45)
    for key in 'bc':
        call(main, key).ask('/say', **SHOWN)
    assert list(main.seats) == ['c', 'b']                                       # b keeps the second place: the page that receives the pictures counts them


def test_strange_values_in_a_report_are_left_out(main):
    call(main).ask('/say', seat=1, shows='4', of=None, who=[1, 'x'], more=5)
    assert main.seats['a'].told == {'seat': 1, 'who': []}


def test_an_answer_to_an_old_question_for_a_picture_does_not_count(main):
    line = call(main)
    line.ask('/say', **SHOWN)
    seat, got = main.seats['a'], []
    thread = threading.Thread(target=lambda: got.append(seat.next_offer()), daemon=True)
    thread.start()
    assert wait(lambda: seat.orders['need'] == 1)
    for number in 0, 1:
        line.ask('/say', offer={'number': number, 'sdp': f'offer {number}'})
    thread.join(5)
    assert got == [{'number': 1, 'sdp': 'offer 1'}]


@pytest.mark.parametrize('size, status', [('x', 400), ('-1', 413), (str(1 << 20), 413)])
def test_a_wrong_size_is_refused_before_anything_is_read(main, size, status):
    line = http.client.HTTPConnection('127.0.0.1', main.port, timeout=5)
    line.putrequest('POST', '/say')
    line.putheader('Content-Length', size)
    line.putheader('X-Count', '1')
    line.endheaders()
    assert line.getresponse().status == status


# ---- the script of the views in live mode --------------------------------------------------------------------------------------------------

@pytest.fixture
def ui():
    """runs the script for Multiwatch Live as the game would; for the functions see the end of panorama.js"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')

    def run(code, settings={}):
        settings = {**settings, 'window': {'guide': False, **settings.get('window', {})}}
        code = '\n'.join([(ROOT / 'tests/panorama.js').read_text(encoding='utf-8'), 'const out = [];', build.script(settings, STOCK, True),
                          f'wait(1.2); {code}; wait(1.2); console.log(JSON.stringify(out));'])
        r = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return run


@pytest.mark.parametrize('pressed, windows', [('f5', 0), ('f6', 1), ('f9', 2), ('f10', 5), ('f11', 5)])
def test_every_setup_has_windows_and_no_split_screen(ui, pressed, windows):
    shown = ui(f"key('{pressed}'); out.push(...views().map((v) => v.place))")
    assert len(shown) == windows and all(x >= 0 and y >= 0 and x + w <= 1920 and y + h <= 1080 for x, y, w, h in shown) and apart(shown)


def test_there_are_no_keys_for_what_only_the_changed_game_can_do(ui):
    normal, keys = build.choices({})['keys'], ui("out.push(...Object.keys(world.keys))")
    gone = {normal[name].lower() for name in ('split', 'sound', 'hud')} | {'f8'}
    assert not gone & set(keys) and {normal[name].lower() for name in ('toggle', 'next', 'options', 'camera')} <= set(keys)


def test_the_free_camera_is_always_the_one_of_the_main_view(ui):
    commands, free = ui("key('t'); world.commands.length = 0; key('f'); out.push(world.commands, root.children.map((w) => w.GetAttributeInt('mw_free', 0)))")
    assert 'spec_mode 4' in commands and not any(free)


def test_the_options_leave_out_what_does_not_exist(ui):
    tabs, texts = ui("""key('o'); const tabs = find('MwOptions').FindChildrenWithClassTraverse('MwTab');
        out.push(tabs.filter((t) => t.visible).map((t) => t.text || t.GetChild(0)?.text)); fire(tabs[1]); wait(0.3); out.push(find('MwOptions').all().map((p) => p.text).filter(Boolean))""")
    assert 'Scenes' in tabs and 'Player' not in tabs
    assert [text for text in texts if text in ('Split screen', 'Sound from', 'Show them as')] == []
    assert not any('frame rate' in text for text in texts if 'Nothing about' not in text)


def test_a_setup_of_the_user_with_a_split_screen_is_a_window_setup(ui):
    setups = [{'name': 'Mine', 'key': 'f7', 'split': True, 'views': [{}, {}, {}]}]
    assert len(ui("key('f7'); out.push(...views())", {'setups': setups})) == 2


def built(monkeypatch, tmp_path, kept):
    """the script of the main game as build.build writes it; stand-ins take the place of Valve's files and of the tools that need them"""
    nothing = lambda *_, **__: None
    monkeypatch.setattr(build, 'extract', nothing)
    monkeypatch.setattr(build, 'mkres', SimpleNamespace(script=nothing, style=nothing))
    monkeypatch.setattr(build, 'subprocess', SimpleNamespace(run=nothing, DEVNULL=-3))
    monkeypatch.setattr(build, 'layout', lambda *_: STOCK)
    monkeypatch.delenv('MW_DEV', raising=False)
    (tmp_path / 'settings.json').write_text(json.dumps({'window': {'guide': False}}), encoding='utf-8')
    build.build(tmp_path, tmp_path / 'settings.json', tmp_path / 'out', live='main', kept=kept)
    return (tmp_path / 'out/multiwatch.js').read_text(encoding='utf-8')


def main_game(script, code):
    """runs that script with a spectator in the match; returns [what the code put into out, what the game printed]"""
    before = ("const out = [], printed = []; delete root.attributes.mw_saved; hud.AddClass('TeamSpectator'); root.attributes.mw_blocked = 1;"
              " $.Msg = (t) => printed.push(t); $.Warning = (t) => { throw new Error(t); };")
    full = '\n'.join([(ROOT / 'tests/panorama.js').read_text(encoding='utf-8'), before, script, f'wait(1.2); {code}; wait(1.2); console.log(JSON.stringify([out, printed]));'])
    r = subprocess.run(['node', '-'], input=full, capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_kept_choices_come_back(tmp_path, monkeypatch):
    """what the game printed the last time is in front of the script of the next start"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')
    look = 'out.push(views().map((v) => v.place), root.attributes.mw_saved)'
    (first, _), printed = main_game(built(monkeypatch, tmp_path, ''), f"key('f9'); wait(1.2); {look}")
    reports = link.Reports(tmp_path / 'folder')
    for line in printed:
        reports.take(b'12/29 10:00:00 [PanoramaScript] ' + line.rstrip('\n').encode())
    (tmp_path / 'folder/citadel/cfg').mkdir(parents=True)
    monkeypatch.setattr(link, 'Reports', lambda folder: reports)
    monkeypatch.setattr(live, 'picture', SimpleNamespace(pump=lambda: None))
    rounds = iter([True, False])
    live.run(tmp_path / 'folder', SimpleNamespace(seats=lambda: []), lambda: next(rounds), lambda: None)
    kept = (tmp_path / 'folder' / play.WINDOWS).read_text(encoding='utf-8')
    (again, saved), _ = main_game(built(monkeypatch, tmp_path, kept), look)
    assert len(first) == 2 and again == first and saved == kept


# ---- what the games print and what they are told --------------------------------------------------------------------------------------------

def logged(text, stamp='12/29 10:00:00 [PanoramaScript] '):
    return f'{stamp}[mwl] {text}\n'.encode()


@pytest.fixture
def clock(monkeypatch):
    """the time of link.py and live.py, moved by hand"""
    now = [1000.0]
    stand_in = SimpleNamespace(monotonic=lambda: now[0], sleep=time.sleep)
    monkeypatch.setattr(link, 'time', stand_in)
    monkeypatch.setattr(live, 'time', stand_in)
    return now


@pytest.fixture
def game_log(tmp_path):
    path = tmp_path / link.LOG
    path.parent.mkdir(parents=True)

    def write(data, mode='ab'):
        with open(path, mode) as f:
            f.write(data)
    return write


def test_a_line_of_the_add_on_is_the_report(tmp_path, game_log):
    game_log(logged('{"seat": 1}') + logged('{"seat": 2}').replace(b'\n', b'\r\n'))
    assert link.Reports(tmp_path).read() == {'seat': 2}


@pytest.mark.parametrize('stamp', ['12/29 10:00:00 [All Chat] Bob: ', '12/29 10:00:00 [All Chat] Bob: 12/29 10:00:00 [PanoramaScript] ', ''])
def test_a_line_that_a_player_faked_is_not_taken(tmp_path, game_log, stamp):
    game_log(logged('{"seat": 1}', stamp))
    assert link.Reports(tmp_path).read() == {}


def test_half_a_line_is_completed_by_the_next_read(tmp_path, game_log):
    reports, line = link.Reports(tmp_path), logged('{"seat": 1}')
    game_log(line[:30])
    assert reports.read() == {}
    game_log(line[30:])
    assert reports.read() == {'seat': 1}


def test_a_log_that_starts_again_is_read_from_its_beginning(tmp_path, game_log):
    reports = link.Reports(tmp_path)
    game_log(logged('{"seat": 1, "padding": "xxxxxxxxxxxxxxxxxxxx"}') + b'half a li')
    reports.read()
    game_log(logged('{"seat": 2}'), 'wb')
    assert reports.read() == {'seat': 2}


def test_without_a_log_there_is_no_report(tmp_path):
    assert link.Reports(tmp_path).read() == {}


def test_a_report_is_gone_after_the_silence(tmp_path, game_log, clock):
    reports = link.Reports(tmp_path)
    game_log(logged('{"seat": 1}'))
    assert reports.read() == {'seat': 1}
    clock[0] += link.SILENT
    assert reports.read() == {}


def pieces(*parts):
    reports = link.Reports('nowhere')
    for n, of, piece in parts:
        reports.take(logged(json.dumps({'keep': [n, of, piece]})).rstrip())
    return reports


def test_the_pieces_of_the_kept_setup_are_joined():
    assert pieces((1, 3, 'a'), (2, 3, 'b'), (3, 3, 'c')).kept == 'abc'


@pytest.mark.parametrize('order', [[(2, 2, 'b'), (1, 2, 'a')], [(1, 3, 'a'), (3, 3, 'c')], [(2, 2, 'b')], [(1, 2, 'a')]])
def test_an_incomplete_kept_setup_is_not_taken(order):
    assert pieces(*order).kept == ''


def test_an_interrupted_series_is_forgotten_when_a_new_one_starts():
    assert pieces((1, 3, 'a'), (2, 3, 'b'), (1, 2, 'x'), (2, 2, 'y')).kept == 'xy'


@pytest.mark.parametrize('text', ['{', '{]}', '{"a": }', '{"a": 1} {"b": 2}', '{"a": "\xff"}'])
def test_bad_json_is_left_out(text):
    reports = link.Reports('nowhere')
    reports.take(b'12/29 10:00:00 [PanoramaScript] [mwl] ' + text.encode('latin-1'))
    assert reports.last == {}


@pytest.mark.parametrize('text', ['{"keep": 5}', '{"keep": [1]}', '{"keep": [1, 1, 7]}'])
def test_wrong_types_in_a_line_never_raise(text):
    link.Reports('nowhere').take(logged(text).rstrip())


def test_places_are_scaled_from_the_interface_to_the_window():
    report = {'size': [1920, 1080], 'main': [[3, 192, 108, 480, 270, 1], [4, 0, 0, 100, 100, 0]]}
    assert link.places(report, (100, 50, 960, 540)) == [(3, 196, 104, 240, 135, True), (4, 100, 50, 50, 50, False)]


@pytest.mark.parametrize('report', [{}, {'size': [0, 0], 'main': [[1, 2, 3, 4, 5, 1]]}, {'size': [1920, 1080]}])
def test_a_report_without_size_or_views_has_no_places(report):
    assert link.places(report, (0, 0, 100, 100)) == []


@pytest.mark.parametrize('report', [{'size': [100, 100], 'main': [[1, 2]]}, {'size': 5}])
def test_strange_entries_have_no_place(report):
    assert link.places(report, (0, 0, 100, 100)) == []


def ordered(folder):
    return (folder / link.ORDER).read_text(encoding='ascii')


def test_the_order_holds_only_the_wanted_player_number(tmp_path):
    assert link.order(tmp_path, 7) and ordered(tmp_path) == 'citadel_spectate_topbar_player 7\n'
    assert link.order(tmp_path, 0) and ordered(tmp_path).startswith('//')


@pytest.mark.parametrize('player', ['7; quit', 'quit'])
def test_nothing_but_a_number_gets_into_the_order(tmp_path, player):
    with pytest.raises(ValueError):
        link.order(tmp_path, player)
    assert not (tmp_path / link.ORDER).exists()


@pytest.fixture
def locked(monkeypatch):
    """while locked[0] is true, the game is reading the order file and it cannot be replaced"""
    state, real = [True], os.replace

    def replace(a, b):
        if state[0]:
            raise PermissionError
        real(a, b)
    monkeypatch.setattr(link, 'os', SimpleNamespace(replace=replace))
    return state


def seated(folder, shows):
    """a second game that says what it shows"""
    second_game = link.Second(folder)
    second_game.reports = SimpleNamespace(read=lambda: {'seat': 1, 'shows': shows[0], 'of': 12} if shows[0] is not None else {})
    return second_game


def test_an_order_that_could_not_be_written_is_tried_again(tmp_path, locked):
    one = seated(tmp_path, [1])
    assert link.order(tmp_path, 3) is False
    one.watch(3)
    assert one.asked == 0
    locked[0] = False
    one.watch(3)
    assert one.asked == 3 and ordered(tmp_path).endswith(' 3\n')


@pytest.mark.parametrize('wanted', [0, 13])
def test_a_cancelled_order_does_not_stay(tmp_path, wanted):
    one = seated(tmp_path, [1])
    one.watch(3)
    one.watch(wanted)
    assert one.asked == 0 and ordered(tmp_path).startswith('//')


def test_a_changed_order_replaces_the_old_one(tmp_path):
    one = seated(tmp_path, [1])
    one.watch(3)
    one.watch(5)
    assert ordered(tmp_path) == 'citadel_spectate_topbar_player 5\n'


def test_an_order_that_had_its_effect_is_taken_back(tmp_path):
    shows = [1]
    one = seated(tmp_path, shows)
    assert one.watch(3) is False
    shows[0] = 3
    assert one.watch(3) is True and ordered(tmp_path).startswith('//')


def test_a_game_that_prints_nothing_any_more_loses_its_order(tmp_path, game_log, clock):
    one = link.Second(tmp_path)
    game_log(logged('{"seat": 1, "shows": 1, "of": 12}'))
    one.watch(3)
    assert one.asked == 3
    clock[0] += link.SILENT
    one.watch(3)
    assert one.asked == 0 and ordered(tmp_path).startswith('//')


# ---- the main PC ------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('a, b, same', [([], [1, 2], True), ([1, 2], [], True), ([0, 0], [1, 2], True), ([1, 2], [1, 9], True), ([1, 2], [9, 2], True),
                                        ([1, 2], [8, 9], False), ([1, 0], [8, 0], False), ([1, 2], [1, 2, 3, 4], False), ([1, 2, 3, 4], [1, 2, 8, 9], False)])
def test_the_same_match_has_the_same_cards(a, b, same):
    assert live.same_match(a, b) is same


def test_one_unknown_card_speaks_against_nothing():
    assert live.same_match([1, 2, 0, 0], [1, 2, 3, 4])


def a_seat(here=True, **told):
    seat = wire.Seat('PC')
    seat.told, seat.heard = told, time.monotonic() + 600 if here else 0
    return seat


@pytest.mark.parametrize('here, told, how', [(False, {'seat': 1}, live.GONE), (True, {'seat': 0}, live.LOBBY), (True, {'seat': 1, 'who': [8, 9]}, live.OTHER),
                                             (True, {'seat': 1, 'who': [1, 2]}, live.READY)])
def test_the_state_of_a_seat(here, told, how):
    assert live.state(a_seat(here, **told), [1, 2]) == how


@pytest.mark.parametrize('here, seat, player', [(True, 1, 4), (True, 0, 0), (False, 1, 0)])
def test_a_seat_shows_a_player_only_from_the_spectator_slot(here, seat, player):
    assert live.shows(a_seat(here, seat=seat, shows=4)) == player


def test_a_seat_keeps_its_player_when_windows_swap():
    one, two = a_seat(), a_seat()
    assert live.share([2, 1], {1: one, 2: two}, [one, two]) == {1: one, 2: two}


def test_a_seat_that_shows_the_wanted_player_gets_him():
    one, two = a_seat(seat=1, shows=9), a_seat(seat=1, shows=4)
    assert live.share([4], {}, [one, two]) == {4: two}


def test_an_earlier_window_does_not_take_the_seat_that_shows_a_later_one():
    one, two = a_seat(seat=1, shows=2), a_seat(seat=1, shows=0)
    assert live.share([1, 2], {}, [one, two]) == {2: one, 1: two}


def test_fewer_seats_than_views_serve_the_first_views_and_none_twice():
    one, two = a_seat(), a_seat()
    assert live.share([1, 2, 3], {}, [one, two]) == {1: one, 2: two}


def test_a_seat_or_player_that_is_gone_is_let_go():
    one, two = a_seat(), a_seat()
    assert live.share([2], {1: one, 2: two}, [one]) == {2: one}


@pytest.fixture
def received(monkeypatch, clock):
    """live.Received with stand-ins for the screen, the page and the pictures, and one seat that shows player 4"""
    made = SimpleNamespace(pictures=[], closed=[], covered=False)

    class Picture:
        def __init__(self, source):
            self.shown = None
            made.pictures.append(self)

        def show(self, *place, **how):
            self.shown = place, how

        def hide(self):
            self.shown = None

        def close(self):
            made.closed.append(self)

    monkeypatch.setattr(live, 'user', SimpleNamespace(GetSystemMetrics=lambda _: 100))
    monkeypatch.setattr(live, 'browser', SimpleNamespace(Page=lambda *_: SimpleNamespace(window=5, close=lambda: made.closed.append('page'))))
    monkeypatch.setattr(live, 'picture', SimpleNamespace(area=lambda window: (0, 0, 1000, 600), Picture=Picture))
    monkeypatch.setattr(live, 'on_top', lambda *_: not made.covered)
    seat = a_seat(seat=1, shows=4)
    one = live.Received(SimpleNamespace(seats={'a': seat}))
    one.hear(said(1))
    clock[0] += 1
    return SimpleNamespace(one=one, seat=seat, made=made, clock=clock)


def said(at, live_=True, number=0, x=0):
    """what the receiving page reports: one picture below a title bar of 100"""
    return {'at': at, 'w': 1000, 'h': 500, 'cells': [{'x': x, 'y': 0, 'w': 500, 'h': 250, 'live': live_, 'number': number}]}


def test_the_part_of_a_picture_is_measured_in_the_pages_window(received):
    assert received.one.part(0) == pytest.approx((0, 1 / 6, .5, 350 / 600))


@pytest.mark.parametrize('state', [said(2, live_=False), said(2, number=7)])
def test_there_is_no_part_unless_the_page_says_that_it_lives(received, state):
    received.one.hear(state)
    assert received.one.part(0) is None


def test_a_picture_that_has_just_moved_has_no_part(received):
    received.one.hear(said(2, x=100))
    assert received.one.part(0) is None
    received.clock[0] += 1
    assert received.one.part(0)


def test_an_older_state_that_arrives_late_is_ignored(received):
    received.one.hear(said(3))
    received.one.hear(said(2, live_=False))
    assert received.one.part(0)


FRAME = (4, 10, 20, 300, 200, True)


def shown(received, frame=FRAME):
    """places the frame twice, with the time for a change of player between"""
    received.one.place(0, frame, 77)
    received.clock[0] += 1
    received.one.place(0, frame, 77)
    return [p.shown for p in received.made.pictures]


def test_the_picture_is_laid_over_the_frame_of_its_player(received):
    assert shown(received) == [((10, 20, 300, 200), {'part': received.one.part(0), 'over': 77})]


@pytest.mark.parametrize('frame', [None, (4, 10, 20, 300, 200, False), (5, 10, 20, 300, 200, True)])
def test_the_picture_hides_when_there_is_nothing_to_show(received, frame):
    shown(received)
    received.one.place(0, frame, 77)
    assert received.made.pictures[0].shown is None


def test_the_picture_hides_when_something_lies_over_the_frame(received):
    shown(received)
    received.made.covered = True
    received.one.place(0, FRAME, 77)
    assert received.made.pictures[0].shown is None


def test_a_change_of_player_waits_before_it_is_shown(received):
    received.one.place(0, FRAME, 77)
    assert received.made.pictures == []


def test_close_closes_the_pictures_and_the_page(received):
    shown(received)
    received.one.close()
    assert received.made.closed == [received.made.pictures[0], 'page']


@pytest.mark.parametrize('covered, free', [(None, True), ((110, 70), False), ((108, 58), False), ((500, 500), True)])
def test_a_frame_is_on_top_only_if_all_its_points_are(monkeypatch, covered, free):
    monkeypatch.setattr(live, 'user', SimpleNamespace(WindowFromPoint=lambda p: 2 if (p.x, p.y) == covered else 1, GetAncestor=lambda window, _: window))
    assert live.on_top(1, 100, 50, 20, 40) is free


def network(monkeypatch, found, way=None):
    """stand-in for socket: these addresses, and the one that connections use (None: no way out)"""
    class Socket(contextlib.AbstractContextManager):
        def __init__(self, *_):
            pass

        def connect(self, to):
            if not way:
                raise OSError

        def getsockname(self):
            return way, 0

        def __exit__(self, *_):
            pass
    monkeypatch.setattr(play, 'socket', SimpleNamespace(socket=Socket, AF_INET=2, SOCK_DGRAM=2, gethostname=lambda: 'pc', gethostbyname_ex=lambda _: ('pc', [], list(found))))
    return play.addresses()


def test_the_home_addresses_come_with_the_used_one_first(monkeypatch):
    found = ['127.0.0.1', '10.0.0.2', '172.32.0.1', '8.8.8.8', '172.20.0.3', '192.168.1.20']
    assert network(monkeypatch, found, '192.168.1.20') == ['192.168.1.20', '10.0.0.2', '172.20.0.3']


def test_without_a_way_out_every_home_address_is_offered(monkeypatch):
    assert network(monkeypatch, ['10.0.0.2', '192.168.1.20']) == ['10.0.0.2', '192.168.1.20']


def test_without_home_addresses_the_others_are_offered(monkeypatch):
    assert network(monkeypatch, ['100.64.0.5']) == ['100.64.0.5']


@pytest.mark.parametrize('found, expected', [(['10.0.0.2', '10.0.0.2'], ['10.0.0.2']), (['127.0.0.1', '100.64.0.5'], ['100.64.0.5'])])
def test_addresses_have_no_duplicates_and_no_loopback(monkeypatch, found, expected):
    assert network(monkeypatch, found) == expected


# ---- the pictures -----------------------------------------------------------------------------------------------------------------------------

def stack(monkeypatch, *windows):
    """stand-ins for user32 and dwmapi; windows: from the highest to the lowest. Returns what was called"""
    calls = []

    def size(_, ref):
        ref._obj.w, ref._obj.h = 1000, 600
        return 0

    def update(_, ref):
        p = ref._obj
        calls.append(('cut', (p.part.left, p.part.top, p.part.right, p.part.bottom), (p.to.right, p.to.bottom), p.opacity))
        return 0
    monkeypatch.setattr(picture, 'user', SimpleNamespace(GetWindow=lambda w, _: windows[windows.index(w) - 1] if windows.index(w) else None,
                                                         SetWindowPos=lambda *a: calls.append(('place', *a[2:6]))))
    monkeypatch.setattr(picture, 'dwm', SimpleNamespace(DwmQueryThumbnailSourceSize=size, DwmUpdateThumbnailProperties=update))
    return calls


@pytest.mark.parametrize('window, other, higher', [(1, 3, True), (3, 1, False), (2, 2, True)])
def test_which_window_is_higher(monkeypatch, window, other, higher):
    stack(monkeypatch, 1, 2, 3)
    assert picture.above(window, other) is higher


def a_picture():
    one = object.__new__(picture.Picture)                                       # without creating a window
    one.window, one.source, one.thumbnail, one.state = 1, 9, None, None
    return one


def test_a_picture_shows_the_part_of_its_source(monkeypatch):
    calls = stack(monkeypatch, 1, 2)
    a_picture().show(10, 20, 300, 200, part=(.1, .5, .5, 1), over=2)
    assert calls == [('place', 10, 20, 300, 200), ('cut', (100, 300, 500, 600), (300, 200), 255)]


@pytest.mark.parametrize('windows, again', [((1, 2), 0), ((2, 1), 2)])
def test_an_unchanged_picture_is_placed_again_only_below_its_window(monkeypatch, windows, again):
    calls = stack(monkeypatch, *windows)
    one = a_picture()
    one.show(10, 20, 300, 200, over=2)
    calls.clear()
    one.show(10, 20, 300, 200, over=2)
    assert len(calls) == again


# ---- the pages in the browser -----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def pages():
    served = browser.Pages({'view': ('view', 'Title', 'Text', {'twice': lambda data: {'got': data.get('n', 0) * 2}})})
    yield served
    served.close()


def fetch(pages, path=None, method='GET', body=None, **headers):
    """path: below the secret address unless it starts with /"""
    port = pages.server.server_port
    secret = pages.address.rsplit('/', 1)[1]
    path = f'/{secret}/view/' if path is None else path.replace('SECRET', secret)
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    connection.request(method, path, body, {name: value.replace('PORT', str(port)) for name, value in headers.items()})
    answer = connection.getresponse()
    result = answer.status, answer.getheader('Content-Security-Policy'), answer.read()
    connection.close()
    return result


ORIGIN = 'http://127.0.0.1:PORT'


@pytest.mark.parametrize('path', [None, '/SECRET/view/view.js', '/SECRET/view/common.js', '/SECRET/view/page.css'])
def test_the_right_address_serves_the_page(pages, path):
    status, rules, body = fetch(pages, path)
    assert status == 200 and rules == browser.RULES and body


@pytest.mark.parametrize('path, headers', [('/wrong/view/', {}), ('/SECRET/other/', {}), ('/SECRET/view/send.js', {}), ('/SECRET/view/../browser.py', {}),
                                           ('/SECRET/view', {}), (None, {'Host': 'evil.example:PORT'}), (None, {'Host': 'localhost:PORT'})])
def test_everything_else_is_refused(pages, path, headers):
    assert fetch(pages, path, **headers)[:2] == (404, browser.RULES)


def test_a_question_of_the_own_page_is_answered(pages):
    status, rules, body = fetch(pages, '/SECRET/view/twice', 'POST', '{"n": 4}', Origin=ORIGIN)
    assert (status, rules, json.loads(body)) == (200, browser.RULES, {'got': 8})


@pytest.mark.parametrize('path, headers', [('/SECRET/view/twice', {'Origin': 'http://evil.example'}), ('/SECRET/view/twice', {}),
                                           ('/SECRET/view/twice', {'Origin': ORIGIN, 'Host': 'evil.example'}), ('/wrong/view/twice', {'Origin': ORIGIN}),
                                           ('/SECRET/view/other', {'Origin': ORIGIN})])
def test_a_foreign_question_is_refused(pages, path, headers):
    assert fetch(pages, path, 'POST', '{}', **headers)[:2] == (404, browser.RULES)


def test_a_question_that_is_no_json_is_refused(pages):
    assert fetch(pages, '/SECRET/view/twice', 'POST', '{', Origin=ORIGIN)[:2] == (400, browser.RULES)


@pytest.mark.parametrize('opens', [True, False])
def test_the_temporary_profile_is_gone_afterwards(tmp_path, monkeypatch, opens):
    started = []

    def popen(arguments, **_):
        profile = Path(next(a for a in arguments if a.startswith('--user-data-dir=')).split('=', 1)[1])
        (profile / 'Cache').mkdir()
        started.append(profile)
        return SimpleNamespace(terminate=lambda: None, wait=lambda: 0, poll=lambda: None if opens else 1)
    monkeypatch.setattr(browser.tempfile, 'tempdir', str(tmp_path))
    monkeypatch.setattr(browser, 'program', lambda: 'no-browser.exe')
    monkeypatch.setattr(browser, 'subprocess', SimpleNamespace(Popen=popen, STARTUPINFO=lambda **_: None, STARTF_USESHOWWINDOW=1, DEVNULL=-3))
    monkeypatch.setattr(browser, 'picture', SimpleNamespace(reveal=lambda _: 5 if opens else None))
    if opens:
        page = browser.Page('view', 'Title', 'Text', (10, 10), {})
        assert started[0].is_dir()
        page.close()
    else:
        with pytest.raises(play.Problem):
            browser.Page('view', 'Title', 'Text', (10, 10), {})
    assert started[0].parent == tmp_path and not started[0].exists()


# ---- starting a game --------------------------------------------------------------------------------------------------------------------------

def test_the_game_writes_a_log_and_keeps_vac(tmp_path):
    words = game.command(tmp_path, [], (2560, 1440))
    assert {'-condebug', '-novconsole', '-noborder'} <= set(words) and '-insecure' not in words


def test_a_seat_is_no_higher_than_asked_and_own_window_options_win(tmp_path):
    assert game.command(tmp_path, [], (2560, 1440), 1080)[-4:] == ['-w', '1920', '-h', '1080']
    assert '-noborder' not in game.command(tmp_path, ['-w', '800'], (2560, 1440))


@pytest.fixture
def no_start(monkeypatch):
    """game.start up to the start itself, which only notes the command"""
    started = []
    monkeypatch.setattr(game, 'in_this_session', lambda: False)
    monkeypatch.setattr(play, 'wait_for_steam', lambda: None)
    monkeypatch.setattr(play, 'user_settings', lambda folder: folder / 'settings')
    monkeypatch.setattr(game, 'ctypes', SimpleNamespace(WinDLL=lambda _: SimpleNamespace(GetSystemMetrics=lambda _: 1000)))
    monkeypatch.setattr(game, 'subprocess', SimpleNamespace(Popen=lambda words, **_: started.append(words), DEVNULL=-3, DETACHED_PROCESS=8))
    return started


@pytest.mark.parametrize('settings', [{'start_options': '-insecure'}, {'live_main_options': '-dev -insecure'}])
def test_a_start_with_insecure_is_refused(tmp_path, no_start, settings):
    with pytest.raises(play.Problem, match='-insecure'):
        game.start(settings, tmp_path, 'main')
    assert no_start == []


def test_insecure_in_capitals_is_refused_too(tmp_path, no_start):
    with pytest.raises(play.Problem):
        game.start({'start_options': '-Insecure'}, tmp_path, 'main')


@pytest.mark.parametrize('written, read', [(None, {}), ('{', {}), ('[1]', {}), ('{"code": "x"}', {'code': 'x'})])
def test_kept_values_that_cannot_be_read_are_none(tmp_path, monkeypatch, written, read):
    monkeypatch.setattr(game, 'KEPT', tmp_path / 'live.json')
    if written:
        game.KEPT.write_text(written, encoding='utf-8')
    assert game.kept() == read


def test_keeping_adds_to_what_is_there(tmp_path, monkeypatch):
    monkeypatch.setattr(game, 'KEPT', tmp_path / 'live.json')
    game.keep(code='x')
    game.keep(address='y')
    assert game.kept() == {'code': 'x', 'address': 'y'}


def test_the_copy_of_the_settings_has_no_full_screen(tmp_path, monkeypatch):
    monkeypatch.setattr(play, 'user_settings', lambda folder: folder)
    video = tmp_path / 'cfg/video.txt'
    video.parent.mkdir()
    video.write_bytes(b'"setting.fullscreen"\t\t"1"\r\n"setting.coop_fullscreen"\t\t"1"\r\n')
    assert game.own_settings(tmp_path) == tmp_path
    assert video.read_bytes() == b'"setting.fullscreen"\t\t"0"\r\n"setting.coop_fullscreen"\t\t"1"\r\n'


def test_the_settings_are_read_with_a_mark_at_the_start(tmp_path, monkeypatch):
    monkeypatch.setattr(play, 'settings_file', tmp_path / 'settings.json')
    play.settings_file.write_text('{"folder": "x"}', encoding='utf-8-sig')
    assert game.settings() == {'folder': 'x'}
    play.settings_file.write_text('{"folder": "C:\\x"}', encoding='utf-8')
    with pytest.raises(play.Problem, match='settings.json'):
        game.settings()


# ---- the second game's program ----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def seat_link(tmp_path, monkeypatch):
    """second.Link without its thread and without a main PC; the orders are set by hand, what it says is noted"""
    lifted = []
    monkeypatch.setattr(second, 'threading', SimpleNamespace(Thread=lambda **_: SimpleNamespace(start=lambda: None), Condition=threading.Condition, Lock=threading.Lock,
                                                             Timer=lambda *_: SimpleNamespace(start=lambda: None)))
    monkeypatch.setattr(second, 'picture', SimpleNamespace(area=lambda window: None if window == 'minimized' else (0, 0, 1, 1),
                                                           lift=lambda window: lifted.append(window) or (lambda: lifted.append('back'))))
    monkeypatch.setattr(wire, 'WAIT', .05)
    window, said_ = [1234], []
    one = second.Link(tmp_path, lambda: window[0], '127.0.0.1', CODE, 'PC', 'a', port=9)
    one.telling = SimpleNamespace(ask=lambda path, **news: said_.append(news))
    return SimpleNamespace(link=one, window=window, said=said_, lifted=lifted)


@pytest.mark.parametrize('window', [None, 'minimized'])
def test_the_seat_is_not_ready_without_a_window_to_capture(seat_link, window):
    seat_link.window[0] = window
    assert seat_link.link.ready({}) == {'ready': False} and seat_link.lifted == []


def test_the_game_is_lifted_once_and_put_back(seat_link):
    assert seat_link.link.ready({}) == seat_link.link.ready({}) == {'ready': True}
    seat_link.link.lower()
    seat_link.link.lower()
    assert seat_link.lifted == [1234, 'back']


@pytest.mark.parametrize('source', ['window:999:0', 'window:12345:0', 'screen:0:0', None])
def test_another_window_than_the_game_is_never_sent(seat_link, source):
    seat_link.link.orders = {'need': 1}
    assert list(seat_link.link.need({'source': source, 'number': 0})) == ['wrong']


@pytest.mark.parametrize('had, orders, need', [(0, {'need': 2}, 2), (2, {'need': 2}, 2), (0, {}, 0)])
def test_the_page_learns_which_connection_is_wanted(seat_link, had, orders, need):
    seat_link.link.orders = orders
    assert seat_link.link.need({'source': 'window:1234:0', 'number': had}) == {'need': need}


@pytest.mark.parametrize('answered, sdp', [(2, 'back'), (1, None)])
def test_only_the_answer_to_this_offer_goes_to_the_page(seat_link, answered, sdp):
    seat_link.link.orders = {'answer': {'number': answered, 'sdp': 'back'}}
    assert seat_link.link.offer({'number': 2, 'sdp': 'there'}) == {'answer': sdp}
    assert seat_link.said == [{'offer': {'number': 2, 'sdp': 'there'}}]


# ---- the folder of the game -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('error, used', [(None, False), (FileNotFoundError, False), (PermissionError, True)])
def test_a_folder_is_in_use_while_its_program_cannot_be_written(tmp_path, monkeypatch, error, used):
    asked = []

    def open_(path, mode):
        asked.append(path)
        if error:
            raise error
        return SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(play, 'open', open_, raising=False)
    assert play.in_use(tmp_path) is used and asked == [tmp_path / 'bin/win64/deadlock.exe']


@pytest.mark.parametrize('kind, builds', [('main', ['', 'new']), ('seat', [''])])
def test_new_kept_choices_renew_the_folder_of_the_main_game_only(tmp_path, monkeypatch, kind, builds):
    normal, folder, built_with = tmp_path / 'game', tmp_path / 'second', []
    (normal / 'citadel').mkdir(parents=True)
    (normal / 'citadel/gameinfo.gi').write_text('SearchPaths { Game citadel }')
    (normal / 'citadel/pak01_dir.vpk').write_bytes(b'x')

    def fake(game_, settings_path, out, live_, kept):
        built_with.append(kept)
        (out / 'a').write_bytes(b'a')
        return out / 'a', out / 'a'
    monkeypatch.setattr(play, 'settings_file', tmp_path / 'settings.json')
    play.settings_file.write_text('{}')
    monkeypatch.setattr(play, 'in_use', lambda _: False)
    monkeypatch.setattr(build, 'build', fake)
    play.update(normal, folder, {}, kind)
    play.update(normal, folder, {}, kind)
    (folder / play.WINDOWS).write_text('new', encoding='utf-8')
    play.update(normal, folder, {}, kind)
    assert built_with == builds
