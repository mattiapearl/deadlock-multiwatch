"""Checks that need no running game:  python -m pytest tests
They use the installed Deadlock (read only), or the game folder in MW_GAME. Tests of the C code are skipped without Visual Studio."""
import json, os, pathlib, shutil, struct, subprocess, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build, install, patcher, play


@pytest.fixture(scope='session')
def game():
    try:
        return play.find_game({'game': os.environ.get('MW_GAME')})
    except play.Problem as e:
        pytest.skip(str(e))


# ---- the changed DLLs

def test_client_gets_a_section_and_is_refused_a_second_time(game):
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    new = patcher.patch(stock)
    before, after = patcher.Image(stock), patcher.Image(new)
    assert len(after.sections) > len(before.sections)
    with pytest.raises(patcher.PatchError):
        patcher.patch(new)


def test_client_minimap_checks_for_missing_modifiers(game):
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    entry = patcher.locate(before)[2]['minimap']
    jump = lambda at, n: at + n + struct.unpack('<i', after.mem[at + n - 4:at + n])[0]
    here = jump(entry, 5)
    none = entry + 5 + before.mem[entry + 4]                                    # where the game goes when there is no player
    code = after.mem[here:here + 30]
    assert code[:5] == b'\x48\x85\xC0\x0F\x84' and jump(here, 9) == none         # test rax, rax; je none
    assert code[9:16] == before.mem[entry + 5:entry + 12]                       # mov rbx, [rax + modifiers]
    assert code[16:21] == b'\x48\x85\xDB\x0F\x84' and jump(here + 16, 9) == none  # test rbx, rbx; je none
    assert code[25] == 0xE9 and jump(here + 25, 5) == entry + 12


def test_client_shows_the_mouse_pointer_with_the_free_camera_too(game):
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    place = patcher.locate(before)[2]['cursor']
    assert before.mem[place - 3:place + 4] == b'\x83\xF8\x04\x75\x08\x32\xC0'        # cmp eax, 4 (free camera); jne on; xor al, al
    assert after.mem[place - 3:place + 4] == b'\x83\xF8\x04\xEB\x08\x32\xC0'         # jmp on


def test_client_asks_what_the_second_view_can_see(game):
    """The game makes the view of a monitor without visibility data (r12 = 0); in that place mw_visible is asked now"""
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    place = patcher.locate(before)[2]['view']
    assert before.mem[place:place + 5] == b'\x4C\x89\x64\x24\x40' and after.mem[place] == 0xE8       # mov [rsp+40h], r12 -> call
    hook = place + 5 + struct.unpack('<i', after.mem[place + 1:place + 5])[0]
    code = after.mem[hook:hook + 39]
    # call mw_visible; mov [rsp+80h], rax (= the caller's [rsp+40h]); then only add rsp, pop and ret: nothing else is allowed in the end of a function
    assert code[16] == 0xE8 and code[21:] == bytes.fromhex('4889842480000000 4883C420 4159 4158 58 C3')
    table, size = after.dirs[3]                                                                    # function table
    entries = [e[:2] for e in struct.iter_unpack('<III', after.mem[table:table + size])]
    assert (hook, hook + 39) in entries and entries == sorted(entries)                             # Windows can look through it when something fails


def test_client_messages_for_health_and_souls_go_through_the_mod(game):
    """Those panels ask whether a message is about the watched player, and in the second view that is somebody else"""
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    sym, _, site = patcher.locate(before)
    handlers = {place: sym[f'game_message{i}'] for i, place in enumerate(site['message'])} | {site['game_health_clear']: sym['game_health_clear']}
    assert len(set(handlers.values())) == 4
    for place, handler in handlers.items():
        assert before.mem[place:place + 3] == after.mem[place:place + 3] and before.target(place + 3) == handler        # lea rcx or r8, [handler]
        mod = after.target(place + 3)
        assert mod > before.code[1]                                                                 # now in the added section, and from there
        assert next(t for t in map(after.target, range(mod, mod + 0x100)) if t in handlers.values()) == handler         # on to the same handler


def test_client_health_bar_is_placed_through_the_mod(game):
    """It asks for the watched player before it puts its parts in place, and in the second view that is somebody else"""
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    entry = before.vtable('CCitadel_Hud_Health') + 0x40
    own, mod = (patcher.u64(image.mem, entry) - image.base for image in (before, after))
    assert own == patcher.locate(before)[0]['game_place']
    assert mod > before.code[1] and own in map(after.target, range(mod, mod + 0x100))                # in the added section, and from there on


def test_scenesystem_is_checked_and_stays_as_it_is(game):
    stock = (game / 'bin/win64/scenesystem.dll').read_bytes()
    assert patcher.check_scenesystem(stock) == stock
    with pytest.raises(patcher.PatchError):
        patcher.check_scenesystem(stock.replace(b'\x48\x89\x51\x30\x48\x85\xD2\x75\x0B', bytes(9)))


def test_client_lock_around_the_model_list(game):
    """Three places change the game's list of models to update: each must take and release the same lock and lead back to where it came from"""
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, after = patcher.Image(stock), patcher.Image(patcher.patch(stock))
    places = patcher.locate(before)[2]['list']
    jump = lambda at: at + 5 + struct.unpack('<i', after.mem[at + 1:at + 5])[0]
    locks = set()
    for enter, moved, leave, last in places:
        assert after.mem[enter] == after.mem[leave] == 0xE9                     # both places now jump to the new code
        a, b = jump(enter), jump(leave)
        assert after.mem[a:a + 7] == b'\xB8\1\0\0\0\x87\x05'                     # mov eax, 1; xchg [lock], eax
        locks.add(a + 11 + struct.unpack('<i', after.mem[a + 7:a + 11])[0])
        end = a + after.mem[a:a + 64].index(before.mem[enter:enter + moved]) + moved
        assert after.mem[end] == 0xE9 and jump(end) == enter + moved            # what stood there still runs, then back
        free = b + after.mem[b:b + 64].index(b'\xC7\x05')                       # mov [lock], 0
        locks.add(free + 10 + struct.unpack('<i', after.mem[free + 2:free + 6])[0])
        assert after.mem[free + 6:free + 10] == bytes(4)
    assert len(places) == 3 and len(locks) == 1
    assert after.mem[locks.pop()] == 0                                          # free when the game starts


def test_server_differs_only_by_the_switched_on_setting(game):
    stock = (game / 'citadel/bin/win64/server.dll').read_bytes()
    new = patcher.patch_server(stock)
    assert len(new) == len(stock) and sum(a != b for a, b in zip(stock, new)) == 1


def test_engine_differs_only_by_four_jumps_past_steam_cloud(game):
    stock = (game / 'bin/win64/engine2.dll').read_bytes()
    new = patcher.patch_engine(stock)
    at = [i for i, (a, b) in enumerate(zip(stock, new)) if a != b]
    assert len(new) == len(stock) and at == [i + n for i in at[::2] for n in (0, 1)] and len(at) == 8
    assert {(stock[i:i + 2], new[i:i + 2]) for i in at[::2]} == {(b'\x0F\x85', b'\x90\xE9')}         # "if server" becomes "always"
    with pytest.raises(patcher.PatchError):
        patcher.patch_engine(new)


def test_the_patcher_lists_what_it_finds(game):
    out = subprocess.run([sys.executable, '-B', str(ROOT / 'patcher.py'), str(game / 'citadel/bin/win64/client.dll')], capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.splitlines()[-1].startswith('field offsets'), out.stderr


def test_the_patcher_never_writes_over_a_file(game, tmp_path):
    dll = tmp_path / 'client.dll'
    shutil.copyfile(game / 'citadel/bin/win64/client.dll', dll)
    before = dll.read_bytes()
    r = subprocess.run([sys.executable, '-B', str(ROOT / 'patcher.py'), str(dll), str(dll)], capture_output=True, text=True)
    assert r.returncode == 1 and 'already there' in r.stderr and dll.read_bytes() == before


def test_an_unknown_file_is_refused():
    with pytest.raises(patcher.PatchError):
        patcher.patch((pathlib.Path(sys.executable).parent / 'python3.dll').read_bytes())


# ---- the UI package

def built(game, tmp_path, **window):
    settings = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8'))
    settings['window'].update(window)
    file = tmp_path / 'settings.json'
    file.write_text(json.dumps(settings))
    return build.build(game, file, tmp_path / 'out')


def test_package_adds_the_window_to_the_games_own_layout(game, tmp_path):
    vpk, cfg = built(game, tmp_path)
    assert vpk.stat().st_size < 1_000_000
    layout, stock = ((tmp_path / 'out' / name).read_bytes() for name in ('hud.vxml_c', 'stock_hud.vxml_c'))
    for name in b'MwRoot', b'MwWindow', b'MwMonitor':
        assert name in layout and name not in stock


def test_console_commands(game, tmp_path):
    text = built(game, tmp_path)[1].read_text()
    for name in 'mw_toggle', 'mw_next', 'mw_prev', 'mw_swap', 'mw_hud', 'mw_size', 'mw_off', 'mw_options', 'mw_inset1', 'mw_inset24', 'mw_main24', 'mw_botmatch', 'mw_bots':
        assert f'alias {name} ' in text


# ---- the options

@pytest.fixture
def options():
    """runs JavaScript with ui/options.js: `o` are the options made from these settings, `out` is what comes back"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')

    def run(code, settings={}):
        make = f'mwOptions({json.dumps(build.CHOICES)}, {json.dumps(build.choices(settings))})'
        code = (ROOT / 'ui/options.js').read_text(encoding='utf-8') + f'const make = () => {make}, o = make(); let out; {code}; console.log(JSON.stringify(out));'
        r = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return run


def test_options_are_kept_until_the_next_time(options):
    line, chosen, again = options('''o.set('window', 'bar', 'never'); o.set('show', 'items', false); o.set('keys', 'size', 'f6'); o.set('window', 'border', 1);
        const next = make(); next.load(o.line()); out = [JSON.parse(o.line()), o.chosen, next.chosen]''')
    assert line == {'window': {'bar': 'never'}, 'show': {'items': False}, 'keys': {'size': 'f6'}}       # the border is as in settings.json
    assert again == chosen


def test_options_read_the_line_of_the_version_without_options(options):
    window = options("o.load('1 100 -20 800 0 1'); out = o.chosen.window")
    assert (window['x'], window['width'], window['hud'], window['open']) == (100, 800, False, True)
    assert window['y'] == build.CHOICES['window']['y']['default']               # -20 is not possible


@pytest.mark.parametrize('line', ['null', '7', '[]', '{"window": 5, "nonsense": {"x": 1}}', '{"window": {"border": 99, "x": "5", "bar": "top", "hud": 1, "corners": null}}',
                                  '{"keys": {"next": "space"}, "show": {"name": "no"}, "__proto__": {"window": {"border": 3}}}'])
def test_options_leave_out_what_is_not_possible(options, line):
    assert options(f'o.load({json.dumps(line)}); out = o.chosen') == build.choices({})


def test_a_damaged_line_changes_nothing(options):
    assert options('''try { o.load('{"window": {"bor') } catch (e) {} out = o.chosen''') == build.choices({})


def test_a_key_does_one_thing(options):
    keys = options("o.set('keys', 'next', 'h'); out = o.chosen.keys")
    assert (keys['next'], keys['hud'], keys['toggle']) == ('h', '', 'v')


def test_a_kept_key_is_taken_from_what_has_it_now(options):
    keys = options('''o.load('{"keys": {"next": "pad_3", "swap": "v", "toggle": "x"}}'); out = o.chosen.keys''')
    assert (keys['next'], keys['player_3'], keys['swap'], keys['toggle']) == ('pad_3', '', 'v', 'x')


def test_a_page_goes_back_to_the_settings(options):
    out = options("o.set('window', 'border', 7); o.set('window', 'corners', 9); o.reset([['window', 'border']]); out = o.chosen.window", {'window': {'border': 3}})
    assert (out['border'], out['corners']) == (3, 9)


def test_a_key_that_goes_back_to_the_settings_is_taken_from_what_has_it_now(options):
    keys = options("o.set('keys', 'next', 'pad_3'); o.reset([['keys', 'player_3']]); out = o.chosen.keys")
    assert (keys['next'], keys['player_3']) == ('', 'pad_3')


def test_settings_and_game_accept_the_same_values(options):
    values = [True, False, 0, 1, 8, 9, 24, 25, -1, 2.5, 640, 100, 20000, '', 'x', 'pad_0', 'space', 'team', '#FFEFD7', '#FFEFD740', '#FFF', 'red', 'always', None, [], {}]
    in_game = options(f'''out = []; for (const group in o.rules) for (const name in o.rules[group]) for (const value of {json.dumps(values)}) {{
        const one = make(); one.chosen[group][name] = 'before'; one.load(JSON.stringify({{ [group]: {{ [name]: value }} }})); out.push(one.chosen[group][name] !== 'before'); }}''')
    assert in_game == [build.fits(rule, value) for rules in build.CHOICES.values() for rule in rules.values() for value in values]


def test_settings_file_lists_all_choices():
    settings = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8'))
    assert {group: list(settings[group]) for group in build.CHOICES} == {group: list(rules) for group, rules in build.CHOICES.items()}


def test_settings_file_of_the_version_without_options_still_works():
    chosen = build.choices({'window': {'open': False, 'x': 5}, 'keys': {'toggle': 'n'}})
    assert (chosen['window']['open'], chosen['window']['x'], chosen['window']['bar'], chosen['keys']['toggle'], chosen['show']['name']) == (False, 5, 'always', 'n', True)


# ---- the second game folder

GAMEINFO = '''"GameInfo"
{
\tFileSystem
\t{
\t\tSearchPaths
\t\t{
\t\t\t// a comment
\t\t\tGame                citadel/grimoire
\t\t\tGame_LowViolence    "citadel_lv" // the other language
\t\t\tMod                 citadel
\t\t\tWrite               citadel
\t\t\tGame                core
\t\t\tAddonRoot           citadel_addons
\t\t}
\t\t"UserSettingsPathID"    "USRLOCAL"
\t}
}
'''


def test_gameinfo_puts_the_second_folder_first_and_writes_only_there():
    text = play.gameinfo(GAMEINFO, pathlib.Path('C:/Steam/Deadlock/game'), pathlib.Path('C:/mod/game'))
    paths = [line.strip() for line in text[text.index('SearchPaths'):text.index('"UserSettings')].splitlines()[2:] if line.strip()]
    assert paths == ['Game "citadel/addons"', 'Mod "citadel"', 'Write "citadel"', 'Game "citadel"',
                     'Game "../../Steam/Deadlock/game/citadel/grimoire"', 'Game_LowViolence "../../Steam/Deadlock/game/citadel_lv"',
                     'Mod "../../Steam/Deadlock/game/citadel"', 'Game "../../Steam/Deadlock/game/core"', '}']
    assert text.endswith(GAMEINFO[GAMEINFO.index('\t\t"UserSettingsPathID"'):])


def test_another_drive_is_refused():
    with pytest.raises(play.Problem, match='same drive'):
        play.gameinfo(GAMEINFO, pathlib.Path('C:/Steam/Deadlock/game'), pathlib.Path('D:/mod/game'))


def contents(game):
    return {f: f.read_bytes() for f in game.rglob('*') if f.is_file()}


@pytest.fixture
def small(tmp_path, monkeypatch):
    """a made-up game of a few bytes; returns (game folder, second folder, function that brings the second one up to date)"""
    game, folder = tmp_path / 'normal', tmp_path / 'second'
    for name in ('bin/win64/deadlock.exe', 'bin/win64/old.dll', 'bin/win64/crash.mdmp', 'bin/win64/tools/a.dll', 'bin/win64/engine2.dll', 'bin/win64/scenesystem.dll', 'citadel/bin/win64/client.dll',
                 'citadel/bin/win64/server.dll', 'citadel/bin/win64/host.dll', 'citadel/steam.inf', 'citadel/pak01_dir.vpk'):
        (game / name).parent.mkdir(parents=True, exist_ok=True)
        (game / name).write_text(name)
    (game / 'citadel/gameinfo.gi').write_text(GAMEINFO)

    def fake_build(game, settings, out):
        out.mkdir(parents=True, exist_ok=True)
        (out / 'x.vpk').write_text('ui')
        (out / 'x.cfg').write_text('commands')
        return out / 'x.vpk', out / 'x.cfg'
    monkeypatch.setattr(play.build, 'build', fake_build)
    monkeypatch.setattr(play, 'running', lambda program: False)
    monkeypatch.setattr(play, 'PATCHED', {name: lambda data: b'changed ' + data for name in play.PATCHED})
    return game, folder, lambda: play.update(game, folder, {})


def test_second_folder_has_changed_files_and_the_normal_game_does_not(small):
    game, folder, update = small
    before = contents(game)
    update()
    assert (folder / 'citadel/bin/win64/client.dll').read_text() == 'changed citadel/bin/win64/client.dll'
    assert (folder / 'citadel/bin/win64/host.dll').read_text() == 'citadel/bin/win64/host.dll'
    assert (folder / 'bin/win64/tools/a.dll').is_file() and not (folder / 'bin/win64/crash.mdmp').exists()
    assert before == contents(game)


@pytest.mark.parametrize('settings, said', [({'window': {'border': 50}}, '"border" in "window" cannot be 50'), ({'keys': {'jump': 'x'}}, 'no "jump" in "keys"'),
                                            ({'window': {'buttons': True}}, '"buttons" in "window" cannot be true'),
                                            ({'view': {'shadows': 'false'}}, '"shadows" in "view" cannot be "false"'), ({'keys': None}, '"keys" must be a group'),
                                            ({'keys': {'next': 'pad_6'}}, '"pad_6" in "keys" is there twice: for "next" and "player_6"')])
def test_a_wrong_choice_in_the_settings_changes_nothing(small, settings, said):
    game, folder, _ = small
    with pytest.raises(play.Problem, match=said):
        play.update(game, folder, settings)
    assert not folder.exists()


def test_a_game_update_reaches_the_second_folder(small):
    game, folder, update = small
    update()
    (game / 'citadel/bin/win64/client.dll').write_text('newer version')
    (game / 'bin/win64/old.dll').unlink()
    (folder / 'citadel/cfg/multiwatch_window.txt').write_text('the window as the user left it')
    update()
    assert (folder / 'citadel/bin/win64/client.dll').read_text() == 'changed newer version'
    assert not (folder / 'bin/win64/old.dll').exists()
    assert (folder / 'citadel/cfg/multiwatch_window.txt').exists()


def test_a_version_that_does_not_fit_changes_nothing(small, monkeypatch):
    game, folder, update = small

    def refuse(data):
        raise patcher.PatchError('code not found')
    monkeypatch.setitem(play.PATCHED, 'citadel/bin/win64/client.dll', refuse)
    with pytest.raises(play.Problem, match='nothing was changed'):
        update()
    assert not folder.exists()


def test_a_moved_package_gets_new_paths(small, tmp_path):
    game, folder, update = small
    update()
    moved = tmp_path / 'somewhere/else/second'
    moved.parent.mkdir(parents=True)
    folder.rename(moved)
    play.update(game, moved, {})
    normal = os.path.relpath(game, moved).replace(os.sep, '/')
    assert f'Mod "{normal}/citadel"' in (moved / 'citadel/gameinfo.gi').read_text()


@pytest.mark.parametrize('place', ['bin/win64/tools', 'citadel/replays', 'settings/cfg'])
def test_links_to_other_places_are_refused_at_every_start(small, place):
    game, folder, update = small
    (game / place).mkdir(parents=True, exist_ok=True)
    (game / place / 'mine.txt').write_text('x')
    update()
    shutil.rmtree(folder / place, ignore_errors=True)
    (folder / place).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(folder / place), str(game / place)], check=True, capture_output=True)
    with pytest.raises(play.Problem, match='link'):
        update()
    assert (game / place / 'mine.txt').exists()


@pytest.mark.parametrize('spoil', [lambda dll: dll.write_text('the untouched one'), lambda dll: dll.unlink()])
def test_a_changed_program_that_was_replaced_is_made_again(small, spoil):
    game, folder, update = small
    update()
    spoil(folder / 'bin/win64/engine2.dll')
    update()
    assert (folder / 'bin/win64/engine2.dll').read_text() == 'changed bin/win64/engine2.dll'


@pytest.mark.parametrize('place', ['.', 'citadel/second'])
def test_the_second_folder_must_not_lie_in_the_normal_game(small, place):
    game, _, _ = small
    before = sorted(game.rglob('*'))
    with pytest.raises(play.Problem):
        play.update(game, game / place, {})
    assert sorted(game.rglob('*')) == before


def test_nothing_is_written_through_links(small):
    game, folder, update = small
    update()
    before = contents(game)
    for name in ('citadel/bin/win64/client.dll', 'citadel/gameinfo.gi'):        # one file with two names
        (folder / name).unlink()
        os.link(game / name, folder / name)
    (folder / 'multiwatch.json').write_text('{"made by": "Multiwatch"}')        # as after an update that was cut off
    update()
    assert before == contents(game)
    assert (folder / 'citadel/bin/win64/client.dll').read_text() == 'changed citadel/bin/win64/client.dll'
    # a whole folder of the second game that is really the one of the normal game
    shutil.rmtree(folder / 'citadel/bin/win64')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(folder / 'citadel/bin/win64'), str(game / 'citadel/bin/win64')], check=True, capture_output=True)
    (folder / 'multiwatch.json').write_text('{"made by": "Multiwatch"}')
    with pytest.raises(play.Problem, match='link'):
        update()
    assert before == contents(game)


def test_remove(small, monkeypatch):
    game, folder, update = small
    monkeypatch.setattr(play, 'settings_file', folder.parent / 's.json')
    play.settings_file.write_text(json.dumps({'folder': str(folder)}))
    update()
    with open(folder / 'citadel/steam.inf'):                                    # in use: nothing is deleted
        with pytest.raises(play.Problem, match='still uses'):
            play.main(['remove'])
    assert (folder / 'citadel/bin/win64/client.dll').exists()
    play.main(['remove'])
    assert not folder.exists() and sorted(f.name for f in folder.parent.iterdir()) == ['normal', 's.json'] and (game / 'bin/win64/deadlock.exe').exists()


@pytest.mark.parametrize('note', [None, '', '{}', '[]', '{"mark": "x"}'])
def test_a_folder_with_other_files_is_left_alone(small, monkeypatch, note):
    game, folder, update = small
    folder.mkdir()
    (folder / 'holiday.jpg').write_text('x')
    if note is not None:
        (folder / 'multiwatch.json').write_text(note)
    with pytest.raises(play.Problem, match='not made by Multiwatch'):
        update()
    monkeypatch.setattr(play, 'settings_file', folder.parent / 's.json')
    play.settings_file.write_text(json.dumps({'folder': str(folder)}))
    with pytest.raises(play.Problem, match='no second game folder'):
        play.main(['remove'])
    assert (folder / 'holiday.jpg').exists()


@pytest.mark.parametrize('foreign, said', [('holiday.jpg', 'holiday.jpg'), ('citadel/pak01_dir.vpk', 'no second game folder')])      # the second one: a complete game
def test_remove_leaves_a_folder_with_other_files_alone(small, monkeypatch, foreign, said):
    game, folder, update = small
    update()
    (folder / foreign).write_text('x')
    monkeypatch.setattr(play, 'settings_file', folder.parent / 's.json')
    play.settings_file.write_text(json.dumps({'folder': str(folder)}))
    with pytest.raises(play.Problem, match=said):
        play.main(['remove'])
    assert (folder / foreign).exists() and (folder / 'bin/win64/deadlock.exe').exists()


@pytest.mark.parametrize('text', ['{"game": "D:\\SteamLibrary"}', '{"game": "",}'])
def test_a_typing_mistake_in_the_settings_is_explained(tmp_path, monkeypatch, text):
    monkeypatch.setattr(play, 'settings_file', tmp_path / 's.json')
    play.settings_file.write_text(text)
    with pytest.raises(play.Problem, match='settings.json cannot be read'):
        play.main([])


def test_settings_from_any_editor(game, tmp_path, monkeypatch):
    file = tmp_path / 's.json'
    file.write_bytes('\ufeff{"folder": "D:/Игры/Á"}'.encode('utf-8'))          # a byte order mark, and letters the Windows code page does not have
    monkeypatch.setattr(play, 'settings_file', file)
    with pytest.raises(play.Problem, match='no second game folder'):
        play.main(['remove'])
    assert build.build(game, file, tmp_path / 'out')[0].is_file()


def test_replays(small, tmp_path):
    game, folder, update = small
    (game / 'citadel/replays').mkdir()
    (game / 'citadel/replays/123.dem').write_text('x')
    (tmp_path / 'my match.dem').write_text('y')
    assert play.find_replay('123', game, folder) == play.find_replay(str(game / 'citadel/replays/123.dem'), game, folder) == 'replays/123'
    assert play.find_replay(str(tmp_path / 'my match.dem'), game, folder) == 'replays/my_match'
    assert (folder / 'citadel/replays/my_match.dem').read_text() == 'y'
    (game / 'citadel/replays/répétition.dem').write_text('z')                   # the game cannot open a name like this
    assert play.find_replay('répétition', game, folder) == 'replays/r_p_tition'
    assert (folder / 'citadel/replays/r_p_tition.dem').read_text() == 'z'
    with pytest.raises(play.Problem):
        play.find_replay('456', game, folder)


# ---- install.py, for a complete copy of the game

def test_install_and_restore(small, tmp_path, monkeypatch):
    game, _, _ = small
    other_name = tmp_path / 'other name of the same file'                       # a copy of the game can be made of hard links
    os.link(game / 'citadel/bin/win64/client.dll', other_name)
    before = contents(game)
    monkeypatch.chdir(tmp_path)
    install.main(['normal', 'apply'])
    assert (game / 'citadel/bin/win64/client.dll').read_text() == 'changed citadel/bin/win64/client.dll'
    assert other_name.read_text() == 'citadel/bin/win64/client.dll'
    with pytest.raises(play.Problem, match='restore first'):
        install.main(['normal', 'apply'])
    monkeypatch.chdir(game)
    install.main([str(game), 'restore'])
    assert contents(game) == before


def test_restore_after_an_apply_that_was_cut_off(small, monkeypatch):
    game, _, _ = small
    before, write = contents(game), pathlib.Path.write_bytes

    def disk_full(self, data):
        if self.name == 'server.dll':
            raise OSError('disk full')
        return write(self, data)
    monkeypatch.setattr(pathlib.Path, 'write_bytes', disk_full)
    with pytest.raises(OSError, match='disk full'):
        install.main([str(game), 'apply'])
    install.main([str(game), 'restore'])
    assert contents(game) == before


def test_install_leaves_steams_own_game_alone(small, tmp_path):
    game, _, _ = small
    steam, link = tmp_path / 'steamapps/common/Deadlock/game', tmp_path / 'link'
    steam.parent.mkdir(parents=True)
    game.rename(steam)
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(steam)], check=True, capture_output=True)
    before = contents(steam)
    for path in (steam, link):
        with pytest.raises(play.Problem, match='Steam keeps'):
            install.main([str(path), 'apply'])
    assert contents(steam) == before


def test_install_knows_steams_own_game_under_another_name(small, monkeypatch):
    game, _, _ = small
    monkeypatch.setattr(play, 'find_game', lambda settings: game)
    before = contents(game)
    with pytest.raises(play.Problem, match='Steam keeps'):
        install.main([str(game), 'apply'])
    assert contents(game) == before


@pytest.mark.parametrize('name', ['multiwatch.cfg', 'multiwatch_window.txt'])
def test_install_keeps_files_that_were_there_before(small, name):
    game, _, _ = small
    (game / 'citadel/cfg').mkdir()
    (game / 'citadel/cfg' / name).write_text('mine')
    before = contents(game)
    with pytest.raises(play.Problem, match=name):
        install.main([str(game), 'apply'])
    assert contents(game) == before


@pytest.mark.parametrize('name', ['../mine.txt', 'citadel/steam.inf'])
def test_restore_deletes_only_what_apply_has_added(small, name):
    game, _, _ = small
    (game.parent / 'mine.txt').write_text('mine')
    install.main([str(game), 'apply'])
    record = game / 'citadel/multiwatch_install.json'
    state = json.loads(record.read_text())
    record.write_text(json.dumps({**state, 'added': [*state['added'], name]}))
    with pytest.raises(play.Problem, match='not from this script'):
        install.main([str(game), 'restore'])
    assert (game / name).exists()


# ---- the C code

@pytest.fixture(scope='session')
def native(tmp_path_factory):
    out = tmp_path_factory.mktemp('native')
    r = subprocess.run(['cmd', '/c', str(ROOT / 'native/build.bat'), 'test', str(out)], capture_output=True, text=True)
    if 'error' in r.stdout:
        pytest.fail(r.stdout)
    if not (out / 'native_test.exe').exists():
        pytest.skip('no Visual Studio')
    return str(out / 'native_test.exe')


@pytest.mark.parametrize('options, code', [('-insecure', 0), ('-novid -INSECURE +exec multiwatch', 0), ('', 1), ('-novid +playdemo x', 1), ('-insecurely', 1), ('C:/x-insecure/a.dem', 1),
                                           ('+playdemo "my -insecure match"', 1), ('"a b" -insecure', 0)])
def test_refuses_to_run_without_insecure(native, options, code):
    r = subprocess.run(f'"{native}" {options}', capture_output=True, text=True)
    assert (r.returncode, r.stdout.strip()) == (code, 'message' if code else 'goes on')


@pytest.mark.parametrize('camera, player, monitor, seen', [(50, 50, 50, '3'), (50, 250, 50, 'f'), (-9, 250, -9, 'f'), (150, -9, 150, '7'),
                                                           (-9, -9, -9, '3'), (50, 50, 51, 'everything')])
def test_second_view_shows_what_camera_and_player_can_see(native, camera, player, monitor, seen):
    assert subprocess.run([native, 'visible', str(camera), str(player), str(monitor)], capture_output=True, text=True).stdout.strip() == seen


@pytest.mark.parametrize('r_farz, distance', [(7000, '7000'), (-1, '30000'), (0, '30000'), (1.5, '30000')])
def test_second_view_reaches_as_far_as_the_main_view(native, r_farz, distance):
    assert subprocess.run([native, 'distance', str(r_farz)], capture_output=True, text=True).stdout.strip() == distance


@pytest.mark.parametrize('keys, held', [('0', '0'), ('40', '1'), ('80', '1'), ('41', '1'), ('303', '0'), ('7000', '0')])
def test_ctrl_counts_left_and_right_but_no_other_key(native, keys, held):
    """bits of SDL_GetModState: 1, 2 shift; 40, 80 Ctrl; 100, 200 Alt; 1000-4000 the locks"""
    assert subprocess.run([native, 'ctrl', keys], capture_output=True, text=True).stdout.strip() == held


def test_window_collects_the_damage_numbers_of_its_own_player(native):
    """player 4, 4 again, 9, closed, 9: old numbers go when the player changes or the window opens again, not when the main view changes"""
    assert subprocess.run([native, 'numbers'], capture_output=True, text=True).stdout.split() == \
        ['clear', 'a1:4', 'b1:0', 'c2:4', 'main-clear', 'clear', 'd0:9', 'f0:0', 'clear', 'g1:9', '0']


def test_window_draws_the_health_bar_of_its_own_player(native):
    """player 4 (the bar in the main HUD: whoever is watched there), 9, closed: no player at all must not leave the bar without its parts"""
    said = subprocess.run([native, 'placing'], capture_output=True, text=True).stdout.split()
    assert [word for word in said if word != 'clear'] == ['3x5-0:4', '3x5-0:0', '3x5-0:9', '3x5-plain']


@pytest.mark.parametrize('speed, fps', [(90, 100), (90, 60), (-200, 144)])
def test_camera_turns_evenly(native, speed, fps):
    mean, worst = map(float, subprocess.run([native, 'smooth', str(speed), str(fps)], capture_output=True, text=True).stdout.split())
    assert abs(mean - speed) < 2 and worst < abs(speed) / 2
