"""The main menu and the page after a match (ui/menu.js, menu() in build.py), without the game:  python -m pytest tests/test_menu.py"""
import json, os, pathlib, re, shutil, subprocess, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build, laco, play

NAMES = {'name_1': 'Lisbon Rats', 'name_2': 'Porto "Cats"; quit'}
PICTURES = {'logo_1': '04d72d183a735730'}


@pytest.fixture(scope='module')
def pak():
    try:
        return play.find_game({'game': os.environ.get('MW_GAME')}) / 'citadel/pak01_dir.vpk'
    except play.Problem as e:
        pytest.skip(str(e))


@pytest.fixture
def menu():
    """runs ui/menu.js in a menu that opens the pages after a match; `open()` makes them, `team(k)` is what the page of a team shows of it, `row(k)` the scoreboard"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')

    def run(code, **teams):
        script = '\n'.join([(ROOT / 'tests/panorama.js').read_text(encoding='utf-8'), r'''
            const out = [], main = new Panel('CitadelDB', null, 'Dashboard'), ears = {};
            $.GetContextPanel = () => main;
            $.RegisterForUnhandledEvent = (name, fn) => { (ears[name] ||= []).push(fn); };
            const say = (line) => { for (const fn of ears.CitadelConCommand) fn(line); };
            const open = () => {
                main.children = [];
                const fill = (page) => { const place = new Panel('Panel', page, '', { class: 'TeamNameContainer' }); new Panel('Label', place, ''); new Panel('Label', place, '', { class: 'VictoryLabel' }); };
                for (const k of [1, 2]) fill(new Panel('Panel', main, `Team${k}Screen`));
                const board = new Panel('Panel', main, 'ScoreboardScreen');
                for (const k of [1, 2]) fill(new Panel('Panel', board, `Team${k}`));
                main.AddClass('isShowingPostGamePage'); wait(1);
            };
            const at = { team: (k) => main.FindChildTraverse(`Team${k}Screen`).GetChild(0), row: (k) => main.FindChildTraverse('ScoreboardScreen').FindChildTraverse(`Team${k}`).GetChild(0) };
            const [team, row] = [at.team, at.row].map((where) => (k) => {
                const place = where(k), own = place.FindChildTraverse('MwTeam');
                const seen = (id) => own && own.visible && own.FindChildTraverse(id).visible ? own.FindChildTraverse(id) : null;
                return { picture: place.GetChild(0).visible, name: seen('MwTeamName') ? seen('MwTeamName').text : '', logo: seen('MwTeamLogo') ? seen('MwTeamLogo').image : '' };
            });
            const image = Panel.prototype.SetImage; Panel.prototype.SetImage = function (file) { if (image) image.call(this, file); this.image = file; };''',
            build.menu_script({'teams': teams}, PICTURES.values()), code, 'console.log(JSON.stringify(out));'])
        r = subprocess.run(['node', '-'], input=script, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return run


@pytest.fixture
def entries(pak, tmp_path, monkeypatch):
    """the files of the main menu for the package: {name: bytes}"""
    monkeypatch.setattr(build.mkres, 'script', lambda template, text, out: out.write_text(text, encoding='utf-8'))
    return lambda: {name: file.read_bytes() for name, file in build.main_menu(pak, {}, None, tmp_path)}


def test_beside_the_logo_of_the_game_stands_that_this_is_the_observer_version(pak, tmp_path, monkeypatch):
    trees, encode = [], laco.encode
    monkeypatch.setattr(laco, 'encode', lambda tree: trees.append(tree) or encode(tree))
    build.extract(pak, build.STATUS, tmp_path / 'stock')
    build.notice(tmp_path / 'stock', tmp_path / 'new')
    *_, last = laco.find_panel(trees[0], 'DefaultStatus')['vecChildren']
    of = lambda panel, name: next((c['child']['name'] for c in panel['vecChildren'] if c.get('name') == name), '')
    assert of(last, 'id') == 'MwObserver' and [of(c, 'text') for c in last['vecChildren'] if c.get('name') == 'Label'] == list(build.NOTICE)
    assert 'observer' in build.NOTICE[0] and build.STYLE.encode().removesuffix(b'_c') in (tmp_path / 'new').read_bytes()


def test_the_sign_for_muted_sound_gets_a_place_below_the_names(pak, tmp_path):
    """the game shows it at the top left while its window is not in front, which is normal for whoever works on the dock page"""
    build.extract(pak, build.OVERLAY, tmp_path / 'stock')
    build.muted(tmp_path / 'stock', tmp_path / 'new')
    assert build.STYLE.encode().removesuffix(b'_c') in (tmp_path / 'new').read_bytes()
    top = re.search(r'#MutedPanel \{ margin: (\d+)px', (ROOT / 'ui/multiwatch.css').read_text(encoding='utf-8'))
    assert int(top[1]) >= 44 + 56                   # frame rate and ping above the name and its team


def test_the_main_menu_runs_the_script_with_the_names(entries):
    files = entries()
    assert set(files) == {build.MENU, build.MENU_SCRIPT, build.STATUS, build.OVERLAY} and build.MENU_SCRIPT.encode().removesuffix(b'_c') in files[build.MENU]


@pytest.mark.parametrize('start', [('', False), ('a replay', False), ('', True)])
def test_the_start_window_says_it_too(start, capsys):
    play.next_steps({}, *start)
    assert 'observer version' in capsys.readouterr().out


@pytest.mark.parametrize('part, name, said', [('notice', build.STATUS, 'No notice in the main menu'), ('menu', build.MENU, 'No team names after a match'),
                                              ('muted', build.OVERLAY, 'No other place for the sign of muted sound')])
def test_a_menu_that_an_update_changed_costs_only_that_part(entries, monkeypatch, capsys, part, name, said):
    def changed(stock, out):
        raise ValueError('changed')
    monkeypatch.setattr(build, part, changed)
    assert set(entries()) == {build.MENU, build.MENU_SCRIPT, build.STATUS, build.OVERLAY} - {name}
    assert capsys.readouterr().err == f'{said}: changed\n'


def test_without_names_the_pages_after_a_match_are_the_games_own(menu):
    assert menu('open(); out.push(team(1), team(2), row(1), row(2), main.all().filter((p) => /^Mw/.test(p.id) || Object.keys(p.style).length).length);') == [
        {'picture': True, 'name': '', 'logo': ''}] * 4 + [0]


@pytest.mark.parametrize('way, picture', [('instead', False), ('below', True)])
def test_the_pages_after_a_match_show_the_names_of_the_teams(menu, way, picture):
    out = menu('for (const match of [1, 2]) { open(); out.push(team(1), team(2), row(1), row(2)); }', names=way, **NAMES)
    assert out == [{'picture': picture, 'name': NAMES['name_1'], 'logo': ''}, {'picture': picture, 'name': NAMES['name_2'], 'logo': ''}] * 4


def test_the_names_after_a_match_have_the_colours_of_the_teams(menu):
    out = menu("open(); for (const place of [at.team(1), at.team(2), at.row(1), at.row(2)]) out.push(place.FindChildTraverse('MwTeamName').style.color);", **NAMES)
    assert out == ['#D4870C', '#4E76C4'] * 2


def test_a_long_name_leaves_room_for_victory_above_the_table(menu):
    out = menu('''for (const won of [false, true]) {
            open(); at.row(1).GetParent().SetHasClass('IsWinningTeam', won); wait(1);
            out.push(parseInt(at.row(1).FindChildTraverse('MwTeamName').style.maxWidth));
        }''', names='below', **NAMES)
    assert out[1] == out[0] - 108 and out[1] > 100        # "Victorious", as measured in the game


def test_names_taken_away_leave_the_pages_as_the_game_made_them(menu):
    out = menu('''open(); say('echo mw_teams off 0 - - - -');
        for (const k of [1, 2]) {
            const [picture, , end] = at.team(k).children;
            out.push([at.team(k).style.transform, picture.style.preTransformScale2d, picture.style.marginTop, end.style.marginTop, at.row(k).style.flowChildren, at.row(k).children[2].style.marginLeft,
                at.row(k).style.width, at.row(k).style.marginRight, at.row(k).children[0].style.width, at.row(k).children[0].style.height]);
        }''', names='below', **NAMES)
    row = ['320px', '8px', '160px', '48px']
    assert out == [['translateY( 40px )', '0.8', '-16px', '44px', 'none', '166px', *row], ['translateY( 40px )', '0.8', '-8px', '44px', 'none', '156px', *row]]       # its stylesheets


def test_names_are_off(menu):
    assert menu('open(); out.push(team(1));', names='off', logos=True, **NAMES, **PICTURES) == [{'picture': True, 'name': '', 'logo': ''}]


def test_a_logo_shows_only_when_logos_are_on(menu):
    file = f's2r://{build.logos.INSIDE.format(PICTURES["logo_1"]).removesuffix("_c")}'
    assert [menu('open(); out.push(team(1).logo);', logos=on, **PICTURES) for on in (False, True)] == [[''], [file]]
    assert menu('open(); out.push(team(1).logo);', logos=True, logo_1='0' * 16) == ['']           # its file is gone


def test_a_change_in_the_views_reaches_the_page(menu):
    line = ' '.join(['echo mw_teams instead 0', 'Ünï 😀'.encode().hex(), '-', '-', '-'])
    out = menu(f'''open(); say({json.dumps(line)}); out.push(team(1), team(2)); say('echo mw_teams off 0 - - - -'); out.push(team(1));
        for (const other of ['echo hello', '', 'echo mw_teams instead 0 xyz - - -', 'spec_player 3']) say(other); out.push(team(1));''', names='below', **NAMES)
    stock = {'picture': True, 'name': '', 'logo': ''}
    assert out == [{'picture': False, 'name': 'Ünï 😀', 'logo': ''}, stock, stock, stock]
