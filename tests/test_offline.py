"""Checks that need no running game:  python -m pytest tests
They use the installed Deadlock (read only), or the game folder in MW_GAME. Tests of the C code are skipped without Visual Studio."""
import copy, json, os, pathlib, re, shutil, socket, struct, subprocess, sys, time, types, urllib.request
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build, install, laco, patcher, play


@pytest.fixture(scope='session')
def game():
    try:
        return play.find_game({'game': os.environ.get('MW_GAME')})
    except play.Problem as e:
        pytest.skip(str(e))


# ---- the changed DLLs

@pytest.fixture(scope='session')
def client(game):
    """client.dll before and after, and what is found in it (once for all tests: this takes seconds)"""
    stock = (game / 'citadel/bin/win64/client.dll').read_bytes()
    before, new = patcher.Image(stock), patcher.patch(stock)
    sym, _, site = patcher.locate(before)
    return types.SimpleNamespace(new=new, before=before, after=patcher.Image(new), sym=sym, site=site)


def test_client_gets_a_section_and_is_refused_a_second_time(client):
    assert len(client.after.sections) > len(client.before.sections)
    with pytest.raises(patcher.PatchError):
        patcher.patch(client.new)


def test_client_minimap_checks_for_missing_modifiers(client):
    before, after = client.before, client.after
    entry = client.site['minimap']
    jump = lambda at, n: at + n + struct.unpack('<i', after.mem[at + n - 4:at + n])[0]
    here = jump(entry, 5)
    none = entry + 5 + before.mem[entry + 4]                                    # where the game goes when there is no player
    code = after.mem[here:here + 30]
    assert code[:5] == b'\x48\x85\xC0\x0F\x84' and jump(here, 9) == none         # test rax, rax; je none
    assert code[9:16] == before.mem[entry + 5:entry + 12]                       # mov rbx, [rax + modifiers]
    assert code[16:21] == b'\x48\x85\xDB\x0F\x84' and jump(here + 16, 9) == none  # test rbx, rbx; je none
    assert code[25] == 0xE9 and jump(here + 25, 5) == entry + 12


def test_client_shows_the_mouse_pointer_with_the_free_camera_too(client):
    before, after = client.before, client.after
    place = client.site['cursor']
    assert before.mem[place - 3:place + 4] == b'\x83\xF8\x04\x75\x08\x32\xC0'        # cmp eax, 4 (free camera); jne on; xor al, al
    assert after.mem[place - 3:place + 4] == b'\x83\xF8\x04\xEB\x08\x32\xC0'         # jmp on


def test_client_works_out_the_stamina_of_every_player(client):
    before, after = client.before, client.after
    place = client.site['stamina']
    assert before.mem[place - 3:place + 5] == b'\x48\x3B\xC7\x75\x0C\x48\x8D\x8F'    # cmp rax, rdi (the watched player); jne past the call; lea rcx, ..
    assert after.mem[place - 3:place + 5] == b'\x48\x3B\xC7\x90\x90\x48\x8D\x8F'     # always on to the call
    assert after.mem[place + 5:place + 14] == before.mem[place + 5:place + 14]


def test_client_asks_what_the_second_view_can_see(client):
    """The game makes the view of a monitor without visibility data (r12 = 0); in that place mw_visible is asked now"""
    before, after = client.before, client.after
    place = client.site['view']
    assert before.mem[place:place + 5] == b'\x4C\x89\x64\x24\x40' and after.mem[place] == 0xE8       # mov [rsp+40h], r12 -> call
    hook = place + 5 + struct.unpack('<i', after.mem[place + 1:place + 5])[0]
    code = after.mem[hook:hook + 39]
    # call mw_visible; mov [rsp+80h], rax (= the caller's [rsp+40h]); then only add rsp, pop and ret: nothing else is allowed in the end of a function
    assert code[16] == 0xE8 and code[21:] == bytes.fromhex('4889842480000000 4883C420 4159 4158 58 C3')
    table, size = after.dirs[3]                                                                    # function table
    entries = [e[:2] for e in struct.iter_unpack('<III', after.mem[table:table + size])]
    assert (hook, hook + 39) in entries and entries == sorted(entries)                             # Windows can look through it when something fails


def test_client_messages_for_single_panels_go_through_the_mod(client):
    """Health, souls, the text in the middle and the list of effects ask whether a message is about the watched player: in a window that is somebody else"""
    before, after = client.before, client.after
    sym, site = client.sym, client.site
    handlers = {place: sym[f'game_message{i}'] for i, place in enumerate(site['message'])}
    handlers |= {site[key]: sym[key] for key in ('game_health_clear', 'game_souls_target')}
    assert len(set(handlers.values())) == 7
    for place, handler in handlers.items():
        assert before.mem[place:place + 3] == after.mem[place:place + 3] and before.target(place + 3) == handler        # lea rcx or r8, [handler]
        mod = after.target(place + 3)
        assert mod > before.code[1]                                                                 # now in the added section, and from there
        assert next(t for t in map(after.target, range(mod, mod + 0x100)) if t in handlers.values()) == handler         # on to the same handler


def test_client_health_bar_is_placed_through_the_mod(client):
    """It asks for the watched player before it puts its parts in place, and in the second view that is somebody else"""
    before, after = client.before, client.after
    entry = before.vtable('CCitadel_Hud_Health') + 0x40
    own, mod = (patcher.u64(image.mem, entry) - image.base for image in (before, after))
    assert own == client.sym['game_place']
    assert mod > before.code[1] and own in map(after.target, range(mod, mod + 0x100))                # in the added section, and from there on


def test_client_asks_the_mod_from_where_the_sound_is_heard(client):
    before, after = client.before, client.after
    entry = before.vtable('CSource2Client') + 0x1A0
    own, mod = (patcher.u64(image.mem, entry) - image.base for image in (before, after))
    assert own == client.sym['game_listener']
    assert mod > before.code[1] and own in map(after.target, range(mod, mod + 0x200))


def test_client_with_another_way_of_placing_the_listener_is_refused(client):
    other, f, mem = copy.copy(client.before), client.sym['game_listener'], bytearray(client.before.mem)
    mem[f:f + 66] = b'\x90' * 4 + mem[f:f + 62]                                  # the known code, but not at the start
    other.mem = bytes(mem)
    with pytest.raises(patcher.PatchError, match='listener'):
        patcher.locate(other)


def test_client_asks_the_mod_whose_hits_are_heard(client):
    before, after, site = client.before, client.after, client.site
    assert len(set(site['hits'])) == 9                                          # four for hits given, and five kinds of messages for certain players
    for at in site['hits']:
        assert before.mem[at] == after.mem[at] == 0xE8
        assert before.target(at + 1) == site['viewed'][0]
        assert after.target(at + 1) >= len(before.mem)                          # in the added section


@pytest.mark.parametrize('place, message', [(0, 'hit sounds'), (1, 'hits given'), (2, 'hits given'), (3, 'hits given'), (4, 'sounds for certain players'), (8, 'sounds for certain players')])
def test_client_with_other_hit_sounds_is_refused(client, place, message):
    other, at = copy.copy(client.before), client.site['hits'][place] + 1
    mem = bytearray(client.before.mem); struct.pack_into('<i', mem, at, client.site['viewed'][1] - at - 4)
    other.mem = bytes(mem)
    with pytest.raises(patcher.PatchError, match=message):
        patcher.locate(other)


def test_client_notices_of_purchases_go_through_the_mod(client):
    before, after, site, sym = client.before, client.after, client.site, client.sym
    assert before.target(site['bought'] + 3) == sym['game_bought'] and before.target(site['toast'] + 1) == sym['game_toast']
    assert after.target(site['bought'] + 3) >= len(before.mem) and after.target(site['toast'] + 1) >= len(before.mem)      # in the added section


def test_client_updates_for_every_picture_go_through_the_mod(client):
    """Crosshair, stamina, effects and more register a function for that event; in a window they must see the player of that window"""
    before, after = client.before, client.after
    assert len(client.site['picture']) == 37
    fronts, on = set(), set()
    for place, callback in client.site['picture']:
        assert before.mem[place - 3:place] == after.mem[place - 3:place] == b'\x48\x8D\x15' and before.target(place) == callback     # lea rdx, [callback]
        front = after.target(place)
        assert front > before.code[1] and after.mem[front:front + 3] == b'\x4C\x8D\x0D' and after.target(front + 3) == callback      # lea r9, [callback]
        assert after.mem[front + 7] == 0xE9                                                                                         # jmp mw_picture
        fronts.add(front); on.add(after.target(front + 8))
    assert len(fronts) == 37 and len(on) == 1


def test_client_asks_where_the_main_picture_goes(client):
    """four calls in the game's own drawing of the main view go to the C code, which calls what stood there before"""
    before, after = client.before, client.after
    sym, site = client.sym, client.site
    for place in 'viewport', 'widen', 'matrices', 'lookup':
        assert before.mem[site[place]] == after.mem[site[place]] == 0xE8, place
        assert before.target(site[place] + 1) == sym['game_' + place], place
        assert after.target(site[place] + 1) >= len(before.mem), place          # in the added section


@pytest.mark.parametrize('place', ['viewport', 'widen', 'matrices', 'lookup'])
def test_a_call_that_leads_out_of_the_code_is_refused(game, place):
    stock = bytearray((game / 'citadel/bin/win64/client.dll').read_bytes())
    img = patcher.Image(bytes(stock))
    at = patcher.locate(img)[2][place] + 1
    struct.pack_into('<i', stock, img.file_pos(at), img.sections[1][2] - at - 4)                  # the start of the section with the constants
    with pytest.raises(patcher.PatchError, match='out of the code'):
        patcher.patch(bytes(stock))


def test_scenesystem_is_checked_and_stays_as_it_is(game):
    stock = (game / 'bin/win64/scenesystem.dll').read_bytes()
    assert patcher.check_scenesystem(stock) == stock
    with pytest.raises(patcher.PatchError):
        patcher.check_scenesystem(stock.replace(b'\x48\x89\x51\x30\x48\x85\xD2\x75\x0B', bytes(9)))


def test_client_lock_around_the_model_list(client):
    """Three places change the game's list of models to update: each must take and release the same lock and lead back to where it came from"""
    before, after = client.before, client.after
    places = client.site['list']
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


def test_server_differs_only_by_the_two_switched_on_settings(game):
    stock = (game / 'citadel/bin/win64/server.dll').read_bytes()
    new = patcher.patch_server(stock)
    assert len(new) == len(stock) and [(a, b) for a, b in zip(stock, new) if a != b] == [(0, 1)] * 2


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
    for name in b'MwBack', b'MwBox', b'MwRoot', b'MwMonitor', b'MwFront', *(b'MwWindow%d' % n for n in range(6)):
        assert name in layout and name not in stock


def with_logos(tmp_path):
    from test_logos import png
    (tmp_path / 'logos').mkdir()
    (tmp_path / 'logos/Rats.png').write_bytes(png(4, 4))
    (tmp_path / 'logos/broken.png').write_bytes(b'no')
    return build.logos.clean(png(4, 4))


def test_the_logos_beside_the_settings_come_into_the_package(game, tmp_path, capsys):
    """made after a picture of the installed game; the script knows their numbers and names, and a broken one is only named"""
    picture = with_logos(tmp_path)
    number = build.logos.number(picture)
    vpk, _ = built(game, tmp_path)
    build.extract(vpk, build.logos.INSIDE.format(number), tmp_path / 'logo')
    file = (tmp_path / 'logo').read_bytes()
    assert file.endswith(picture) and file[:-len(picture)] and build.logos.MARK not in file[:-len(picture)]
    assert f'"logos": [["{number}", "Rats"]]' in (tmp_path / 'out/multiwatch.js').read_text(encoding='utf-8')
    assert 'broken.png: This is not a PNG file.' in capsys.readouterr().err


def test_without_the_games_pattern_there_are_no_logos_but_everything_else(game, tmp_path, monkeypatch, capsys):
    with_logos(tmp_path)
    monkeypatch.setattr(build.logos, 'STOCK', 'panorama/images/not_there_png.vtex_c')
    vpk, _ = built(game, tmp_path)
    assert vpk.is_file() and '"logos": []' in (tmp_path / 'out/multiwatch.js').read_text(encoding='utf-8')
    assert 'No team logos: ' in capsys.readouterr().err


@pytest.fixture
def stock_hud(game, tmp_path):
    build.extract(game / 'citadel/pak01_dir.vpk', build.LAYOUT, tmp_path / 'stock')
    return laco.dump_laco(str(tmp_path / 'stock'))


def slots(tree):
    return build.copied(tree)['ActiveAbilitiesMenu'][2]['slots'].split()


def test_small_hud_has_the_places_for_items_of_the_games_own_hud(stock_hud):
    parts = build.copied(stock_hud)
    assert parts['hud_signature'][:3] == ['CitadelHudAbilities', 'hud_signature', {'class': 'abilities', 'slots': 'signature_1 signature_2 signature_3 signature_4'}]
    assert slots(stock_hud)[:4] == ['item_1', 'item_2', 'item_3', 'item_4']
    kind, name, _, sections = parts['ModsContainer']
    blocks = [block for section in sections for block in section[3]]
    assert (kind, name) == ('Panel', 'ModsContainer') and {b[0] for b in blocks} == {'CitadelModsPurchasedPanel'}
    assert [b[1] for b in blocks][:2] == ['ModPurchasedPanelUniversal', 'ModPurchasedPanelUniversalLocked']
    assert all(b[2]['show_spectating_player_items'] == 'true' for b in blocks)


def test_small_hud_has_the_buffs_and_debuffs_of_the_games_own_hud(stock_hud):
    parts = build.copied(stock_hud)
    assert (parts['StatusEffects'][0], parts['StatusEffects'][2]['display_location']) == ('CitadelStatusEffect', 'healthbar')         # a second panel has the same id
    lists = parts['status_bars'][3] + [parts['hud_aura_modifiers']]
    assert [(p[0], p[2]['display_location']) for p in lists] == [('CitadelHudModifiers', 'center'), ('CitadelHudModifiers', 'left')]


def test_more_places_for_items_in_a_game_update_are_taken_over(stock_hud):
    menu, box = (laco.find_panel(stock_hud, name) for name in ('ActiveAbilitiesMenu', 'ModsContainer'))
    before = build.copied(stock_hud)
    next(c for c in menu['vecChildren'] if c.get('name') == 'slots')['child']['name'] += ' item_9'
    box['vecChildren'].append(build.panel('Panel', build.panel('CitadelModsPurchasedPanel', id='New', new='true')))
    after = build.copied(stock_hud)
    assert slots(stock_hud) == before['ActiveAbilitiesMenu'][2]['slots'].split() + ['item_9']
    assert after['ModsContainer'][3] == before['ModsContainer'][3] + [['Panel', '', {}, [['CitadelModsPurchasedPanel', 'New', {'new': 'true'}, []]]]]


def test_a_hud_without_the_place_for_items_is_refused(stock_hud):
    laco.find_panel(stock_hud, 'ModsContainer')['vecChildren'].pop(0)
    with pytest.raises(ValueError, match='no ModsContainer panel'):
        build.copied(stock_hud)


def test_console_commands(game, tmp_path):
    text = built(game, tmp_path)[1].read_text()
    for name in ('mw_toggle', 'mw_next', 'mw_prev', 'mw_swap', 'mw_hud', 'mw_split', 'mw_add', 'mw_select', 'mw_off', 'mw_options', 'mw_setup2', 'mw_setup_save', 'mw_camera24', 'mw_camera_next', 'mw_camera_save',
                 'mw_inset1', 'mw_inset24', 'mw_main24', 'mw_botmatch', 'mw_bots'):
        assert f'alias {name} ' in text


# ---- the options

@pytest.fixture
def options():
    """runs JavaScript with ui/options.js: `o` are the options made from these settings, `out` is what comes back"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')

    def run(code, settings={}):
        make = f'mwOptions({json.dumps(build.CHOICES)}, {json.dumps(build.choices(settings))}, {json.dumps(build.SETUPS)})'
        code = (ROOT / 'ui/options.js').read_text(encoding='utf-8') + f'const make = () => {make}, o = make(); let out; {code}; console.log(JSON.stringify(out));'
        r = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return run


def test_options_are_kept_until_the_next_time(options):
    line, chosen, again = options('''o.set('window', 'messages', 'none'); o.decide('all', 'items', false); o.set('keys', 'clean', 'g'); o.decide('all', 'border', 1);
        const next = make(); next.load(o.line()); out = [JSON.parse(o.line()), o.chosen, next.chosen]''')
    assert line == {'window': {'messages': 'none'}, 'show': {'items': False}, 'keys': {'clean': 'g'}}        # the border is as in settings.json
    assert again == chosen


def test_options_read_the_line_of_the_version_without_options(options):
    window = options("o.load('1 100 -20 800 0 1'); out = o.chosen.window")
    assert (window['x'], window['width'], window['hud'], window['open']) == (100, 800, False, True)
    assert window['y'] == build.CHOICES['window']['y']['default']               # -20 is not possible


SETTINGS = {group: value for group, value in build.choices({}).items() if group != 'styles'}           # the styles are not something to choose from game to game


@pytest.mark.parametrize('line', ['null', '7', '[]', '{"window": 5, "nonsense": {"x": 1}}', '{"window": {"border": 99, "x": "5", "bar": "top", "hud": 1, "shadow": null}}',
                                  '{"keys": {"next": "space"}, "show": {"name": "no"}, "__proto__": {"window": {"border": 3}}}'])
def test_options_leave_out_what_is_not_possible(options, line):
    assert options(f'o.load({json.dumps(line)}); out = o.chosen') == SETTINGS


def test_a_damaged_line_changes_nothing(options):
    assert options('''try { o.load('{"window": {"bor') } catch (e) {} out = o.chosen''') == SETTINGS


def test_a_key_does_one_thing(options):
    keys = options("o.set('keys', 'next', 'h'); out = o.chosen.keys")
    assert (keys['next'], keys['hud'], keys['toggle']) == ('h', '', 'v')


def test_a_kept_key_is_taken_from_what_has_it_now(options):
    keys = options('''o.load('{"keys": {"next": "pad_3", "swap": "v", "toggle": "x"}}'); out = o.chosen.keys''')
    assert (keys['next'], keys['player_3'], keys['swap'], keys['toggle']) == ('pad_3', '', 'v', 'x')


def test_a_page_goes_back_to_the_settings(options):
    out = options("o.set('window', 'views', 4); o.set('window', 'messages', 'none'); o.reset([['window', 'views']]); out = o.chosen.window", {'window': {'views': 3}})
    assert (out['views'], out['messages']) == (3, 'none')


def test_a_key_that_goes_back_to_the_settings_is_taken_from_what_has_it_now(options):
    keys = options("o.set('keys', 'next', 'pad_3'); o.reset([['keys', 'player_3']]); out = o.chosen.keys")
    assert (keys['next'], keys['player_3']) == ('', 'pad_3')


def test_settings_and_game_accept_the_same_values(options):
    values = [True, False, 0, 1, 8, 9, 24, 25, -1, 2.5, 640, 100, 20000, '', 'x', 'pad_0', 'space', 'team', '#FFEFD7', '#FFEFD740', '#FFF', 'red', 'always', None, [], {},
              '0 0 360', '10 20 1600', '0 0 359', '0 0 1601', '0 0 000', '0 0', '\u0661 0 480']
    in_game = options(f'''out = []; for (const group in o.rules) for (const name in o.rules[group]) for (const value of {json.dumps(values)}) {{
        const one = make(); one.load(JSON.stringify({{ [group]: {{ [name]: value }} }})); out.push(one.chosen[group][name] === value); }}''')
    assert in_game == [build.fits(rule, value) for rules in build.CHOICES.values() for rule in rules.values() for value in values]
    assert [value for value in values if build.fits(build.CHOICES['places']['window_2'], value)] == ['', '0 0 360', '10 20 1600']


def test_settings_file_lists_all_choices():
    settings, groups = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8')), {**build.CHOICES, **build.DOCK}
    assert {group: list(settings[group]) for group in groups} == {group: list(rules) for group, rules in groups.items()}
    assert build.choices(settings, groups) == build.choices({}, groups) and settings['setups'] == build.STANDARD


SETUP = {'name': 'Mid boss', 'key': 'f13', 'split': True, 'tiles': 'main', 'sound': 1, 'look': {'items': False, 'border': 3},
         'views': [{'player': 0, 'place': '', 'camera': '', 'look': {}}, {'player': 7, 'place': '', 'camera': '-120 3500 700.5 25 -90.25', 'look': {'hud': False}}]}


SIMPLE = {name: False for name in ('level', 'souls', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts', 'purchases')}
STREAM = {'border': 2, 'border_color': 'team', 'box': 'hidden'}


def test_ready_made_looks(options):
    """everything that a look does not mention is as in settings.json; the one there at the start is Full"""
    names, first, simple, stream, full = options("""const look = () => ({ n: o.styleAt('all'), ...JSON.parse(o.line()) }); out = [o.styles.map((s) => s.name), look()];
        for (const n of [1, 3, 2]) { o.useStyle('all', n); out.push(look()); }""")
    assert names == ['Simple', 'Full', 'Stream'] and first == full == {'n': 2}
    assert simple == {'n': 1, 'show': SIMPLE} and stream == {'n': 3, 'window': STREAM}


def test_a_look_counts_from_the_settings_file(options):
    """what the user has set there is the base of every look"""
    out = options("out = [o.styleAt('all')]; o.useStyle('all', 1); out.push(o.chosen.window.border, o.chosen.show.items); o.useStyle('all', 2); out.push(o.styleAt('all'), o.chosen.window.border, o.chosen.show.buffs)", {'window': {'border': 4}, 'show': {'buffs': False}})
    assert out == [2, 4, False, 2, 4, False]


# the look of three setups: `now()` is what the setup in use shows, `go(n)` changes to another one, as useSetup() in multiwatch.js does
LOOKS_OF_SETUPS = "const now = (...names) => names.map((name) => o.valueAt('scene', name)), go = (n) => { o.set('window', 'scene', n); o.wear(); }, kept = () => JSON.parse(o.line()); out = []; "


def test_every_setup_has_a_look_of_its_own(options):
    out = options(LOOKS_OF_SETUPS + """o.decide('scene', 'items', false); out.push(now('items')); go(3); out.push(now('items')); o.decide('scene', 'border', 5); go(2); out.push(now('items', 'border')); go(3); out.push(now('items', 'border'));
        const next = make(); next.load(o.line()); out.push(next.chosen.window.scene, next.chosen.window.border, next.chosen.show.items, kept().show || null)""")
    assert out == [[False], [True], [False, 1], [True, 5], 3, 5, True, None]


def test_the_look_of_all_setups_at_once(options):
    """what a setup or a view has of its own stays, also when the value for all setups was the same in between"""
    out = options(LOOKS_OF_SETUPS + """o.decide('scene', 'items', false); o.decide(1, 'items', true); go(3); o.decide('all', 'items', false); out.push(now('items')); go(2); out.push(now('items'), o.seen(1, 'items'));
        o.decide('all', 'items', true); out.push(now('items'), o.seen(1, 'items'), kept().show || null)""")
    assert out == [[False], [False], True, [False], True, None]


def test_one_view_can_look_different(options):
    out = options(LOOKS_OF_SETUPS + """o.decide(1, 'items', false); o.decide(1, 'border', 4); out.push([0, 1, 2].map((i) => o.seen(i, 'items')), kept().setups[1].views); o.decide('scene', 'items', false); o.decide(1, 'border', 1);
        out.push([0, 1].map((i) => o.seen(i, 'items')), kept().setups[1])""")
    assert out[:2] == [[True, False, True], [{}, {'look': {'items': False, 'border': 4}}]]
    assert out[2:] == [[False, False], {'name': 'One window', 'key': 'f6', 'look': {'items': False}, 'views': [{}, {'look': {'items': False}}]}]


def test_a_key_changes_the_look_only_for_now(options):
    """also where a view has a look of its own; the next setup, or the next start, brings back what was kept"""
    out = options(LOOKS_OF_SETUPS + """o.decide(1, 'items', true); o.decide('scene', 'souls', false); const line = o.line(); o.set('show', 'items', false); o.set('window', 'hud', false);
        out.push(now('items', 'hud'), o.seen(1, 'items'), o.line() === line); go(2); out.push(now('items', 'hud', 'souls'))""")
    assert out == [[False, False], False, True, [True, True, False]]


def test_what_is_on_the_screen_becomes_the_look_of_a_setup(options):
    out = options(LOOKS_OF_SETUPS + """o.decide('all', 'level', false); o.decide(1, 'items', false); o.set('show', 'souls', false); out.push(o.worn(3))""")
    assert out == [{'look': {'souls': False}, 'views': [{}, {'items': False}, {}]}]


def test_without_a_setup_in_use_a_change_counts_for_all(options):
    out = options(LOOKS_OF_SETUPS + """o.drop(2); out.push(o.chosen.window.scene, !o.scene()); o.decide('scene', 'items', false); go(1); out.push(now('items'), o.chosen.setups.length); o.set('window', 'scene', 5); o.drop(1); out.push(o.chosen.window.scene)""")
    assert out == [0, True, [False], 5, 4]


def test_a_view_that_the_setup_does_not_have_yet(options):
    """someone has opened one more window: its look is kept with the setup, not for all views"""
    assert options(LOOKS_OF_SETUPS + "o.decide(3, 'items', false); out.push(now('items'), o.seen(3, 'items'), kept(), o.worn(4).views[3])") == [[True], False, {}, {'items': False}]


@pytest.mark.parametrize('scope', ["'all'", "'scene'", '0'])
def test_a_new_view_keeps_its_look_when_another_one_changes(options, scope):
    assert options(LOOKS_OF_SETUPS + f"o.decide(3, 'border', 6); o.decide({scope}, 'border', 4); out.push(o.seen(0, 'border'), o.seen(3, 'border'))") == [4, 6]


def test_where_something_has_a_value_of_its_own(options):
    """for all setups: whether the setup in use hides the change"""
    out = options(LOOKS_OF_SETUPS + """const owns = () => out.push(['all', 'scene', 0, 1].map((at) => o.owns(at, 'items'))); owns(); o.decide(1, 'items', false); owns(); o.decide('scene', 'items', false); owns();
        o.resetLook(1); owns(); o.resetLook('scene'); owns(); o.set('show', 'items', false); owns(); go(3); owns()""")
    assert out == [[False] * 4, [True, False, False, True], [True, True, False, True], [True, True, False, False], [False] * 4, [True, True, False, False], [False] * 4]


def test_the_look_for_all_setups_as_it_was_in_the_beginning(options):
    out = options(LOOKS_OF_SETUPS + "o.decide('all', 'items', false); o.decide('scene', 'souls', false); o.decide('all', 'border', 6); o.resetLook('all'); out.push(now('items', 'souls', 'border'), kept().show || null)")
    assert out == [[True, False, 1], None]


def test_a_ready_made_look_for_one_setup_or_one_view(options):
    out = options(LOOKS_OF_SETUPS + """o.useStyle(1, 1); out.push(o.styleAt(1), o.styleAt('scene'), o.styleAt('all')); o.useStyle('scene', 3); out.push(o.styleAt(1), o.styleAt('scene'), o.styleAt('all'), now('box'));
        o.decide('scene', 'souls', false); out.push(o.styleAt('scene')); go(3); out.push(o.styleAt('scene'))""")
    assert out == [1, 2, 2, 1, 3, 2, ['hidden'], 0, 2]


def test_the_look_that_all_setups_have_anyway_is_none_of_its_own(options):
    """trying the ready-made looks and going back leaves nothing behind"""
    assert options(LOOKS_OF_SETUPS + "o.useStyle('scene', 3); o.useStyle('scene', 2); o.useStyle(1, 1); o.useStyle(1, 2); out.push(kept())") == [{}]


def test_a_ready_made_look_by_number_or_name(options):
    """a number is always the place in the list"""
    assert options("o.styles[2].name = '1'; o.styles[0].name = 'Größe'; out = ['1', '3', '4', 'full', '', 'x'].map(o.styleOf)") == [1, 3, 0, 2, 0, 0]


AT, THERE = '-120 3500 700.5 25 -90.25', '1 2 3 4 5'


def test_saved_cameras_are_kept_until_the_next_time(options):
    out = options(f"""out = [o.addCamera({{ at: '{AT}' }}), o.addCamera({{ at: '{THERE}', name: 'Mid', key: 'v' }}), o.addCamera({{ at: 'nowhere' }}), o.addCamera({{}})]; const next = make(); next.load(o.line());
        out.push(next.chosen.cameras, next.chosen.keys.toggle, JSON.parse(o.line()).cameras.length)""")
    assert out[:4] == [1, 2, 0, 0] and out[4] == [{'number': 1, 'name': 'Camera 1', 'key': '', 'at': AT}, {'number': 2, 'name': 'Mid', 'key': 'v', 'at': THERE}] and out[5:] == ['', 2]


def test_a_camera_keeps_its_number(options):
    """buttons outside the game name it; a number that is free again goes to the next new camera"""
    out = options(f"for (let i = 0; i < 3; i++) o.addCamera({{ at: '{AT}' }}); o.dropCamera(2); out = [o.chosen.cameras.map((c) => c.number), o.camera(3).name, o.addCamera({{ at: '{THERE}' }}), o.chosen.cameras.map((c) => c.number)]")
    assert out == [[1, 3], 'Camera 3', 2, [1, 2, 3]]
    assert options(f"for (let i = 0; i < 30; i++) o.addCamera({{ at: '{AT}' }}); out = [o.chosen.cameras.length, o.addCamera({{ at: '{AT}' }})]") == [24, 0]


def test_a_setup_shows_a_saved_camera(options):
    """the setup means the camera, so a camera that is saved again moves in the setup too; without the camera the setup keeps the place"""
    out = options(f"""o.addCamera({{ at: '{AT}' }}); const n = o.add({{ views: [{{}}, {{ camera: '#1' }}] }}), view = () => o.chosen.setups[n - 1].views[1].camera; out = [view(), o.where(view())]; o.camera(1).at = '{THERE}'; out.push(o.where(view()));
        const next = make(); next.load(o.line()); out.push(next.chosen.setups[n - 1].views[1].camera); o.dropCamera(1); out.push(view(), o.where(''), o.where('#7'))""")
    assert out == ['#1', AT, THERE, '#1', THERE, '', '']


@pytest.mark.parametrize('line, window', [({'window': {'buttons': 'never', 'shadow': 0, 'sound_follows': True, 'bar': 'inside', 'corners': 9}}, {'buttons': False, 'shadow': False, 'sound': -1}),
                                          ({'window': {'buttons': 'ctrl', 'shadow': 30, 'sound_follows': False, 'sound': 2, 'scoreboard': 'alone'}}, {'sound': 2})])
def test_what_was_saved_before_there_were_scenes(options, line, window):
    line['setups'], line['own'] = [{'name': 'Old', 'hud': False, 'views': [{}, {'camera': AT}]}], {'show': {'items': False}}
    out = options(f'o.load({json.dumps(json.dumps(line))}); out = [JSON.parse(o.line()), o.chosen.setups]')
    assert out == [{'window': window, 'setups': [{'name': 'Old', 'look': {'hud': False}, 'views': [{}, {'camera': AT}]}]},
                   [{'name': 'Old', 'key': '', 'split': False, 'tiles': 'equal', 'sound': 0, 'look': {'hud': False},
                     'views': [{'player': 0, 'place': '', 'camera': '', 'look': {}}, {'player': 0, 'place': '', 'camera': AT, 'look': {}}]}]]


@pytest.mark.parametrize('word, number', [('1', 1), ('stream', 3), ('full', 2), ('own', 0), ('4', 0), ('', 0), ('0', 0), ('constructor', 0)])
def test_a_look_by_number_or_name(options, word, number):
    assert options(f'out = o.styleOf({json.dumps(word)})') == number


@pytest.mark.parametrize('styles', [5, [5], [{}], [{'name': 'A', 'keys': {}}], [{'name': 'A', 'show': {'items': True}}], [{'name': 'A', 'look': {'border': 99}}], [{'name': 'A', 'look': {'guide': True}}],
                                    [{'name': 'A', 'look': {'x': 5}}], [{'name': 'A'}] * 7])
def test_looks_that_are_not_possible(styles):
    with pytest.raises(ValueError):
        build.choices({'styles': styles})


def test_the_settings_file_has_the_ready_made_looks():
    given = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8'))
    assert build.choices(given)['styles'] == build.choices({})['styles'] and given['window']['guide'] is True


def test_a_setup_is_kept_until_the_next_time(options):
    n, line, chosen, again = options(f'''const n = o.add({json.dumps(SETUP)}), next = make(); next.load(o.line()); out = [n, JSON.parse(o.line()), o.chosen, next.chosen]''')
    assert n == len(build.STANDARD) + 1 and chosen['setups'][-1] == SETUP and again == chosen
    assert line == {'setups': [*build.STANDARD, {**SETUP, 'views': [{}, {'player': 7, 'camera': '-120 3500 700.5 25 -90.25', 'look': {'hud': False}}]}]}      # without what is not special
    assert options('out = o.line()') == '{}'


def test_a_key_is_for_a_setup_or_for_an_action(options):
    keys, setups, line = options("const [a, b] = o.chosen.setups; o.setKey(a, 'v'); o.setKey(b, 'f8'); o.setKey('hud', 'f9'); out = [o.chosen.keys, o.chosen.setups.map((s) => s.key), o.line()]")
    assert (keys['toggle'], keys['hud'], setups) == ('', 'f9', ['v', 'f8', '', '', 'f10', 'f11'])
    assert options(f'o.load({json.dumps(line)}); out = [o.chosen.keys, o.chosen.setups.map((s) => s.key)]') == [keys, setups]
    assert options("o.setKey('hud', 'f9'); o.resetSetups(); out = o.chosen.setups.map((s) => s.key)") == ['f5', 'f6', 'f8', '', 'f10', 'f11']


def test_setups_that_are_not_possible_are_left_out(options):
    given = [None, 5, {}, {'views': []}, {'views': [{}] * 7}, {'views': 'x'}, {'views': [{'player': 13, 'place': '1 2', 'camera': '#3', 'look': {'items': 1, 'keys': True}}], 'name': 'a\nb', 'key': 'space', 'sound': 6, 'look': 7}]
    assert options(f'o.load(JSON.stringify({{ setups: {json.dumps(given)} }})); out = o.chosen.setups') == build.setups([{'views': [{}]}])
    assert len(options(f'o.load(JSON.stringify({{ setups: Array(20).fill({{ views: [{{}}] }}) }})); out = o.chosen.setups')) == 12


def test_names_of_setups(options):
    assert options('''const s = o.chosen.setups; o.rename(s[0], '  Süd "1" <b>  '); o.rename(s[1], ' '); o.rename(s[2], 'x'.repeat(25)); o.rename(s[3], 'a' + String.fromCharCode(10) + 'b');
        o.add({ name: 'Side by side', views: [{}] }); o.add({ views: [{}] }); out = o.chosen.setups.map((s) => s.name)''') == [
        'Süd "1" <b>', 'Scene 2', 'Side by side', 'One large, two small', 'Left team', 'Right team', 'Scene 7', 'Scene 8']


def test_settings_and_game_accept_the_same_setups(options):
    values = {'name': ['', 'ok', 'x' * 24, 'x' * 25, 'a\tb', 'é"\\', 5], 'place': ['', '0 0 360', '0 0 359'], 'player': [0, 12, 13, '1', 1.5],
              'camera': ['', '1 2 3 4 5', '-1.5 2 3 4.25 -5', '1 2 3 4', '#0', '#100', '1 2 3 4 5 6', '1.234 2 3 4 5', '100000 2 3 4 5', '1  2 3 4 5', '1,5 2 3 4 5']}
    for name, list_ in values.items():
        rule = {**build.SETUPS['setup'], **build.SETUPS['view']}[name]
        where = 'views[0]' if name in build.SETUPS['view'] else name
        in_game = options(f'''out = {json.dumps(list_)}.map((value) => {{ const s = o.make({{ views: [{{ {name}: value }}], {name}: value }}); return s.{where}{'.' + name if where != name else ''} === value; }})''')
        assert in_game == [build.fits(rule, value) or value == rule['default'] for value in list_], name


@pytest.mark.parametrize('settings, words', [
    ({'setups': {}}, 'list'), ({'setups': [{'views': [{}]}] * 13}, 'at most 12'), ({'setups': [{'name': 'x'}]}, 'setup 1'), ({'setups': [{'views': [{}] * 7}]}, '1 to 6'),
    ({'setups': [{'views': [{'player': 13}]}]}, 'view 1 of setup 1'), ({'setups': [{'views': [{}], 'look': {'keys': 1}}]}, 'the look of setup 1'),
    ({'cameras': [{'name': 'x'}]}, 'camera 1 must have a place'), ({'cameras': [{'at': '1 2 3'}]}, 'camera 1'), ({'cameras': [{'at': '1 2 3 4 5'}] * 25}, 'at most 24'),
    ({'cameras': [{'at': '1 2 3 4 5', 'number': 2}] * 2}, 'same "number"'), ({'setups': [{'views': [{'camera': '#2'}]}], 'cameras': [{'at': '1 2 3 4 5'}]}, 'needs camera 2'),
    ({'cameras': [{'at': '1 2 3 4 5', 'key': 'v'}]}, None), ({'cameras': [{'at': '1 2 3 4 5', 'key': 'g'}], 'keys': {'toggle': 'g'}}, 'there twice'), ({'setups': [{'views': [{}], 'colour': 1}]}, 'colour'),
    ({'setups': [{'views': [{}], 'key': 'v'}], 'keys': {'toggle': 'v'}}, 'there twice'), ({'keys': {'toggle': 'n', 'add': 'n'}}, 'there twice')])
def test_mistakes_in_the_settings_are_named(settings, words):
    if not words:                                                               # no mistake: only a default key that was chosen for something else
        assert build.choices(settings)['keys']['toggle'] == ''
        return
    with pytest.raises(ValueError, match=words):
        build.choices(settings)


def test_settings_file_of_the_version_without_options_still_works():
    chosen = build.choices({'window': {'open': False, 'x': 5}, 'keys': {'toggle': 'n'}})
    assert (chosen['window']['open'], chosen['window']['x'], chosen['window']['box'], chosen['keys']['toggle'], chosen['show']['name']) == (False, 5, 'own', 'n', True)
    assert (chosen['keys']['add'], chosen['keys']['split']) == ('', 'l')       # n was free in that version


@pytest.mark.parametrize('larger', [False, True])
def test_split_screen_leaves_no_gap(options, larger):
    """in 1/240 of the screen: from one to six pictures, the main one first and in the top left corner, where the game can draw it"""
    for count, tiles in enumerate(options(f'out = [1, 2, 3, 4, 5, 6].map((n) => mwTiles(n, {json.dumps(larger)}))'), 1):
        places = [(x + i, y + j) for x, y, w, h in tiles for i in range(w) for j in range(h)]
        assert len(tiles) == count and tiles[0][:2] == [0, 0]
        assert len(places) == len(set(places)) == 240 * 240 and max(map(max, places)) == 239


# ---- the script, on a stand-in for the game's UI

ITEMS = {'show_cooldowns': 'true', 'show_spectating_player_items': 'true'}
STOCK = {                                                                       # as build.copied() finds it since the update of 24 December 2026
    'hud_passive_items': ['CitadelHudPassiveAbilities', 'hud_passive_items', {'class': 'items passive_items'}, []],
    'hud_signature': ['CitadelHudAbilities', 'hud_signature', {'class': 'abilities', 'slots': 'signature_1 signature_2 signature_3 signature_4'}, []],
    'ActiveAbilitiesMenu': ['ActiveAbilitiesMenu', 'ActiveAbilitiesMenu', {'class': 'active_abilities', 'slots': 'item_1 item_2 item_3 item_4 item_5'}, []],
    'ModsContainer': ['Panel', 'ModsContainer', {'class': 'ModsContainer'}, [
        ['Panel', '', {'class': 'ModSection'}, [['CitadelModsPurchasedPanel', 'ModPurchasedPanelUniversal', {'mod_category': 'Universal', **ITEMS}, []]]],
        ['Panel', '', {'class': 'ModSection'}, [['CitadelModsPurchasedPanel', 'ModPurchasedPanelChristmasBroker', {'christmas_broker': 'true', **ITEMS}, []]]]]],
    'StatusEffects': ['CitadelStatusEffect', 'StatusEffects', {'class': 'under_reticle', 'display_location': 'healthbar', 'max_modifiers': '6'}, []],
    'status_bars': ['Panel', 'status_bars', {'acceptinput': 'false'}, [['CitadelHudModifiers', 'hud_modifiers', {'class': 'center_modifiers', 'display_location': 'center'}, []]]],
    'hud_aura_modifiers': ['CitadelHudModifiers', 'hud_aura_modifiers', {'display_location': 'left'}, []],
}

@pytest.fixture
def ui():
    """runs the script as the game would, 12 players and player 1 in the main view; `kept` is what it saved the last time. For the functions see
    the end of panorama.js"""
    if not shutil.which('node'):
        pytest.skip('no Node.js')

    def run(code, settings={}, kept='-', before='', logos=()):
        settings = {**settings, 'window': {'guide': False, **settings.get('window', {})}}              # or the page to start with would be open in every test
        code = '\n'.join([(ROOT / 'tests/panorama.js').read_text(encoding='utf-8'), f'const out = []; root.attributes.mw_saved = {json.dumps(kept)};', before, build.script(settings, STOCK, pictures=logos),
                          f'wait(1.2); {code}; wait(1.2); console.log(JSON.stringify(out));'])
        r = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return run


def apart(places):
    """no two of these rectangles share any place"""
    return all(a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1] for i, a in enumerate(places) for b in places[:i])


def test_every_small_hud_has_all_places_for_items(ui):
    out = ui('''for (let i = 0; i < 5; i++) key('n');
        key('l');
        for (const k of [0, 1, 5]) { const box = find('ModsContainer', k);
        out.push([find('ActiveAbilitiesMenu', k).slots, box.GetParent().id, box.Children().map((s) => s.GetChild(0)).map((p) => [p.id, p.mod_category || p.christmas_broker])]); }''')
    assert out == [['item_1 item_2 item_3 item_4 item_5', 'LowerLeft', [['ModPurchasedPanelUniversal', 'Universal'], ['ModPurchasedPanelChristmasBroker', 'true']]]] * 3


# What the game would make of the styles of view k, every place in whole pixels; u: pixels per unit of its small HUD.
# blocks: columns, width of a column and number of places, as measured in live matches; slots: active items
LAID_OUT = '''function layout(k, u, blocks, slots) {
        const items = find('ModsContainer', k), abilities = find('hud_signature', k), actives = find('ActiveAbilitiesMenu', k), end = [];
        const shrink = parseFloat(items.style.uiScale || 100) / 100;
        Object.defineProperty(find('MwHud', k), 'actualuiscale_x', { value: u, configurable: true });
        Object.defineProperty(items, 'actualuiscale_x', { value: u * shrink, configurable: true });
        let x = 12 * u;
        items.at = { x, y: 0 };
        items.Children().forEach((block, i) => {
            const [columns, width, places] = blocks[i];
            if (places && !block.FindChildTraverse('ModIcon0')) for (let n = 0; n < places; n++) new Panel('CitadelModIcon', block.GetChild(0), 'ModIcon' + n);
            block.at = { x, y: 0 }; block.size = [columns * Math.floor(width * u * shrink), 102 * u * shrink]; x += block.size[0];
            if (places) end[0] = x / u;
        });
        abilities.size = [4 * Math.ceil(100 * u), 235 * u]; end[1] = 4 * Math.ceil(100 * u) / u;
        actives.size = [slots * Math.ceil(66 * u), 80 * u]; actives.at = { x: slots ? 1260 * u - actives.size[0] : NaN, y: 0 }; end[2] = slots ? 1260 - actives.size[0] / u : 1280;
        return [parseFloat(abilities.style.marginLeft), parseFloat(items.style.uiScale), actives.style.marginBottom, ...end];
    }
    '''
NORMAL, BRAWL = [[6, 52, 12], [2, 41, 4]], [[10, 51, 20], [2, 52, 0]]       # with the four places of the Broker; all items in one block, the other one is not used


@pytest.mark.parametrize('scale', [1, 0.5, 0.37])               # of the small HUD
@pytest.mark.parametrize('blocks, slots, left, size', [
    (NORMAL, 5, 510, 100),
    (BRAWL, 5, 526, 100),
    ([[11, 51, 22], [2, 52, 0]], 5, 526, 90),                   # more than fit at full size
    (NORMAL, 6, 460, 100),                                      # one more active item
    (BRAWL, 0, 526, 100)])                                      # active items switched off
def test_abilities_fit_between_the_items_of_every_match(ui, blocks, slots, left, size, scale):
    out = ui(LAID_OUT + '''const now = () => layout(1, world.scale * %s, %s, %d);
        for (let i = 0; i < 12; i++) { now(); wait(0.15); if (i > 7) out.push(now()); }
        hud.RemoveClass('replay_playback'); wait(0.3); key('t'); wait(0.05); now(); wait(0.3); out.push(now())''' % (scale, json.dumps(blocks), slots))
    x, percent, above, end, width, start = out[0]
    assert out == [out[0]] * 5 and above == '20px'             # stays so, also with the new panels for another player of a live match
    assert abs(x - left) < 15 and abs(percent - size) < 8
    assert end < x + 5 and x + width < start + 5               # at the edges of the abilities 10 units are empty


@pytest.mark.parametrize('blocks', [NORMAL, BRAWL])
@pytest.mark.parametrize('count, k', [(2, 1), (3, 2), (4, 3), (5, 4), (6, 5)])
def test_the_map_covers_no_abilities_in_a_split_screen(ui, count, k, blocks):
    """the last part of the screen has the map in its corner, 248 units wide; the items there get smaller if they must"""
    out = ui(LAID_OUT + '''key('l'); for (let i = 2; i < %d; i++) key('n');
        const k = %d, { place } = views().find((v) => v.k === k), scale = parseFloat(find('MwHud', k).style.uiScale) / 100, now = () => layout(k, world.scale * scale, %s, 5);
        for (let i = 0; i < 12; i++) { now(); wait(0.15); if (i > 7) out.push(now()); }
        out.push([place[0] + place[2], (place[2] - 248) / scale])''' % (count, k, json.dumps(blocks)))
    right, map_at = out.pop()
    x, percent, above, end, width, _ = out[0]
    assert right == 1920 and out == [out[0]] * 4 and float(above[:-2]) > 300
    assert end < x + 5 and x + width < map_at + 5
    assert percent == (100 if count < 5 else pytest.approx(94 if blocks is NORMAL else 72, abs=4))


def test_views_up_to_five(ui):
    out = ui("for (let i = 0; i < 5; i++) { out.push(views()); key('n'); } out.push(views(), notice())")
    for count, there in enumerate(out[:5], 1):
        assert [v['player'] for v in there] == list(range(2, 2 + count)) and [v['active'] for v in there] == [False] * (count - 1) + [count > 1]
        assert apart([v['place'] for v in there])
    assert out[5] == out[4] and out[6].startswith('More than 5')


def test_closing_views(ui):
    out = ui("key('n'); key('n'); press('MwClose', 2); out.push(players()); press('MwClose', 1); out.push(players()); press('MwClose', 3); out.push(players(), wanted()); key('v'); out.push(players())")
    assert out == [[2, 4], [4], [], [0] * 6, [4]]
    assert ui("key('n'); key('n'); press('MwClose', 2); press('MwClose', 2); out.push(players())") == [[2, 4]], 'a second click on the same button'


def test_buttons_below_the_portraits(ui):
    """left: this player in the active view, right: in one more view; somebody who has a view already keeps it"""
    out = ui("pick(9); out.push(players()); pick(5, 'oncontextmenu'); out.push(players()); pick(9); out.push(views().map((v) => v.active)); pick(7); out.push(players()); pick(5, 'oncontextmenu'); out.push(players())")
    assert out == [[9], [9, 5], [True, False], [7, 5], [7, 5]]


@pytest.mark.parametrize('tiles', ['equal', 'main'])
def test_split_screen(ui, tiles):
    """the pictures fill the screen, the game hears which part is the main one's, and nobody is there twice"""
    out = ui("key('l'); for (let i = 0; i < 5; i++) { out.push([views(), wanted(), root.attributes.mw_pane]); key('n'); }", {'window': {'tiles': tiles}})
    for count, (there, wanted, pane) in enumerate(out, 2):
        places = [v['place'] for v in there]
        assert len(there) == count and apart(places) and sum(w * h for _, _, w, h in places) == pytest.approx(1920 * 1080)
        assert there[0]['k'] == 0 and places[0][:2] == [0, 0] and pane == round(places[0][2] / 8) * 256 + round(places[0][3] / 4.5)
        assert sorted(v['player'] for v in there) == sorted(n for n in wanted if n) == list(range(1, count + 1))


BARS = {'window': {'objectives': True}}


def test_the_games_bars_of_objectives_do_not_lie_on_the_views_of_a_split_screen(ui):
    """they are back outside it, with the option, and as soon as the views are closed"""
    out = ui(NOW + """const boss = new Panel('Panel', hud, 'objectives_health_friendly'), look = () => { wait(0.3); out.push(boss.visible); };
        look(); key('l'); look(); order('set objectives on'); look(); order('set objectives off'); look(); key('v'); look(); key('v'); look(); key('l'); look();""")
    assert out == [True, False, True, False, True, False, True]


def test_the_right_name_takes_the_corner_with_the_number_of_spectators(ui):
    """as the left name has the left corner; the number is back as soon as no name is there"""
    out = ui(NOW + """const count = new Panel('Panel', hud, 'spectator_count');
        const look = () => { wait(0.3); out.push([find('MwInside', 1).style.marginTop, root.children[1].BHasClass('MwRight'), count.style.opacity || null]); };
        look(); key('l'); look(); order('set name off'); look(); order('set team off'); look(); order('set name on'); look(); key('l'); look();""", {'teams': {'name_1': 'Rats', 'name_2': 'Cats'}})
    assert out == [['8px', False, None], ['8px', True, '0'], ['8px', True, '0'], ['8px', True, None], ['8px', True, '0'], ['8px', False, None]]


def test_the_names_in_both_corners_are_below_the_games_frame_rate(ui):
    """and below the ping, which a live match shows under it"""
    out = ui(NOW + """const [rate, ping] = ['frame_time_label', 'net_basic_ping'].map((id) => new Panel('Label', hud, id));
        [rate, ping].forEach((p, i) => { p.at = { x: 0, y: (8 + 18 * i) * world.scale }; p.size = [180, 18 * world.scale]; });
        const look = () => { wait(0.3); out.push([0, 1].map((k) => find('MwInside', k).style.marginTop)); };
        key('l'); look(); ping.visible = false; look(); rate.visible = false; look();""")
    assert out == [['44px', '44px'], ['26px', '26px'], ['8px', '8px']]


def test_buttons_below_the_games_bars_when_two_views_meet_there(ui):
    out = ui(NOW + """const boss = new Panel('Panel', hud, 'objectives_health_friendly'), attacked = new Panel('Panel', boss, 'team_enemy_container');
        const tops = () => { wait(0.3); out.push(parseFloat(find('MwTools', 0).style.marginTop)); };
        attacked.at = { x: 0, y: 120 * world.scale }; attacked.size = [433, 110 * world.scale];
        key('l'); wait(1); tops(); order('set objectives off'); tops();""", BARS)
    assert out == [242, 194]


def test_name_between_the_games_display_of_the_mid_boss_and_the_crosshair(ui):
    """the display hangs between the portraits, where a picture in the middle has its name and buttons; the others keep their place"""
    out = ui("""const boss = new Panel('Panel', hud, 'objectives_health_friendly'), teams = new Panel('Panel', boss, 'player_teams_container');
        const attacked = new Panel('Panel', teams, 'team_friendly_container'), neutral = new Panel('Panel', boss, 'team_neutral_container');
        const put = (panel, y, height) => { panel.at = { x: 0, y: y * world.scale }; panel.size = [433, height * world.scale]; };
        const show = (y, tall, y2, tall2) => { put(attacked, y, tall); put(neutral, y2, tall2); wait(0.3);
            out.push([[0, 1, 2, 3].map((k) => parseFloat(find('MwInside', k).style.marginTop)), parseFloat(find('MwNotice').style.margin || 240)]); };
        key('l'); for (let i = 0; i < 4; i++) key('n');
        wait(1); show(120, 0, 160, 0); show(120, 0, 160, 50); show(120, 80, 240, 0); show(120, 86, 246, 56); show(2.5e38, 0, 2.5e38, 50);""", BARS)
    assert out[0] == out[4] == [[8, 194, 8, 8], 240]
    assert out[1] == [[8, 222, 8, 8], 268]
    assert out[2] == [[8, 212, 8, 8], 258]            # the empty part below it does not count
    assert out[3] == [[8, 225, 8, 8], 360]            # both at once: the crosshair in the middle, 269, stays free; the frame rate notice is below the display


def test_small_display_of_the_mid_boss_above_a_view_of_half_the_height(ui):
    out = ui("""const boss = new Panel('Panel', hud, 'objectives_health_friendly'), parts = ['team_friendly_container', 'team_enemy_container', 'team_neutral_container'].map((id) => new Panel('Panel', boss, id));
        const look = () => { wait(0.3); out.push([views().length, ...parts.map((part) => part.style.uiScale || null)]); };
        look(); key('l'); look(); for (let i = 0; i < 4; i++) { key('n'); look(); } key('l'); look();""", BARS)
    full, small = [None] * 3, ['75%'] * 3
    assert out[:3] == [[n] + full for n in (1, 2, 3)] and out[3:6] == [[n] + small for n in (4, 5, 6)] and out[6][1:] == full


def test_clicks_reach_every_part_of_the_split_screen(ui):
    """the game's large panel in front of it lets them through, and a click on an ability or item counts for the view it is in"""
    out = ui("""const large = () => find('HudEventIndicatorsPanel').hittest, chosen = () => views().find((v) => v.active).k;
        out.push(large()); key('l'); key('n'); out.push(large());
        for (const [id, k] of [['MwPicture', 0], ['MwHud', 2], ['MwPicture', 1], ['MwHud', 0]]) { press(id, k, 'onmousedown'); out.push(chosen()); }
        key('l'); out.push(large());""")
    assert out == [True, False, 0, 2, 1, 0, True]


@pytest.mark.parametrize('tiles, names, tools', [
    # view 0 is the main one, top left; 8 is the edge of the screen, 76 is below the name in the top right corner, 194 is below the portraits
    ('main', [8, 8, 8, 8, 8, 8], [194, 76, 8, 8, 8, 8]),
    ('equal', [8, 194, 8, 8, 8, 8], [194, 194, 76, 8, 8, 8])])
def test_name_and_buttons_inside_the_picture(ui, tiles, names, tools):
    """not under the portraits, which leave only the corners of the screen free; a window has its name at the top left and nothing above it"""
    out = ui("""const tops = (id, k) => parseFloat(find(id, k).style.marginTop);
        out.push([tops('MwInside', 1), tops('MwTools', 1), views()[0].place[3] - parseFloat(find('MwView', 1).style.height)]);
        key('l'); for (let i = 0; i < 4; i++) key('n');
        for (const id of ['MwInside', 'MwTools']) out.push([0, 1, 2, 3, 4, 5].map((k) => tops(id, k)));
        out.push([0, 1, 2, 3, 4, 5].map((k) => parseFloat(find('MwNote', k).style.margin)));""", {'window': {'tiles': tiles}})
    assert out[:3] == [[8, 8, 2], names, tools]
    assert out[3] == [256] * (3 if tiles == 'equal' else 2) + [None] * (3 if tiles == 'equal' else 4)       # "DEAD" and the seconds: below the portraits, too


TOOLS = """const pointer = (on) => { root.attributes.mw_cursor = Number(on); wait(0.3); }, over = (k) => { root.children.forEach((w, i) => { w.hover = i === k; }); wait(0.3); };
    const tools = () => [find('MwMainTools').visible, ...inUse().map((k) => find('MwTools', k).visible)], inUse = () => views().map((v) => v.k);
    const tool = (id, k) => { pointer(true); over(k); press(id, k); }, strip = () => find('MwStrip');"""


def test_buttons_of_a_view_only_with_the_mouse_pointer(ui):
    """on the view under the pointer and on the active one; not over the scoreboard, not in a clean picture"""
    out = ui(TOOLS + """key('n'); out.push(tools()); pointer(true); out.push(tools()); over(1); out.push(tools()); over(-1);
        find('TopBar').AddClass('gScoreboardOpen'); wait(0.3); out.push(tools()); find('TopBar').RemoveClass('gScoreboardOpen'); key('c'); out.push(tools()); key('c');
        key('l'); out.push(tools()); over(0); out.push(tools()); pointer(false); out.push(tools());""", {'keys': {'clean': 'c'}})
    none = [False] * 3
    assert out == [none, [True, False, True], [False, True, True], none, none, [False] * 3 + [True], [False, True, False, True], [False] * 4]


def test_the_main_view_has_buttons_of_its_own(ui):
    """to be heard and to close itself make no sense for it, so its row in a split screen has no button for them"""
    out = ui(TOOLS + """const shown = (k) => find('MwTools', k).Children().filter((b) => b.visible).map((b) => b.id); key('l'); pointer(true); over(0); out.push(shown(0), shown(1));
        key('l'); key('v'); wait(0.3); press('MwOpen'); out.push(players());""")
    assert out == [['MwSource', 'MwLayout', 'MwSound', 'MwLook'], ['MwSource', 'MwLayout', 'MwSwap', 'MwSound', 'MwLook', 'MwClose'], [2]]


STRIP = TOOLS + """const heads = () => strip().FindChildrenWithClassTraverse('MwWho'), shelf = () => strip().FindChildrenWithClassTraverse('MwShelf')[0].Children().filter((b) => b.visible), eye = (k, at) => { root.children[k].attributes.mw_eye = at; wait(0.3); };
    const lit = (row) => row.map((b) => b.BHasClass('MwOn')).indexOf(true);"""


def test_a_strip_offers_the_players_by_team(ui):
    """one click shows the player there, and the strip is gone; a second click on its button closes it, too. A click on the name does the same as the button"""
    out = ui(STRIP + """tool('MwSource', 1); out.push(heads().map((b) => b.BHasClass('MwEnemy')), lit(heads())); fire(heads()[6]); out.push(players(), !!strip());
        press('MwSource', 1); out.push(lit(heads())); press('MwSource', 1); out.push(!!strip()); find('MwCalled', 1).hover = true; press('MwCalled', 1, 'onmousedown'); press('MwCalled', 1); out.push(!!strip());""")
    assert out == [[False] * 6 + [True] * 6, 1, [7], False, 6, False, True]


def test_the_strip_of_the_main_view_changes_the_main_view(ui):
    out = ui(STRIP + "key('l'); tool('MwSource', 0); out.push(lit(heads())); fire(heads()[4]); wait(0.3); out.push(players())")
    assert out == [0, [5, 2]]


def test_saved_cameras_in_the_strip(ui):
    """the free camera, the saved ones, and + for the place where the view is now; a view that was moved away can take its camera along"""
    out = ui(NOW + STRIP + """const now = () => { press('MwSource', 1); press('MwSource', 1); return shelf().length; }, at = () => [free()[1], state().views[1].camera, save().cameras.map((c) => c.at)];
        eye(1, '10 20 300 5 90'); tool('MwSource', 1); out.push(shelf().length); fire(shelf()[1]); out.push(notice(), at());
        press('MwSource', 1); out.push(shelf().length); fire(shelf()[1]); out.push(at()); press('MwSource', 1); out.push(shelf().length, lit(shelf())); press('MwSource', 1);
        eye(1, '400 20 300 5 90'); press('MwSource', 1); out.push(state().views[1].camera, shelf().length); fire(shelf()[3]); out.push(at());
        press('MwSource', 1); fire(shelf()[0]); out.push(free()[1] > 1);""")
    here, there = '10 20 300 5 90', '400 20 300 5 90'
    assert out == [2, 'Camera 1 saved', [0, 0, [here]], 3, [1, 1, [here]], 3, 1, 0, 4, [1, 1, [there]], True]


def test_a_strip_changes_the_layout_and_saves_it(ui):
    """three drawings, one view less or more, and what is on the screen for the scene in use"""
    out = ui(NOW + TOOLS + """const part = (i) => strip().Children()[i], now = () => { const s = state(); out.push([s.split ? s.larger ? 'main' : 'equal' : 'windows', s.views.length, part(4).text, s.changed, part(6).BHasClass('MwChanged')]); };
        tool('MwLayout', 1); now(); for (const i of [1, 5, 2, 6, 3, 0]) { fire(part(i)); now(); } fire(part(3)); out.push(players()); key('f6'); out.push(areas().map((a) => a[2]))""")
    assert out == [['windows', 2, '2', False, False], ['equal', 2, '2', True, True], ['equal', 3, '3', True, True], ['main', 3, '3', True, True], ['main', 3, '3', False, False],
                   ['main', 2, '2', True, True], ['windows', 2, '2', True, True], [], [1280, 640, 640]]


def test_a_strip_is_gone_with_its_view(ui):
    out = ui(TOOLS + "key('n'); tool('MwSource', 2); out.push(!!strip()); press('MwClose', 2); wait(0.3); out.push(!!strip())")
    assert out == [True, False]


def test_split_screen_when_the_game_changes_the_main_view(ui):
    """a click into the main picture or a key of the game: the views trade places if the new player has one"""
    assert ui("key('l'); key('n'); out.push(players()); root.attributes.mw_main = 3; wait(0.3); out.push(players()); root.attributes.mw_main = 8; wait(0.3); out.push(players())") == \
        [[1, 2, 3], [3, 2, 1], [8, 2, 1]]


def test_every_view_shows_buffs_and_debuffs(ui):
    """also the main view of a split screen; clicks go to the picture behind them"""
    out = ui("""for (let i = 0; i < 5; i++) key('n');
        key('l');
        for (const k of [0, 1, 5]) out.push(['StatusEffects', 'status_bars', 'hud_aura_modifiers'].map((id) => find(id, k)).map((p) =>
            [p.GetParent().id, p.display_location || p.GetChild(0).display_location, p.hittest, p.hittestchildren]))""")
    assert out == [[['MwHud', where, False, False] for where in ('healthbar', 'center', 'left')]] * 3


def test_buffs_stand_below_the_middle_of_every_picture(ui):
    """as in the game's own HUD, where the round pictures are 115 and the bars 180 of 1080 pixels below the middle; the replay bar makes the lowest small HUDs shorter"""
    out = ui("""const places = (k) => { const small = find('MwHud', k).style, u = parseFloat(small.uiScale) / 100, down = (id) => parseFloat(find(id, k).style.marginTop);
            const high = parseFloat(find('MwView', k).style.height), below = [(parseFloat(small.height) + down('StatusEffects')) / 2, down('status_bars')];
            out.push(below.map((y) => Math.round(1080 * (y * u / high - .5)))); };
        places(1); key('l'); places(0); places(1); for (let i = 0; i < 3; i++) key('n'); places(0); places(4)""")
    assert out == [[115, 180], [97, 151], [97, 151], [115, 180], [104, 162]]           # narrow parts have a wider field of view from top to bottom


def test_every_view_has_its_own_crosshair_stamina_and_cast_bars(ui):
    """in the middle of its picture, also when the replay bar makes the small HUD shorter; clicks go to the picture behind them"""
    out = ui("""key('l'); for (let i = 0; i < 4; i++) key('n');
        for (const k of [0, 1, 5]) {
            const small = find('MwHud', k).style, sight = find('MwSight', k), text = find('MwEffectText', k), u = parseFloat(small.uiScale) / 100;
            const middle = (parseFloat(small.height) + parseFloat(sight.style.marginTop)) / 2 * u / parseFloat(find('MwView', k).style.height);
            out.push([sight.type, text.type, sight.hittest, sight.hittestchildren, text.hittest, text.hittestchildren, Math.round(100 * middle)]);
        }""")
    assert out == [['Citadel_AbilityHUDPanels', 'CitadelModifierMessage', False, False, False, False, 50]] * 3


def test_crosshair_is_smaller_in_a_wider_field_of_view(ui):
    """in percent of the one in the game's own HUD, compared with the height of the picture"""
    out = ui("""const size = (k) => out.push(Math.round(parseFloat(find('MwSight', k).style.uiScale) * parseFloat(find('MwHud', k).style.uiScale) / 100 * 1080 / parseFloat(find('MwView', k).style.height)));
        size(1); key('l'); size(0); size(1); key('n'); key('n'); size(3)""")
    assert out == [90, 76, 76, 90]


BOX = "const box = () => [find('spectate_target').GetParent().visible, find('MwBox').visible]; players(); wait(1);"


@pytest.mark.parametrize('kind, seen', [('game', [True, False]), ('own', [False, True]), ('hidden', [False, False])])
def test_spectator_box_is_the_games_our_own_or_none(ui, kind, seen):
    code = BOX + "out.push(box()); root.attributes.mw_blocked = 1; wait(1); out.push(box());"
    assert ui(code, {'window': {'box': kind}}) == [seen, [True, False]]       # without the mod's part in the game its own box is back


def test_our_own_spectator_box_shows_the_player_and_with_the_pointer_the_options(ui):
    code = BOX + """const gear = find('MwBoxOptions'); out.push(find('MwBoxName').Children().slice(0, 2).map((x) => x.text), gear.visible);
        root.attributes.mw_cursor = 1; wait(0.3); out.push(gear.visible); fire(gear); out.push(find('MwOptions').visible);"""
    assert ui(code, {'window': {'box': 'own'}}) == [['Hero 1', 'Name 1'], False, True, True]


def test_every_line_of_the_page_overlay_has_room(ui):
    """the page cuts off what is too much; heights as in the style sheet, a third has as many lines as the longest one"""
    style = (ROOT / 'ui' / 'multiwatch.css').read_text(encoding='utf-8')
    high = lambda rule: int(re.search(r'(?m)^' + re.escape(rule) + r' \{[^}]*?\bheight: (\d+)px', style)[1])
    kinds = ui("""key('o'); fire(find('MwOptions').FindChildrenWithClassTraverse('MwTab').find((x) => x.Children()[0].text === 'Overlay'));
        out.push(find('MwPageOverlay').Children().filter((x) => x.visible).map((x) => [['MwLook', 'MwRow', 'MwHalves', 'MwCheck'].find((c) => x.BHasClass(c)) || x.id,
            Math.max(0, ...x.Children().map((y) => y.Children().length))]));""")[0]
    row, look, third, wide = high('.MwRow'), high('.MwLook') + 4, high('.MwThird .MwRow'), high('#MwOptions .MwCheck')
    need = sum({'MwLook': look, 'MwRow': row, 'MwHalves': third * lines, 'MwCheck': wide}[kind] for kind, lines in kinds)
    assert kinds[-1][0] == 'MwCheck' and need + 8 <= high('#MwPageOverlay'), (need, kinds)
    whole, preview = high('#MwOptions'), high('#MwPreview')
    assert 2 * 34 + preview + high('#MwPageOverlay') <= whole


def test_a_clean_picture_has_no_words_on_it():
    """neither name, dead nor marks"""
    style = (ROOT / 'ui' / 'multiwatch.css').read_text(encoding='utf-8')
    gone = {name for rule in re.findall(r'([^{}]+)\{ visibility: collapse; \}', style) for name in re.findall(r'\.MwClean (#\w+)', rule)}
    assert {'#MwInside', '#MwNote', '#MwMark', '#MwWhole'} <= gone


def test_the_views_go_on_without_the_panel_of_the_crosshair(ui):
    """whoever took it away: the rest is still up to date"""
    assert ui("const sight = find('MwSight', 1); sight.DeleteAsync(); wait(0.3); pick(9); out.push(players()); key('n'); out.push(players().length)") == [[9], 2]


def test_our_own_spectator_box_is_not_in_a_split_screen_or_a_clean_picture(ui):
    code = BOX + "key('l'); wait(1); out.push(box()); key('l'); wait(1); out.push(box()); key('r'); wait(1); out.push(box());"
    assert ui(code, {'window': {'box': 'own'}, 'keys': {'clean': 'r'}}) == [[False, False], [False, True], [False, False]]


@pytest.mark.parametrize('off, seen', [('', ['button_hints_container', 'gun', 'dash', 'progress', 'progress']), ('crosshair', ['dash', 'progress', 'progress']),
                                       ('stamina', ['button_hints_container', 'gun', 'progress', 'progress']), ('casts', ['button_hints_container', 'gun', 'dash'])])
def test_crosshair_stamina_and_cast_bars_can_be_left_out(ui, off, seen):
    """marks on other heroes stand where the main view sees them, so they are never shown in a small HUD"""
    out = ui("key('l'); for (const k of [0, 1]) out.push(find('MwSight', k).Children().filter((p) => p.style.opacity !== '0').map((p) => p.id))",
             {'show': {off: False}} if off else {})
    assert out == [seen] * 2


BOUGHT = """const buy = (view, cls = 'QuickbuyPurchaseToast') => { const p = new Panel('Panel', find('ToastManager'), 'toast'); p.AddClass(cls); p.SetAttributeInt('mw_view', view + 1); wait(.2); };
    const notices = () => [find('ToastManager'), find('MwBoughtMain'), find('MwBought', 0), find('MwBought', 1)].map((p) => p.children.length);"""


def test_a_purchase_is_shown_in_the_view_of_its_player(ui):
    code = BOUGHT + "key('l'); buy(0); out.push(notices()); buy(1); buy(1); out.push(notices()); buy(0, 'AchievementToast'); out.push(notices())"
    assert ui(code) == [[0, 0, 1, 0], [0, 0, 1, 2], [1, 0, 1, 2]]


def test_the_main_view_over_the_whole_screen_has_its_notices_in_the_games_place(ui):
    assert ui(BOUGHT + "key('n'); buy(0); buy(1); out.push(notices())") == [[0, 1, 0, 1]]


def test_a_notice_disappears_with_its_player(ui):
    assert ui(BOUGHT + "key('l'); buy(0); buy(1); pick(9); wait(.3); out.push(notices())") == [[0, 0, 1, 0]]


@pytest.mark.parametrize('seconds', [1, 5, 12])
@pytest.mark.parametrize('split', [True, False])
def test_a_notice_of_a_purchase_ends_after_the_chosen_time(ui, split, seconds):
    code = f"key('{'l' if split else 'n'}'); buy(0); buy(1); wait({seconds} - .7); out.push(notices()); wait(.6); out.push(notices())"
    assert ui(BOUGHT + code, {'window': {'purchase_time': seconds}}) == [[0, 0, 1, 1] if split else [0, 1, 0, 1], [0] * 4]


def test_every_view_can_have_its_own_time_for_purchases(ui):
    code = "key('l'); order('look 1 purchasetime 2'); buy(0); buy(1); wait(3); out.push(notices()); wait(3); out.push(notices())"
    assert ui(NOW + BOUGHT + code) == [[0, 0, 1, 0], [0] * 4]


@pytest.mark.parametrize('on', [True, False])
def test_purchases_of_the_main_view_over_the_whole_screen_can_be_left_out(ui, on):
    assert ui(BOUGHT + "buy(0); out.push(find('MwBoughtMain').visible)", {'show': {'purchases': on}}) == [on]


@pytest.mark.parametrize('on', [True, False])
def test_purchases_can_be_left_out(ui, on):
    assert ui("key('l'); out.push([0, 1].map((k) => find('MwWindow' + k).BHasClass('MwNo_purchases')))", {'show': {'purchases': on}}) == [[not on] * 2]


def test_effects_of_the_main_player_stay_in_the_main_picture(ui):
    out = ui("""const state = () => out.push([find('stunned_screen_effect').style.width, find('stunned_screen_effect').style.height, find('LowHealthWarning').style.margin]);
        state(); key('l'); state(); key('n'); key('n'); state(); key('l'); state()""")
    assert out == [[None] * 3, ['50%', '100%', '260px 960px 0px 0px'], ['50%', '50%', '130px 960px 540px 0px'], [None] * 3]


def test_swap(ui):
    assert ui("key('n'); key('x'); out.push(root.attributes.mw_main, players()); key('l'); key('x'); out.push(players())") == [3, [2, 1], [1, 2, 3]]


def test_parts_of_a_split_screen_change_places_by_dragging(ui):
    """the picture of one part dropped on another; the main view trades the player for it; dropped where it was, nothing happens"""
    out = ui("""key('n'); key('l'); const now = () => out.push(views().map((v) => [v.player, ...v.place.slice(0, 2)])), onto = (k, to) => { const [x, y, w, h] = views()[to].place; pull(find('MwPicture', k), x + w / 2 - 1000, y + h / 2 - 1000); wait(0.3); now(); };
        now(); onto(1, 2); onto(2, 2); onto(1, 0)""")
    first, exchanged, same, traded = out
    assert first == [[1, 0, 0], [2, 960, 0], [3, 960, 540]]
    assert exchanged == same == [[1, 0, 0], [2, 960, 540], [3, 960, 0]]
    assert traded == [[2, 0, 0], [1, 960, 540], [3, 960, 0]]


def test_next_player_leaves_out_those_on_the_screen(ui):
    assert ui("key('n'); key('t'); key('t'); key('period'); out.push(players()); key('comma'); key('comma'); out.push(players())") == [[4, 3], [12, 3]]


def test_main_picture_is_whole_again_without_the_split_screen(ui):
    """also behind the menu, the shop and other parts of the game that need the whole screen"""
    out = ui(NOW + """key('l'); const map = find('minimap_persp').style, look = () => out.push([root.attributes.mw_pane, find('gameplay_hud_alive').style.clip, map.uiScale, map.margin,
            find('CitadelHudGameAnnouncements').style.width]);
        look(); for (const name of ['ShowEscapeMenu', 'HudHidden']) { hud.AddClass(name); wait(0.3); look(); hud.RemoveClass(name); wait(0.3); }
        find('TopBar').AddClass('gShopOpen'); wait(0.3); look(); find('TopBar').RemoveClass('gShopOpen'); wait(0.3); look(); order('tiles'); wait(0.3); look(); order('tiles'); wait(0.3); look();
        order('tiles'); wait(0.3); key('l'); look()""")
    there, whole = [120 * 256 + 240, 'rect( 0%, 50%, 100%, 0% )', '60%', None, '50%'], [0, None, None, None, None]
    larger = [160 * 256 + 240, 'rect( 0%, 66.66666666666667%, 100%, 0% )', '60%', '0px 640px 0px 0px', '66.66666666666667%']
    assert out == [there, whole, whole, whole, there, larger, there, whole]


def test_scoreboard_leaves_the_views_as_they_are(ui):
    """Tab shows items and numbers of all players; the views stay under it, an open strip closes"""
    out = ui(NOW + TOOLS + """key('l'); order('player 8 1'); const look = () => { wait(0.3); out.push([root.attributes.mw_pane, players(), hud.BHasClass('MwCovered'), hud.BHasClass('MwBoard'), !!strip()]); };
        tool('MwLayout', 1); look(); find('TopBar').AddClass('gScoreboardOpen'); look(); find('TopBar').RemoveClass('gScoreboardOpen'); look();""")
    before = [120 * 256 + 240, [1, 8], False]
    assert out == [before + [False, True], before + [True, False], before + [False, False]]


def test_game_knows_the_parts_of_the_split_screen(ui):
    """it gives all of them the same field of view; a window of its own has another one"""
    out = ui(NOW + """const parts = () => out.push(root.children.slice(1, 4).map((w) => w.attributes.mw_part || 0));
        key('n'); parts(); key('l'); parts(); order('tiles'); wait(0.3); parts(); key('l'); parts()""")
    size = lambda width, height: width * 256 + height
    assert out == [[0] * 3, [size(120, 120)] * 2 + [0], [size(80, 120)] * 2 + [0], [0] * 3]


def test_health_bar_makes_room_for_the_hero_in_high_parts(ui):
    """the narrower a part, the further left the hero stands in it: the bar moves there too, above the souls, and stays in the picture"""
    out = ui(NOW + """const bar = (k) => { const m = find('health_and_abilities_container', k).style.margin.split(' ').map(parseFloat); return [m[3], m[2]]; };
        out.push(bar(1)); key('l'); out.push(bar(0), bar(1)); order('tiles'); wait(0.3); out.push(bar(0), bar(1)); key('l'); out.push(bar(1))""")
    window, half, other_half, larger, narrow, again = out
    assert window == again == [195, 0] and half == other_half
    assert 195 > larger[0] > half[0] > narrow[0] > 0 and 0 < larger[1] < half[1] <= narrow[1] <= 80


def test_window_is_moved_and_resized_and_stays_there(ui):
    out = ui("""key('n'); const places = () => views().map((v) => v.place); out.push(places()); pull(find('MwPicture', 2), 100, 50); out.push(places()); pull(find('MwCornerBR', 2), 100, 0);
        out.push(places()); pull(find('MwCalled', 1), -5000, 5000); out.push(places()); wait(1.1); out.push(root.attributes.mw_save); press('MwClose', 2); key('n'); out.push(places())""")
    (first, (x, y, w, h)), moved, resized, corner, line, again = out
    assert moved == [first, [x + 100, y + 50, w, h]]
    assert resized[0] == first and resized[1][:3] == [x + 100, y + 50, w + 100] and resized[1][3] > h
    assert corner == [[0, 1080 - first[3], *first[2:]], resized[1]] == again
    assert ui('out.push(views().map((v) => v.place))', kept=line) == [corner]


def test_frame_rate_is_said_when_there_are_more_pictures(ui):
    many = "root.attributes.mw_time = 10000; wait(3); key('n'); out.push(notice()); root.attributes.mw_time = 16000; wait(4); out.push(notice()); wait(10); out.push(notice());"
    assert ui(many) == ['The game now draws 3 pictures instead of 2, so the frame rate drops.', '3 pictures: 63 frames per second, before 100.', '']
    assert ui(many, {'window': {'messages': 'no_warnings'}}) == ['', '', '']


def test_low_frame_rate_is_said_once(ui):
    out = ui("root.attributes.mw_time = 40000; wait(4); out.push(notice()); wait(6); out.push(notice()); wait(8); out.push(notice()); wait(20); out.push(notice())")
    assert out[0] == '' and out[1].startswith('Only 25 frames per second with 2 pictures') and out[2:] == ['', '']


def test_every_option_can_be_clicked(ui):
    """and the way back to the settings of every page leaves nothing behind"""
    out = ui(OPTION + """const seen = (p) => !p || p.visible && seen(p.GetParent()), all = () => find('MwOptions').all(), kept = () => { wait(1.1); out.push(JSON.parse(root.attributes.mw_save)); };
        for (const w of root.children) w.attributes.mw_eye = '1 2 3 4 5'; key('o'); const pages = all().filter((p) => p.BHasClass('MwPage')), tabs = [find('MwStartTab'), ...find('MwTabs').Children()];
        for (const tab of tabs) {
            fire(tab); const page = pages.filter((p) => p.visible); out.push(page.map((p) => pages.indexOf(p)));
            for (const b of page[0].all().filter((p) => p.type.endsWith('Button') && seen(p))) { fire(b); if (b.BHasClass('MwKey')) world.keys.i(); }
        }
        option('Overlay'); option('All scenes'); option('Souls'); kept(); press('MwAsWider'); press('MwAsWider');
        option('Cameras'); for (let n = 0; n < 2; n++) fire(all().find((p) => p.id === 'MwDelete' && p.GetParent().BHasClass('MwCameraRow')));
        option('Teams'); option('Reset this page'); option('Settings'); option('Reset this page'); option('Original scenes'); option('Click again: your own scenes will be gone'); kept();""")
    *shown, clicked, back = out
    assert sorted(shown) == [[n] for n in range(6)]
    assert set(clicked) - {'places'} == {'window', 'keys', 'show', 'setups', 'cameras', 'teams'}
    assert set(back) <= {'window'}


OPTION = "const option = (text) => fire(find('MwOptions').all().find((p) => p.text === text)), places = () => out.push(views().map((v) => v.place));"


LOBBY = """hud.RemoveClass('replay_playback'); hud.RemoveClass('joined_team');
    Object.assign(root.attributes, { mw_blocked: 1, mw_main: 0, mw_players: 0 });"""


@pytest.mark.parametrize('first_main', [0, 4], ids=['camera arrives last', 'hero arrives last'])
def test_pip_on_joining_a_live_spectator_slot(ui, first_main):
    """Start at team selection, without ever entering replay mode. Player 4 loads before player 9."""
    out = ui(f"""const look = () => {{ wait(.3); out.push(players()); }};
        root.attributes.mw_players = 1 << 3; look();
        root.attributes.mw_blocked = 0; look();
        hud.AddClass('joined_team'); root.attributes.mw_main = {first_main}; look();
        root.attributes.mw_main = 4; root.attributes.mw_players |= 1 << 8; look();
        root.attributes.mw_players = 0xfff; look();
        root.attributes.mw_blocked = 1; look();
        root.attributes.mw_main = 9; root.attributes.mw_blocked = 0; look();
        out.push(hud.BHasClass('MwLive'), world.commands.filter((c) => c.startsWith('spec_')));""", before=LOBBY)
    assert out == [[], [], [4], [9], [9], [], [1], True, []]


def test_takes_the_spectator_seat_by_itself(ui):
    """The hero buttons are never pressed, "Spectate" only while it can be seen, and again only if the first press did nothing."""
    out = ui("""const seat = new Panel('Button', hud, 'spectate', { class: 'JoinTeamButton SpectateButton' });
        new Panel('Button', hud, 'hero', { class: 'JoinTeamButton' });
        const look = (seconds) => { wait(seconds); out.push(world.activated.length); };
        seat.visible = false; look(1);
        seat.visible = true; look(1);
        look(2);
        hud.AddClass('joined_team'); look(5);
        out.push(world.activated.every((id) => id === 'spectate'));""", before=LOBBY)
    assert out == [0, 1, 2, 2, True]


def test_live_windows_only_replace_automatic_duplicates(ui):
    """An incomplete roster can temporarily fill several windows with the same hero. A later manual comparison must stick."""
    out = ui("""hud.AddClass('joined_team');
        Object.assign(root.attributes, { mw_blocked: 0, mw_main: 1, mw_players: 3 }); wait(.3);
        out.push(players()); root.attributes.mw_players = 0xfff; wait(.3); out.push(players());
        pick(7); root.attributes.mw_main = 7; wait(1.5); out.push(players());""", {'window': {'views': 3}}, before=LOBBY)
    assert out == [[2, 2, 2], [2, 3, 4], [7, 3, 4]]


def test_nobody_is_twice_on_a_split_screen(ui):
    """not after windows of which one showed the main view's player, not when the free camera ends at somebody who has a view, not when players come back"""
    out = ui("""key('n'); root.attributes.mw_main = 3; wait(0.3); out.push(players()); key('l'); out.push(players());
        root.attributes.mw_main = 0; wait(0.3); root.attributes.mw_main = 2; wait(0.3); out.push(players());
        root.attributes.mw_players = 3; wait(0.3); out.push(players()); root.attributes.mw_players = 0xfff; wait(0.3); out.push(players())""")
    assert out == [[2, 3], [3, 2, 1], [2, 3, 1], [2, 1, 1], [2, 1, 3]]


def test_windows_come_back_where_they_were(ui):
    """also after the first one was closed, whose place the next new window gets"""
    first, moved, left, line, again = ui(OPTION + """key('n'); places(); pull(find('MwPicture', 2), -300, 200); places(); press('MwClose', 1); places();
        wait(1.1); out.push(root.attributes.mw_save); key('n'); places()""")
    assert left == [moved[1]] != [first[1]] and again == moved
    assert ui(OPTION + 'places()', kept=line) == [left]
    assert ui(OPTION + "key('n'); key('l'); press('MwClose', 1); key('l'); places()") == [first[:1]], 'a split screen has no windows to move'
    assert ui(OPTION + "key('n'); press('MwClose', 1); key('o'); option('Settings'); option('Original scenes'); option('Click again: your own scenes will be gone'); places()") == [first[:1]]


def test_a_smaller_screen_leaves_the_places_as_they_were(ui):
    small, large, line = ui(OPTION + "places(); hud.size = root.size = [3360, 1440]; wait(0.3); places(); wait(1.1); out.push(root.attributes.mw_save)",
                            {'window': {'x': 1480, 'y': 650, 'width': 480, 'views': 2}, 'places': {'window_2': '1980 650 480'}})
    assert [x + w <= 1920 for x, _, w, _ in small] == [True] * 2 and [place[:2] for place in large] == [[1480, 650], [1980, 650]]
    assert not {'x', 'y', 'width', 'window_2'} & {name for group in json.loads(line).values() for name in group}


def test_a_held_window_is_let_go_when_the_split_screen_comes(ui):
    out = ui(OPTION + """const held = find('MwPicture', 1); held.hover = true; world.mouse = [1000, 1000]; held.events.onmousedown(); wait(0.1); world.mouse = [700, 1100]; wait(0.1);
        out.push(hud.BHasClass('MwDragging')); key('l'); out.push(hud.BHasClass('MwDragging')); places()""")
    assert out[:2] == [True, False] and out[2:] == ui(OPTION + "key('l'); places()")


def test_the_map_follows_the_shape_of_the_screen(ui):
    out = ui("const right = () => out.push(px(find('minimap_persp').style.margin)[1]); key('l'); right(); hud.size = root.size = [3360, 1440]; wait(0.3); right()", {'window': {'tiles': 'main'}})
    assert out == [640, 840]


@pytest.mark.parametrize('across', [1440, 1350])
def test_the_map_covers_no_abilities_on_a_narrow_screen(ui, across):
    """six pictures on a screen of 4:3 and 5:4"""
    out = ui(LAID_OUT + """hud.size = root.size = [%d * world.scale, 1440]; key('l'); for (let i = 0; i < 4; i++) key('n');
        const { place } = views()[5], scale = parseFloat(find('MwHud', 5).style.uiScale) / 100, now = () => layout(5, world.scale * scale, %s, 5);
        for (let i = 0; i < 12; i++) { now(); wait(0.15); }
        out.push(now(), place[0] + place[2], (place[2] - 248) / scale)""" % (across, json.dumps(NORMAL)))
    (x, _, _, end, width, _), right, map_at = out
    assert right == across and end < x + 5 and x + width < map_at + 5


def test_notice_can_be_switched_off_and_on(ui):
    """nothing more once it is off, nothing about fewer pictures once it is on again"""
    out = ui(OPTION + """const notices = () => option('Messages'); key('o'); option('Settings'); root.attributes.mw_time = 10000; wait(3); key('n'); notices(); wait(4); out.push(notice()); wait(4); out.push(notice());
        key('n'); key('n'); notices(); out.push(notice()); press('MwClose', 1); out.push(notice()); key('n'); key('n'); out.push(notice())""")
    assert 'before' not in out[0] and out[1:4] == [''] * 3 and out[4] == 'The game now draws 6 pictures instead of 5, so the frame rate drops.'


# ---- setups, sound, free camera, dock

NOW = """const free = () => root.children.map((w) => w.attributes.mw_free || 0), sound = () => root.attributes.mw_sound || 0, save = () => { wait(1.1); return JSON.parse(root.attributes.mw_save); };
    const areas = () => views().map((v) => v.place.map(Math.round)), order = (text) => { root.attributes.mw_order = text; root.attributes.mw_order_n = (root.attributes.mw_order_n || 0) + 1; wait(0.3); };
    const state = () => { root.attributes.mw_docked = 8790; wait(0.3); return JSON.parse(root.attributes.mw_state); };
    """


def test_ready_made_setups_by_key(ui):
    """the views, their places, and the players where a setup says who; with 12 players from the left 1–12"""
    out = ui(NOW + "for (const k of ['f8', 'f9', 'f10', 'f11', 'f6', 'f5']) { key(k); out.push([root.attributes.mw_main, players(), areas().map((a) => a[2])]); }")
    assert out == [[1, [1, 2], [960] * 2], [1, [1, 2, 3], [1280, 640, 640]], [1, [1, 2, 3, 4, 5, 6], [640] * 6], [7, [7, 8, 9, 10, 11, 12], [640] * 6], [7, [8], [out[4][2][0]]], [7, [], []]]


def test_setups_by_number_and_one_after_the_other(ui):
    """also from the console and with keys of the user; a number without a setup does nothing"""
    out = ui(NOW + "const look = () => out.push(areas().length); for (const n of [201, 13, 13, 14, 204, 212, 14]) { game(n); look(); } key('y'); look(); key('z'); look()", {'keys': {'setup_next': 'y', 'setup_previous': 'z'}})
    assert out == [0, 1, 2, 1, 3, 3, 2, 3, 2]


def test_a_saved_scene_brings_everything_back(ui):
    """places, sound, HUD, standing cameras and who was fixed; also after a restart"""
    make = NOW + """key('n'); pull(find('MwPicture', 1), -300, 200); pick(7); key('e'); key('h'); key('t'); key('f'); const which = root.children.findIndex((w) => w.attributes.mw_free);
        root.children[which].attributes.mw_eye = '1.5 -20 300 10 -90'; wait(0.3); """
    look = "out.push([players(), areas(), sound(), free().map((f) => f > 0), JSON.parse(root.attributes.mw_state).hud]);"
    before, off, after, line = ui(make + "state();" + look + "order('setup save'); order('source 1 7'); key('f5');" + look + "game(207); wait(0.2);" + look + "wait(1.1); out.push(root.attributes.mw_save)")
    assert off[0] == [] and after == before and before[2] > 0 and True in before[3] and before[4] is False
    scene = json.loads(line)['setups'][-1]
    assert [v.get('player') or 0 for v in scene['views']] == [0, 7, 0] and [v['camera'] for v in scene['views'] if v.get('camera')] == ['1.5 -20 300 10 -90']
    again = ui(NOW + "state(); game(207); wait(0.2);" + look, kept=line)
    assert again == [before]


def test_saved_without_players_a_setup_keeps_who_is_there(ui):
    out = ui(NOW + "key('n'); game(15); out.push(save().setups[6].views.map((v) => v.player || 0)); key('period'); key('f5'); game(207); out.push(players())")
    assert out == [[0, 0, 0], [2, 4]]


@pytest.mark.parametrize('missing, meanwhile, there', [(0.5, [2], [7, 8, 9, 10, 11, 12]), (9, [1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 6])], ids=['a moment', 'for good'])
def test_a_team_setup_waits_for_the_portraits(ui, missing, meanwhile, there):
    """right after the start of a match nobody knows who the players 7-12 are; without portraits the plain numbers have to do"""
    out = ui(NOW + f"""const cards = hud.all().filter((p) => p.attributes.mw_slot), slots = cards.map((c) => c.attributes.mw_slot), portraits = (on) => cards.forEach((c, i) => {{ c.attributes.mw_slot = on ? slots[i] : 0; }});
        portraits(false); root.attributes.mw_blocked = 1; wait(1.2); root.attributes.mw_blocked = 0; wait(0.3); key('f11'); wait({missing}); out.push(players()); portraits(true); wait(1.3); out.push(players())""")
    assert out == [meanwhile, there]


def test_a_scene_brings_the_sound_back_that_follows_the_active_view(ui):
    out = ui(NOW + "key('n'); out.push(sound()); order('setup save'); out.push(save().setups[6].sound); key('e'); key('t'); out.push(sound()); order('setup 7'); key('t'); key('t'); out.push(sound()); key('t'); out.push(sound())",
             {'window': {'sound': -1}})
    assert out == [2, -1, 0, 2, 0]


def test_no_more_setups_than_there_is_room_for(ui):
    out = ui(NOW + "for (let i = 0; i < 8; i++) game(15); out.push(save().setups.length, notice())")
    assert out == [12, 'There are 12 scenes already, more are not possible.']


def test_sound_of_a_view(ui):
    """of the chosen one, and with the same key back to the main view; it stays with its view when another one closes, and ends with its own"""
    out = ui(NOW + "key('n'); key('n'); const now = () => out.push([sound(), notice()]); key('e'); now(); press('MwClose', 1); now(); key('e'); now(); key('e'); press('MwClose', 3); now();"
             "press('MwSound', 2); now(); out.push(views().map((v) => root.children[v.k].BHasClass('MwHeard')))")
    assert out == [[3, 'Sound: Hero 4'], [3, 'Sound: Hero 4'], [0, 'Sound: main view'], [0, 'Sound: Hero 4'], [2, 'Sound: Hero 3'], [True]]


def test_sound_can_follow_the_chosen_view(ui):
    out = ui(NOW + "key('n'); const now = () => out.push(sound()); now(); key('t'); now(); key('t'); now(); key('e'); now(); key('t'); now(); order('sound active'); now()", {'window': {'sound': -1}})
    assert out == [2, 0, 1, 0, 0, 2], 'a sound chosen by hand no longer follows'


def test_main_view_can_be_chosen_with_windows_too(ui):
    """T goes round over it, a frame around the screen shows it, and then the keys change the main view"""
    out = ui(NOW + "const now = () => out.push([root.attributes.mw_main, players(), views().map((v) => v.active), find('MwWhole').BHasClass('MwMarked')]); now(); key('t'); now(); key('period'); now(); key('t'); key('period'); now()")
    assert out[0][2:] == [[False], False] and out[1] == [1, [2], [False], True]
    assert out[2][:2] == [3, [2]] and out[3][0] == 3 and out[3][1] == [4]


def test_the_chosen_view_becomes_the_main_one(ui):
    assert ui("key('n'); key('x'); out.push(root.attributes.mw_main, players()); key('x'); out.push(root.attributes.mw_main, players())") == [3, [2, 1], 1, [2, 3]]


def test_free_camera_of_a_view(ui):
    """F steers the chosen view (2) while the others stand still (1); the same key or another player ends it"""
    out = ui(NOW + "const now = () => out.push(free().slice(0, 3)); key('n'); key('f'); now(); key('t'); now(); key('t'); key('f'); now(); key('t'); key('f'); now(); key('f'); now(); key('t'); key('t'); key('f'); now(); pick(9); now(); out.push(players(), notice().slice(0, 12))")
    assert out == [[0, 0, 2], [0, 0, 1], [0, 2, 1], [0, 1, 2], [0, 1, 0], [0, 2, 0], [0, 0, 0], [9, 3], 'Free camera:']


def test_free_camera_of_the_main_view_is_the_one_of_the_game(ui):
    out = ui(NOW + "key('t'); world.commands.length = 0; key('f'); out.push([...world.commands], root.attributes.mw_main); key('t'); key('f'); out.push(root.attributes.mw_main, free().slice(0, 2))")
    assert out == [['spec_mode 4'], 0, 1, [0, 2]], 'the keys would steer both, so the main view goes back to its player'


@pytest.mark.parametrize('how', ["order('close 2')", "key('n'); key('t'); key('t'); order('close 2')", "key('f6')", "key('v')", "key('f5')"], ids=['this view', 'by number', 'a setup with fewer views', 'all views', 'no views'])
def test_a_closed_view_gives_the_keys_back(ui, how):
    out = ui(NOW + f"key('n'); key('f'); out.push(free()[2]); {how}; out.push(free().filter((how) => how > 1).length)")
    assert out == [2, 0], 'otherwise mouse and movement keys would stay with a camera nobody sees'


@pytest.mark.parametrize('cls', ['ShowEscapeMenu', 'HudHidden', 'HudTakeoverEnabled'])
def test_keys_and_camera_rest_while_the_views_are_away(ui, cls):
    out = ui(NOW + f"key('f'); out.push(free()[1]); hud.AddClass('{cls}'); wait(0.2); out.push(free()[1]); key('n'); key('f'); key('f8'); hud.RemoveClass('{cls}'); wait(0.3); out.push(free()[1], areas().length)")
    assert out == [2, 1, 2, 1]


def test_free_camera_and_main_view_trade_places_in_a_split_screen(ui):
    """the player of the main view goes to the other one, although the game takes a moment to let go"""
    assert ui(NOW + "key('f8'); root.children[1].attributes.mw_eye = '10 20 30 4 5'; key('f'); key('x'); out.push(players()[1]); wait(1.5); out.push(root.attributes.mw_main, players()[1])") == [1, 0, 1]


def test_other_keys_work_while_a_camera_is_steered(ui):
    assert ui(NOW + "key('f'); key('q'); out.push(hud.BHasClass('MwHudOff'), free()[1])", {'keys': {'hud': 'q'}}) == [True, 2]


DEAD = """const die = (n, on = true) => hud.all().filter((p) => p.attributes.mw_slot === n).forEach((p) => p.SetHasClass('Dead', on)), main = () => root.attributes.mw_main;
    """


def test_main_view_waits_for_a_dead_player(ui):
    """the game would show somebody else there"""
    out = ui(DEAD + "key('t'); die(9); pick(9); wait(2); out.push(main(), notice()); die(9, false); wait(0.5); out.push(main())")
    assert out == [1, 'Hero 9 is dead: the main view changes after the respawn', 9]


@pytest.mark.parametrize('choice, shown', [('pick(5)', 5), ('root.attributes.mw_main = 7', 7), ("key('f')", 0)], ids=['key', 'in the game', 'free camera'])
def test_another_choice_ends_the_wait(ui, choice, shown):
    assert ui(DEAD + f"key('t'); die(4); pick(4); wait(0.5); {choice}; wait(0.5); die(4, false); wait(1.5); out.push(main())") == [shown]


def test_no_trade_with_a_dead_player(ui):
    out = ui(DEAD + "die(2); key('x'); wait(2); out.push(main(), players(), notice()); die(2, false); key('x'); wait(0.5); out.push(main(), players())")
    assert out == [1, [2], 'Hero 2 is dead and cannot be in the main view before the respawn', 2, [1]]


def test_next_player_of_the_main_view_is_alive(ui):
    assert ui(DEAD + "key('t'); die(3); die(4); key('period'); wait(0.3); out.push(main())") == [5]


@pytest.mark.parametrize('main, meanwhile', [(11, 11), (3, 7)], ids=['stays', 'makes room'])
def test_setup_with_a_dead_player_in_the_main_view(ui, main, meanwhile):
    """as soon as the player is back it is as it was arranged"""
    out = ui(DEAD + f"root.attributes.mw_main = {main}; wait(0.5); die(1); key('f10'); wait(2); out.push(main(), players()); die(1, false); wait(0.5); out.push(main(), players())")
    assert out == [meanwhile, [meanwhile, 2, 3, 4, 5, 6], 1, [1, 2, 3, 4, 5, 6]]


@pytest.mark.parametrize('meanwhile', ["key('f5')", "root.attributes.mw_blocked = 1; wait(0.3); root.attributes.mw_blocked = 0"], ids=['another setup', 'another match'])
def test_a_dead_player_is_waited_for_only_as_long_as_wanted(ui, meanwhile):
    assert ui(DEAD + f"die(7); key('f11'); wait(1); {meanwhile}; wait(0.3); const there = main(); die(7, false); wait(1); out.push(there !== 7 && main() === there)") == [True]


def test_next_setup_goes_on_from_one_that_waits_for_a_player(ui):
    """although the screen looks like another one meanwhile"""
    out = ui(NOW + DEAD + "root.attributes.mw_main = 7; wait(0.3); die(1); order('setup 5'); out.push(state().setup); order('setup next'); out.push(state().setup); order('setup previous'); out.push(state().setup)")
    assert out == [5, 6, 5]


def test_free_camera_waits_while_the_options_are_open(ui):
    out = ui(NOW + "key('f'); const now = () => out.push(free()[1]); now(); key('o'); now(); key('o'); now(); root.attributes.mw_cursor = 1; wait(0.3); now()")
    assert out == [2, 1, 2, 3]


def test_a_free_camera_becomes_the_main_view(ui):
    """and the player of the main view goes to its place"""
    out = ui(NOW + "key('f'); root.children[1].attributes.mw_eye = '1 2 3 4 5'; world.commands.length = 0; key('x'); out.push([...world.commands], root.attributes.mw_main, players(), free().slice(0, 2))")
    assert out == [['spec_mode 4', 'spec_goto 1 2 3 4 5'], 0, [1], [0, 0]]


CAMERAS = NOW + "for (const [k, w] of root.children.entries()) w.attributes.mw_eye = `${k} 20 300 5 90`; const at = (k) => [free()[k], root.children[k].attributes.mw_goto || '', state().views[k].camera];"


@pytest.mark.parametrize('save, forward, back', [("key('1')", "key('2')", "key('3')"), ('game(23)', 'game(21)', 'game(22)'), ("order('camera save')", "order('camera next')", "order('camera previous')")])
def test_saved_cameras_one_after_the_other(ui, save, forward, back):
    """for the active view; from the one it stands at, round and round"""
    out = ui(CAMERAS + f"""{forward}; out.push(notice()); {save}; out.push(notice()); root.children[1].attributes.mw_eye = '7 7 7 7 7'; {save};
        for (const go of [() => {forward}, () => {forward}, () => {forward}, () => {back}]) {{ go(); out.push(at(1)); }}""", {'keys': {'camera_save': '1', 'camera_next': '2', 'camera_previous': '3'}})
    first, second = [1, '1 20 300 5 90', 1], [1, '7 7 7 7 7', 2]
    assert out == ['No camera is saved yet.', 'Camera 1 saved', first, second, first, second]


def test_a_view_stands_still_before_its_camera_is_sent_somewhere(ui):
    """a picture between the two would put the camera back to the player, and it would stay there"""
    out = ui(CAMERAS + """order('camera save 1'); const w = root.children[1], set = w.SetAttributeString;
        w.SetAttributeString = function (name, value) { if (name === 'mw_goto') out.push(this.attributes.mw_free || 0); set.call(this, name, value); };
        order('camera 1 1'); out.push(at(1));""")
    assert out == [1, [1, '1 20 300 5 90', 1]]


def test_a_saved_camera_for_the_main_view(ui):
    """the game's own free camera goes there; with the next player it is no longer at the camera"""
    out = ui(CAMERAS + "order('camera save 1'); order('camera 1 0'); out.push(world.commands.slice(-2), state().views[0].camera); order('player 5 0'); out.push(root.attributes.mw_main, state().views[0].camera)")
    assert out == [['spec_mode 4', 'spec_goto 1 20 300 5 90'], 1, 5, 0]


def test_a_view_that_is_steered_away_is_no_longer_at_its_camera(ui):
    out = ui(CAMERAS + "order('camera save'); game(301); out.push(state().views[1].camera); key('f'); out.push(state().views[1].camera); root.children[1].attributes.mw_eye = '1 20 300 5 97'; wait(0.3); out.push(state().views[1].camera, free()[1] > 1)")
    assert out == [1, 1, 0, True]


def test_cameras_are_changed_by_orders(ui):
    """whoever stands at a camera stays there when it goes elsewhere or is deleted; the numbers of the others stay"""
    out = ui(CAMERAS + """const list = () => [state().cameras, save().cameras.map((c) => c.at)]; order('camera save 0'); order('camera save 1'); order('cameraname 2 ' + Buffer.from('Süd').toString('hex')); out.push(list());
        order('camera 1 1'); order('camera update 1 0'); root.children[0].attributes.mw_eye = '9 9 9 9 9'; order('camera update 1 0'); out.push(list()[1], at(1).slice(1)); order('camera 2 1'); order('camera delete 2'); out.push(at(1)); order('camera save 1'); order('cameraname 1'); out.push(list()[0]);""")
    names = [{'n': 1, 'name': 'Camera 1', 'key': ''}, {'n': 2, 'name': 'Süd', 'key': ''}]
    assert out == [[names, ['0 20 300 5 90', '1 20 300 5 90']], ['9 9 9 9 9', '1 20 300 5 90'], ['0 20 300 5 90', 0], [1, '1 20 300 5 90', 0], [names[0], {**names[1], 'name': 'Camera 2'}]]


def test_a_camera_that_cannot_be_saved(ui):
    """without a place, and beyond the last number"""
    out = ui(NOW + "order('camera save'); out.push(notice()); root.children[1].attributes.mw_eye = '1 2 3 4 5'; for (let i = 0; i < 25; i++) order('camera save'); out.push(save().cameras.length, notice(), root.attributes.mw_order_refused === root.attributes.mw_order_done)")
    assert out == ['This view has no place yet.', 24, 'There are 24 cameras already, more are not possible.', True]


@pytest.mark.parametrize('by_hand, changed', [
    ("key('n')", True), ("key('l')", True), ("order('setup update'); pull(find('MwPicture', 1), -300, 200)", True), ("order('sound 1')", True), ("order('set buffs')", True), ("order('camera save'); order('camera 1')", True),
    ("order('source 1 7'); order('player 8 1')", True), ("order('source 1 7')", False), ("order('player 7 1')", False), ("order('look scene buffs off'); order('look 1 border 3')", False)])
def test_a_scene_that_was_changed_by_hand(ui, by_hand, changed):
    """it stays the one in use; saving it or choosing it again ends the change"""
    for end in ('setup update', 'setup 2'):
        assert ui(CAMERAS + f"const now = () => out.push([state().setup, state().changed]); {by_hand}; now(); order('{end}'); now()") == [[2, changed], [2, False]]


def test_saving_keeps_what_a_scene_says_about_its_views(ui):
    """over a scene: a chosen player stays chosen, now the one who is there; whoever is there stays that; a camera stays that camera, any other place is kept. A new scene chooses no player"""
    out = ui(CAMERAS + """const now = () => out.push(state().setups[state().setup - 1].sources, state().setup); for (let i = 0; i < 3; i++) key('n'); order('setup update');
        order('source 1 7'); order('camera save 3'); order('source 3 c1'); now(); order('free 4'); order('player 8 1'); order('setup update'); now(); out.push(save().setups[1].views[4].camera); order('setup save'); now()""")
    assert out == [[0, 7, 0, 'c1', 0], 2, [0, 8, 0, 'c1', 'free'], 2, '4 20 300 5 90', [0, 0, 0, 'c1', 'free'], 7]


def test_a_deleted_scene_leaves_the_screen_as_it_is(ui):
    out = ui(NOW + """order('setup 4'); order('look scene buffs off'); order('look 1 border 5'); const now = () => JSON.stringify([players(), areas(), sound(), root.children.map((w) => [w.BHasClass('MwNo_buffs'), w.style.border])]), before = now();
        order('setup delete 1'); out.push(state().setup); order('setup delete 3'); out.push(now() === before, state().setup, state().changed, state().setups.length)""")
    assert out == [3, True, 0, False, 4]


def test_names_from_the_dock(ui):
    """without one it is called by its number"""
    out = ui(NOW + "const name = () => state().setups[1].name; order('setupname 2 ' + Buffer.from('Lane é').toString('hex')); out.push(name()); order('setupname 2'); out.push(name()); order('setupname 2 4'); order('setupname 9 41'); out.push(name(), root.attributes.mw_order_refused === root.attributes.mw_order_done)")
    assert out == ['Lane é', 'Scene 2', 'Scene 2', True]


LOOKS = NOW + TOOLS + """const box = find('MwOptions'), page = () => box.FindChildrenWithClassTraverse('MwPage').find((p) => p.visible), by = (text) => page().all().find((p) => p.text === text);
    const click = (text) => fire(by(text).BHasClass('MwCheck') ? by(text) : by(text).GetParent()), off = (part) => inUse().map((k) => Number(root.children[k].BHasClass('MwNo_' + part))).join('');"""


def test_looks_of_scenes_and_of_single_views(ui):
    """a value of its own stays, whatever is chosen for a wider level; a key or `set` is only for now"""
    out = ui(LOOKS + """const say = (...orders) => { orders.forEach(order); out.push(off('buffs')); }; key('n'); say('setup update'); say('look 1 buffs off'); say('look all buffs off', 'look all buffs on'); say('look scene buffs off'); say('look 1 buffs on');
        say('setup 4'); say('setup 2'); say('set buffs on'); say('setup 2'); say('reset 1'); say('reset scene')""")
    assert out == ['00', '10', '10', '11', '01', '000', '01', '00', '01', '11', '00']


def test_hud_and_frame_of_a_single_view(ui):
    out = ui(NOW + """key('n'); const now = () => out.push([1, 2].map((k) => root.children[k]).map((w) => [w.BHasClass('MwHudOff'), w.style.border, w.style.boxShadow.slice(0, 9)])); order('look scene border 2'); order('look scene bordercolor ff0000'); now();
        for (const text of ['hud off', 'border 4', 'bordercolor 69e799', 'shadow off']) order('look 1 ' + text); now()""")
    assert out == [[[False, '2px solid #FF0000', '#000000CC']] * 2, [[True, '4px solid #69E799', '#00000000'], [False, '2px solid #FF0000', '#000000CC']]]


def test_page_of_the_look(ui):
    """for all scenes, for this one or for a single view; what has a value of its own is marked, and the arrow takes it back"""
    out = ui(LOOKS + """key('n'); order('setup update'); key('o'); fire(find('MwTabs').GetChild(1)); const undo = () => fire(find('MwAsWider')), now = () => out.push([off('buffs'), by('Buffs').checked, by('Buffs').BHasClass('MwDiffers'), find('MwAsWider').visible]);
        now(); click('2'); click('Buffs'); now(); click('This scene'); now(); click('All scenes'); now(); click('2'); undo(); now(); click('This scene'); click('Buffs'); now(); undo(); now();
        click('All scenes'); click('Souls'); out.push(off('souls')); undo(); out.push(off('souls')); undo(); out.push(off('souls'))""")
    assert out == [['00', True, False, False], ['10', False, True, True], ['10', True, False, False], ['10', True, True, True], ['00', True, False, False], ['11', False, True, True], ['00', True, False, False], '11', '11', '00']


def test_the_look_of_a_view_is_one_click_away(ui):
    out = ui(LOOKS + """key('n'); order('setup update'); tool('MwLook', 2); out.push(page().id, ['All scenes', 'This scene', '1', '2', '3'].filter((text) => by(text).GetParent().BHasClass('MwOn'))); click('Buffs'); out.push(off('buffs')); press('MwLook', 2); out.push(box.visible)""")
    assert out == ['MwPageOverlay', ['3'], '01', False]


def test_the_page_of_the_look_offers_only_what_changes_something(ui):
    """the main view beside windows is the game's own picture; the box of the game is there once, not for every view"""
    out = ui(LOOKS + """key('o'); fire(find('MwTabs').GetChild(1)); const seen = (p) => !p || p === box || p.visible && seen(p.GetParent()), now = () => out.push(['Name at abilities', 'Buffs', 'Shadow', 'Spectator box'].filter((text) => seen(by(text))));
        now(); click('1'); now(); click('2'); now(); key('l'); click('1'); now()""")
    assert out == [['Name at abilities', 'Buffs', 'Shadow', 'Spectator box'], ['Name at abilities'], ['Name at abilities', 'Buffs', 'Shadow'], ['Name at abilities', 'Buffs']]


def test_page_of_the_cameras(ui):
    """+ saves the place of the active view, a click on the number brings it there; so does its key; another place for a camera, and deleting it, need a second click"""
    out = ui(CAMERAS + """key('o'); fire(find('MwTabs').GetChild(2)); const add = find('MwAddCamera'), rows = find('MwCameras').Children(), hint = add.GetParent().Children().find((p) => p.type === 'Label'), part = (i, c) => rows[i].FindChildTraverse(c), kept = () => save().cameras || [];
        const now = () => out.push([rows.filter((r) => r.visible).length, hint.visible]); now(); fire(add); wait(0.3); now(); root.children[1].attributes.mw_eye = '5 5 5 5 5'; wait(0.3); fire(rows[0].GetChild(0)); wait(0.3); out.push(at(1), rows[0].BHasClass('MwOn'));
        const name = rows[0].GetChild(1); name.text = ' Mid '; name.events.oninputsubmit(); fire(rows[0].GetChild(2)); key('y'); out.push(kept()); root.children[1].attributes.mw_eye = '6 6 6 6 6'; fire(part(0, 'MwSaveAgain')); out.push(kept()[0].at); fire(part(0, 'MwSaveAgain')); out.push(kept()[0].at);
        root.children[1].attributes.mw_eye = '7 7 7 7 7'; key('y'); out.push(at(1)); fire(part(0, 'MwDelete')); out.push(kept().length); fire(part(0, 'MwDelete')); wait(0.3); now()""")
    assert out == [[0, True], [1, False], [1, '1 20 300 5 90', 1], True, [{'number': 1, 'name': 'Mid', 'key': 'y', 'at': '1 20 300 5 90'}], '1 20 300 5 90', '6 6 6 6 6', [1, '6 6 6 6 6', 1], 1, [0, True]]


def test_a_view_of_the_scene_gets_its_source_and_sound_on_the_page(ui):
    out = ui(SETUPS_PAGE + STRIP + """const halves = find('MwPageScenes').FindChildrenWithClassTraverse('MwHalf'), view = (i) => halves[i % 2].Children()[i >> 1], source = (i) => view(i).FindChildrenWithClassTraverse('MwWord')[0], said = () => [source(1).GetChild(0).text, players(), state().setups[1].sources];
        fire(source(1)); fire(heads()[6]); wait(0.3); out.push(...said()); fire(source(1)); fire(shelf()[0]); wait(0.3); out.push(...said());
        fire(view(1).FindChildrenWithClassTraverse('MwButton').pop()); out.push(sound()); fire(find('MwPageScenes').all().find((p) => p.text === 'Sound: always the active view').GetParent()); out.push(state().sound_active)""")
    assert out == ['Hero 7', [7], [0, 7], 'Any player', [7], [0, 0], 1, True]


def test_only_the_pictures(ui):
    """no button, no message; the keys go on working"""
    out = ui("root.attributes.mw_cursor = 1; key('r'); const bare = () => hud.BHasClass('MwClean') && !find('MwMainTools').visible && !find('MwTools', 1).visible; out.push(bare(), notice()); key('n'); out.push(players(), notice()); key('r'); out.push(bare(), notice() !== '')",
             {'keys': {'clean': 'r'}})
    assert out == [True, '', [2, 3], '', False, False]


def test_ctrl_shows_the_pointer_for_the_button_of_a_warning(ui):
    out = ui(NOW + """const label = () => find('MwHush').GetChild(0).text, pointer = () => world.commands.filter((c) => c.startsWith('hud_free_cursor')).pop();
        key('n'); wait(.3); out.push(label()); root.attributes.mw_ctrl = 1; wait(.3); out.push(pointer()); press('MwHush'); wait(.3); out.push(pointer());""")
    assert out == ["CTRL + CLICK: DON'T SHOW AGAIN", 'hud_free_cursor 1', 'hud_free_cursor 0']


def test_warnings_are_switched_off_where_they_appear(ui):
    out = ui(NOW + "const now = () => out.push([notice(), front.BHasClass('MwWarning')]); key('n'); now(); press('MwHush'); now(); key('n'); key('n'); wait(6); now(); key('e'); now(); out.push(save().window.messages)")
    assert out[0][1] is True and out[0][0].startswith('The game now draws 3') and out[1] == ['Warnings are off. They can be switched on again in the options.', False]
    assert out[2][0] == '' and out[3] == ['Sound: Hero 5', False] and out[4] == 'no_warnings'


def test_no_message_at_all(ui):
    out = ui("game(19); key('n'); key('e'); out.push(notice()); game(19); out.push(notice()); key('e'); out.push(notice())")
    assert out == ['', 'Messages are on', 'Sound: main view']


@pytest.mark.parametrize('given, there', [
    ('player 5 1', [[1, [5]], 0]), ('player 5 0', [[5, [2]], 0]), ('main 1', [[2, [1]], 0]), ('sound 1', [[1, [2]], 1]), ('sound active', [[1, [2]], 1]), ('setup 5', [[1, [1, 2, 3, 4, 5, 6]], 0]),
    ('add', [[1, [2, 3]], 0]), ('windows', [[1, []], 0]), ('close 1', [[1, []], 0]), ('split', [[1, [1, 2]], 0]), ('select 0', [[1, [2]], 0]), ('next', [[1, [3]], 0]),
    ('layout equal', [[1, [1, 2]], 0]), ('views 3', [[1, [2, 3, 4]], 0]), ('views 0', [[1, []], 0]), ('source 1 7', [[1, [7]], 0]), ('source 0 5', [[5, [2]], 0]),
    *[(text, [[1, [2]], 0]) for text in ('', 'player', 'player 99 1', 'player 5 9', 'setup 99', 'setup update 99', 'setup delete', 'setup delete 99', 'close 0', 'main 7', 'sound 9', 'toString', 'constructor',
                                         '__proto__', 'player 5 1x', 'layout', 'layout round', 'views 6', 'source 1', 'source 1 99', 'source 1 c3', 'source 9 1', 'camera 3', 'camera delete 3', 'camera update 3',
                                         'look all', 'look all jump', 'look 9 health', 'look here health', 'look all border 9', 'style 9', 'style full here', 'reset', 'reset 9')]])
def test_orders_of_the_dock(ui, given, there):
    """what makes no sense is left out, and every order is answered once"""
    out = ui(NOW + f"order({json.dumps(given)}); out.push([root.attributes.mw_main, players()], sound(), root.attributes.mw_order_done, root.attributes.mw_order_refused || 0)")
    assert out == [*there, 1, int(there == [[1, [2]], 0] and given != 'select 0')]


@pytest.mark.parametrize('orders, name, value', [
    (['set buffs'], 'buffs', False), (['set buffs', 'set buffs'], 'buffs', True), (['set crosshair off'], 'crosshair', False), (['set stamina on'], 'stamina', True), (['set activeitems off'], 'activeitems', False),
    (['set hud off'], 'hud', False), (['set border 0'], 'border', 0), (['set border 8'], 'border', 8), (['set border 8', 'set border'], 'border', 0), (['set border 8', 'set border', 'set border'], 'border', 8), (['set shadow'], 'shadow', False),
    (['set bordercolor team'], 'bordercolor', 'team'), (['set bordercolor 69e799'], 'bordercolor', '#69E799'), (['set bordercolor 69e79980'], 'bordercolor', '#69E79980'), (['set box'], 'box', 'hidden')])
def test_an_order_changes_the_look_for_now(ui, orders, name, value):
    """all views look like that until another scene comes"""
    out = ui(NOW + "const kept = JSON.stringify(save());" + ''.join(f'order({json.dumps(text)}); ' for text in orders) +
             f"out.push(state().options.{name}, state().changed, kept === JSON.stringify(save()), root.attributes.mw_order_refused || 0); order('setup 2'); out.push(state().options.{name}, state().changed)")
    before = {'border': 1, 'bordercolor': '#FFEFD740', 'box': 'own'}.get(name, True)
    assert out == [value, value != before, True, 0, before, False]


@pytest.mark.parametrize('given, group, name, value', [('set messages nowarnings', 'window', 'messages', 'no_warnings'), ('set buttons', 'window', 'buttons', False), ('set teamnames instead', 'teams', 'names', 'instead')])
def test_an_order_sets_an_option(ui, given, group, name, value):
    assert ui(NOW + f"order({json.dumps(given)}); out.push(save().{group}.{name}, state().options.{given.split()[1]})") == [value, value]


@pytest.mark.parametrize('given', ['set', 'set width 800', 'set open off', 'set split on', 'set sound 1', 'set scene 3', 'set constructor', 'set proto on', 'set border 9', 'set border 1x', 'set border 1 2',
                                   'set buffs maybe', 'set buffs 1', 'set bordercolor', 'set bordercolor red', 'set bordercolor fff', 'set bar left', 'set activeitems off now'])
def test_an_option_that_does_not_exist_changes_nothing(ui, given):
    out = ui(NOW + f"wait(3); const before = [JSON.stringify(save()), state()]; order({json.dumps(given)}); out.push(before[0] === JSON.stringify(save()), JSON.stringify(before[1]) === JSON.stringify(state()), root.attributes.mw_order_refused)")
    assert out == [True, True, 1]


def test_the_dock_knows_every_option_that_is_seen(ui):
    own = {'open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'sound', 'scene'}                # these have orders of their own
    seen = {name.replace('_', ''): rule['default'] for group in ('window', 'show') for name, rule in build.CHOICES[group].items() if name not in own}
    assert ui(NOW + 'out.push(state().options)') == [{**seen, 'guide': False, 'teamnames': 'below', 'teamlogos': False}]


# plates(): the names under the souls of the two teams, symbols(): the pictures there in place of the game's symbols, above(k): at the abilities of view k, as [player, logo, team]; None: nothing
TEAMS = NOW + '''const hex = (name) => Buffer.from(name, 'utf8').toString('hex'), named = (n) => state().teams.map((team) => team.name);
    const badge = (p) => p.visible === false ? null : ['player', 'logo', 'team'].map((part) => p.FindChildrenWithClassTraverse('MwTag_' + part)[0]).map((p) => !p || p.visible === false ? '' : p.text || p.style.backgroundImage || '');
    const plates = () => front.FindChildrenWithClassTraverse('MwPlate').map((p) => p.visible ? p.text : null), symbols = () => { wait(1.1); return hud.FindChildrenWithClassTraverse('TeamIcon').map((p) => p.style.backgroundImage || null); };
    const above = (k) => badge(k ? find('MwAbove', k) : find('MwAboveMain'));
    '''
RATS, CATS = '00112233445566aa', 'ffeeddccbbaa0011'
LOGOS = [[RATS, 'Rats'], [CATS, 'Cats']]
PICTURE = 'url("s2r://panorama/images/multiwatch/{}_png.vtex")'


def test_names_of_the_teams(ui):
    out = ui(TEAMS + '''out.push(plates());
        order('team 1 ' + hex('Rats & Söhne 队')); out.push(plates(), named());
        order('team 2 ' + hex('Cats')); out.push(plates());
        order('set teamnames off'); out.push(plates(), named()); order('set teamnames instead');
        order('team 1'); out.push(plates(), named(), save().teams.name_2);''')
    assert out == [[None, None], ['Rats & Söhne 队', None], ['Rats & Söhne 队', ''], ['Rats & Söhne 队', 'Cats'], [None, None], ['Rats & Söhne 队', 'Cats'], [None, 'Cats'], ['', 'Cats'], 'Cats']


def test_the_window_of_the_menu_hears_the_names_and_logos_of_the_teams(ui):
    out = ui(TEAMS + f'''const lines = () => {{ wait(3); return world.commands.splice(0).filter((c) => c.includes('mw_teams')); }}; out.push(lines());
        order('team 1 ' + hex('Söhne 队')); order('logo 2 {CATS}'); order('set teamnames instead'); order('set teamlogos on'); out.push(lines().pop(), lines());''', logos=LOGOS)
    assert out == [['echo mw_teams below 0 - - - -'], f'echo mw_teams instead 1 {"Söhne 队".encode().hex()} - - {CATS}', []]          # only what is new
    hears = re.search(r'/(\^echo mw_teams .*\$)/', (ROOT / 'ui/menu.js').read_text(encoding='utf-8'))[1]
    assert all(re.match(hears, line) for line in (*out[0], out[1]))


def test_logos_of_the_teams(ui):
    out = ui(TEAMS + f'''out.push(state().logos); order('logo 1 {RATS}'); out.push(symbols());
        order('logo 2 {CATS}'); order('team 2 ' + hex('Cats')); out.push(symbols(), plates());
        order('set teamlogos off'); out.push(symbols()); order('set teamlogos on'); order('logo 1'); out.push(symbols(), state().teams.map((team) => team.logo));''', logos=LOGOS)
    assert out == [LOGOS, [PICTURE.format(RATS), None], [PICTURE.format(RATS), PICTURE.format(CATS)], [None, 'Cats'], [None, None], [None, PICTURE.format(CATS)], ['', CATS]]


def test_the_logo_of_the_amber_team_keeps_its_colours(ui):
    """The game colours symbol and souls of the amber team dark together."""
    out = ui(TEAMS + f'''const washes = () => {{ wait(1.1); return hud.FindChildrenWithClassTraverse('TeamIcon').map((p) => [p.GetParent(), ...p.GetParent().Children()].map((q) => q.style.washColor || null)); }};
        order('logo 1 {RATS}'); order('logo 2 {CATS}'); out.push(washes()); order('logo 1'); out.push(washes());''', logos=LOGOS)
    assert out == [[['none', '#201500', 'none'], [None, None, None]], [[None, None, None], [None, None, None]]]


def test_a_logo_whose_file_is_gone_is_left_out(ui):
    assert ui(TEAMS + 'out.push(symbols(), plates())', {'teams': {'logo_1': RATS, 'name_1': 'Rats', 'logos': True}}) == [[None, None], ['Rats', None]]


@pytest.mark.parametrize('swap', ["order('teams swap')", 'game(20)', "key('f8')"])
def test_the_teams_change_sides(ui, swap):
    teams = {'name_1': 'Rats', 'name_2': '', 'logo_1': RATS, 'logo_2': CATS, 'logos': True}
    out = ui(TEAMS + f'''{swap}; out.push(symbols(), plates(), save().teams); {swap}; out.push(state().teams.map((team) => [team.name, team.logo]));''', {'teams': teams, 'keys': {'swap_teams': 'f8'}}, logos=LOGOS)
    assert out[:2] == [[PICTURE.format(CATS), PICTURE.format(RATS)], [None, 'Rats']]
    assert out[2:] == [{'name_1': '', 'name_2': 'Rats', 'logo_1': CATS, 'logo_2': RATS}, [['Rats', RATS], ['', CATS]]]


@pytest.mark.parametrize('given', ['team 3 41', 'team 1 4', 'team 1 zz', 'team 1 ff', 'team 1 0a41', 'team 1 ' + '41' * 25, 'team', 'teams', 'teams swap 1', 'teams change', f'logo 0 {RATS}', 'logo 1 ' + '0' * 16, 'logo 1 rats'])
def test_orders_for_a_team_with_a_mistake_change_nothing(ui, given):
    out = ui(TEAMS + f"const before = JSON.stringify(save()); order({given!r}); out.push(before === JSON.stringify(save()), root.attributes.mw_order_refused)", {'teams': {'name_1': 'Rats'}}, logos=LOGOS)
    assert out == [True, 1]


# the page of the teams in the options window: type(side, text) writes a name, lit(): which logo each team has there
TEAMS_PAGE = TEAMS + '''key('o'); fire(find('MwTabs').all().find((p) => p.text === 'Teams').GetParent());
    const sheet = find('MwOptions').FindChildrenWithClassTraverse('MwPage').find((p) => p.visible), names = sheet.FindChildrenWithClassTraverse('MwClub'), shelves = sheet.FindChildrenWithClassTraverse('MwShelf').map((p) => p.Children());
    const type = (side, text) => { names[side - 1].text = text; names[side - 1].events.oninputsubmit(); wait(0.3); }, lit = () => shelves.map((row) => row.map((b) => b.BHasClass('MwOn')).indexOf(true));
    '''


def test_names_are_written_on_the_page_of_the_teams(ui):
    out = ui(TEAMS_PAGE + '''type(1, '  Rats  '); type(2, 'Cats'); out.push(save().teams, names.map((name) => name.text), plates()); type(1, ''); out.push(save().teams, plates()[0]);''')
    assert out == [{'name_1': 'Rats', 'name_2': 'Cats'}, ['Rats', 'Cats'], ['Rats', 'Cats'], {'name_2': 'Cats'}, None]


def test_a_name_from_the_dock_does_not_disturb_somebody_who_types(ui):
    out = ui(TEAMS_PAGE + '''names[0].BHasKeyFocus = () => true; names[0].text = 'Ra'; for (const side of [1, 2]) order('team ' + side + ' ' + hex('Cats')); wait(0.3); out.push(names.map((name) => name.text));''')
    assert out == [['Ra', 'Cats']]


def test_logos_are_chosen_on_the_page_of_the_teams(ui):
    """the first one switches them on; they are off at first"""
    out = ui(TEAMS_PAGE + '''out.push(shelves.map((row) => row.length), lit(), state().options.teamlogos); fire(shelves[0][2]); fire(shelves[1][1]); out.push(lit(), save().teams, symbols()); fire(shelves[0][0]); out.push(lit(), save().teams);''', logos=LOGOS)
    assert out == [[3, 3], [0, 0], False, [2, 1], {'logos': True, 'logo_1': CATS, 'logo_2': RATS}, [PICTURE.format(CATS), PICTURE.format(RATS)], [0, 1], {'logos': True, 'logo_2': RATS}]


def test_one_button_swaps_the_teams_on_their_page(ui):
    out = ui(TEAMS_PAGE + '''fire(find('MwExchange')); wait(0.3); out.push(named(), names.map((name) => name.text), lit());''', {'teams': {'name_1': 'Rats', 'logo_1': RATS, 'name_2': 'Cats'}}, logos=LOGOS)
    assert out == [['Cats', 'Rats'], ['Cats', 'Rats'], [0, 1]]


def test_names_of_the_teams_stand_under_their_souls(ui):
    """the clock is between the two bars; the game's own signs under them make room for a name, and the name for the scoreboard"""
    out = ui(TEAMS + '''const pushed = () => { wait(1.1); return ['RejuvenatorFriendly', 'RejuvenatorEnemy'].map((id) => find(id).style.transform || null); };
        out.push(pushed()); order('team 2 ' + hex('Cats')); out.push(pushed(), front.FindChildrenWithClassTraverse('MwUnderBar').map((p) => p.style.position)); order('team 2'); out.push(pushed());''')
    assert out == [[None, None], [None, 'translateY( 16px )'], ['848px 87px 0px', '962px 87px 0px'], [None, None]]


def test_team_beside_the_name_of_a_player(ui):
    """in the picture of a view, and in our box for the main view; nothing for a team without a name and a logo"""
    out = ui(TEAMS + '''const clubs = () => [find('MwCalledTeam', 1), find('MwBoxTeam')].map((p) => p.BHasClass('MwEmpty') ? null : badge(p).slice(1)), off = () => find('MwWindow1').BHasClass('MwNo_team');
        key('n'); out.push(clubs()); order('player 8 1'); out.push(clubs()); order('set teamnames off'); out.push(clubs(), off()); order('set team off'); out.push(off());''',
             {'window': {'box': 'own'}, 'teams': {'name_1': 'Rats', 'name_2': 'Cats', 'logo_2': CATS, 'logos': True}}, logos=LOGOS)
    rats, cats, logo = ['', 'Rats'], [PICTURE.format(CATS), 'Cats'], [PICTURE.format(CATS), '']
    assert out == [[rats, rats], [cats, rats], [logo, None], False, True]


def test_preview_names_the_team_of_the_active_view(ui):
    """above the abilities: the chosen name, and the game's own for a team without one"""
    out = ui(TEAMS + '''const team = () => { wait(.3); return find('MwPartTeam').text; };
        key('n'); key('o'); out.push(team()); order('player 8 2'); out.push(team());''', {'teams': {'name_1': 'Rats'}})
    assert out == ['Rats', 'Text of #Citadel_Team2_Name']


@pytest.mark.parametrize('names, picture, ours', [('below', [None, 'auto 36px', '50% 0%'], ['', 'Cats']), ('instead', ['none', None, None], ['', 'Cats']), ('off', [None] * 3, None)])
def test_the_name_of_a_patron_is_that_of_the_team(ui, names, picture, ours):
    """while a base is under attack the game shows the name of its patron, and that is a picture"""
    out = ui(TEAMS + '''const boss = new Panel('Panel', new Panel('Panel', new Panel('Panel', hud, 'objectives_health_friendly'), 'team_enemy_container'), '', { class: 'is_titan' }), title = new Panel('Panel', boss, 'patron_logo');
        title.size = [360, 80]; title.at = { x: 1100, y: 186 };
        const look = () => { wait(2.2); const p = front.FindChildrenWithClassTraverse('MwPatron')[0]; out.push(['Image', 'Size', 'Position'].map((part) => title.style['background' + part] || null), p && p.visible && !p.BHasClass('MwEmpty') ? badge(p).slice(1) : null, p ? p.style.position : null); };
        look(); order('team 2'); look(); title.DeleteAsync(0); wait(1.1); out.push(front.FindChildrenWithClassTraverse('MwPatron').length);''', {'teams': {'name_2': 'Cats', 'names': names}})
    place = '825px 140px 0px' if ours else None
    assert out == [picture, ours, place, [None] * 3, None, place, 0]


def test_player_and_team_above_the_abilities(ui):
    out = ui(TEAMS + '''key('n'); out.push(above(0), find('MwWindow1').BHasClass('MwNo_name_above')); order('set nameabove on'); out.push(above(0), find('MwWindow1').BHasClass('MwNo_name_above')); order('player 8 1'); out.push(above(1), find('MwAbove', 1).BHasClass('MwEnemy'));
        order('split'); out.push(above(0), badge(find('MwAbove', 0)));''', {'teams': {'name_1': 'Rats', 'logo_2': CATS, 'logos': True}}, logos=LOGOS)
    assert out == [None, True, ['Name 1', '', 'Rats'], False, ['Name 8', PICTURE.format(CATS), 'Text of #Citadel_Team2_Name'], True, None, ['Name 1', '', 'Rats']]


@pytest.mark.parametrize('names, said', [('below', 'Text of #Citadel_Team2_Name<br>R&amp;D &lt;b&gt;'), ('instead', 'R&amp;D &lt;b&gt;'), ('off', None)])
def test_the_winner_has_the_name_of_the_team(ui, names, said):
    out = ui('''const end = new Panel('CitadelHudMatchEnd', core, ''), line = new Panel('Label', new Panel('Panel', end, ''), 'TeamResultsTop');
        line.text = 'Text of #Citadel_Team2_Name'; wait(1.1); out.push((end.variables || {}).team_name || null);''', {'teams': {'name_2': 'R&D <b>', 'names': names}})
    assert out == [said]


@pytest.mark.parametrize('given', ['setup update 0x3', 'setup update 3e0', 'setup update 99', 'setup update 3 4', 'setup 3 4', 'setup constructor', 'setup save all', 'hud 1', 'clean off', 'add 3', 'next 2', 'player 0x5', 'free 1 1'])
def test_orders_with_a_mistake_change_nothing(ui, given):
    out = ui(NOW + f"wait(3); const before = [JSON.stringify(save()), state()]; order({json.dumps(given)}); out.push(before[0] === JSON.stringify(save()), JSON.stringify(before[1]) === JSON.stringify(state()), root.attributes.mw_order_refused)")
    assert out == [True, True, 1]


@pytest.mark.parametrize('before, given, words', [
    ('die(2)', 'main 1', 'Hero 2 is dead and cannot be in the main view before the respawn'),
    ("for (let i = 0; i < 4; i++) order('add')", 'add', 'More than 5 other views are not possible.')])
def test_the_dock_is_told_why_an_order_was_not_possible(ui, before, given, words):
    """also with a clean picture, where the game says nothing; the words go with the answer and are not there for ever"""
    out = ui(NOW + DEAD + f"key('r'); {before}; wait(1); order({json.dumps(given)}); out.push(notice(), state().said, root.attributes.mw_order_refused === root.attributes.mw_order_done); "
             "wait(6); out.push(state().said); order('sound 1'); out.push(root.attributes.mw_order_refused === root.attributes.mw_order_done)", {'keys': {'clean': 'r'}})
    assert out == ['', words, True, '', False]


@pytest.mark.parametrize('messages, there', [('all', True), ('no_warnings', False), ('none', False)])
def test_the_dock_gets_a_warning_only_with_warnings_on(ui, messages, there):
    out = ui(NOW + "order('add'); out.push(state().said.includes('frame rate drops'))", {'window': {'messages': messages}})
    assert out == [there]


def test_no_orders_without_a_match(ui):
    assert ui(NOW + "root.attributes.mw_blocked = 1; wait(0.3); order('add'); out.push(root.attributes.mw_order_done, root.attributes.mw_order_refused); root.attributes.mw_blocked = 0; wait(0.3); out.push(players())") == [1, 1, [2]]


def test_what_the_dock_gets_to_know(ui):
    out = ui(NOW + "out.push(root.attributes.mw_state || ''); key('f9'); key('e'); hud.all().find((p) => p.attributes.mw_slot === 1).AddClass('Dead'); out.push(state()); const n = root.attributes.mw_states; wait(3); out.push(root.attributes.mw_states - n)".replace('const n', 'wait(6); const n'))
    assert out[0] == '' and out[2] == 0, 'only for a dock, and only when something changed'
    now = out[1]
    assert {k: now[k] for k in ('blocked', 'selected', 'sound', 'windows', 'split', 'larger', 'hud', 'clean', 'messages', 'max', 'setup')} == \
        dict(blocked=False, selected=1, sound=1, windows=True, split=True, larger=True, hud=True, clean=False, messages=True, max=6, setup=4)
    assert [v['player'] for v in now['views']] == [1, 2, 3] and [[v[k] for k in 'xywh'] for v in now['views']] == [[0, 0, 160, 240], [160, 0, 80, 120], [160, 120, 80, 120]]
    assert len(now['players']) == 12 and now['players'][0] == {'n': 1, 'hero': 'Hero 1', 'name': now['players'][0]['name'], 'team': 0, 'dead': 1 == 1}
    assert [s['name'] for s in now['setups']][:3] == ['Main view only', 'One window', 'Side by side'] and now['setups'][2]['key'] == 'F8' and len(now['setups'][4]['views']) == 6


def rates(ui, code):
    return ui(NOW + "const rates = () => state().setups.slice(0, 5).map((s) => s.fps); const run = (fps, s = 40) => { root.attributes.mw_time = Math.round(1e6 / fps); wait(s); }; key('f5');" + code)


def test_the_dock_gets_to_know_the_frame_rate_of_every_view(ui):
    out = ui(NOW + "key('f8'); root.attributes.mw_time = 8000; find('MwWindow1').SetAttributeInt('mw_time', 20000); wait(.3); out.push(state().views.map((v) => v.fps))")
    assert out == [[125, 50]]


def test_expected_frame_rates_are_measured_ones_or_follow_from_them(ui):
    """scenes 1 to 5: 144, 114, 113, 94 and 53 in the table of the README; this computer has half of that, then 60 with two views side by side"""
    out = rates(ui, "run(72); out.push(rates()); key('f8'); run(60); out.push(rates())")
    assert out[0] == [[72, True], [57, False], [56, False], [47, False], [26, False]]
    assert out[1] == [[72, True], [60, False], [60, True], [50, False], [28, False]]


def test_a_scene_is_expected_to_lie_between_those_with_less_and_with_more_to_draw(ui):
    """a limit of 60 frames per second, which only six views do not reach"""
    out = rates(ui, "run(60); key('f10'); run(50); out.push(rates())")
    assert out == [[[60, True], [58, False], [58, False], [56, False], [50, True]]]


def test_the_first_seconds_of_a_scene_are_not_measured(ui):
    assert rates(ui, "run(100); key('f8'); run(100, 2); out.push(rates()[2][1]); run(50, 10); out.push(rates()[2])") == [False, [50, True]]


def test_the_dock_gets_to_know_scenes_cameras_and_looks(ui):
    out = ui(CAMERAS + """order('setup 3'); order('camera save 1'); order('source 1 c1'); order('source 0 4'); order('look all souls off'); order('look scene border 3'); order('look 1 hud off'); order('look 1 activeitems off'); order('sound active'); out.push(state())""")
    now = out[0]
    assert now['cameras'] == [{'n': 1, 'name': 'Camera 1', 'key': ''}] and [(v['player'], v['camera']) for v in now['views']] == [(4, 0), (now['views'][1]['player'], 1)] and now['setups'][2]['sources'] == [4, 'c1']
    assert (now['setup'], now['changed'], now['sound'], now['sound_active']) == (3, True, 1, True), 'the sound is not saved with the scene yet'
    assert set(now['look']['all']) == {name.replace('_', '') for name in build.SETUPS['look']} and now['look']['all']['souls'] is False
    assert now['look']['scene'] == {'border': 3} and now['look']['views'] == [{}, {'hud': False, 'activeitems': False}] and now['options']['border'] == 3


def test_settings_that_are_too_long_are_not_cut_off(ui):
    """the game keeps 16383 bytes; it says so once and leaves what was kept before"""
    out = ui(NOW + """order('setup 5'); for (let v = 0; v < 6; v++) order('style ' + ['simple', 'stream'][v % 2] + ' ' + v); const said = [];
        for (let n = 1; n <= 12; n++) { order('setup ' + (n < 7 ? 'save' : 'update ' + (n - 6))); for (let i = 0; i < 4; i++) { wait(0.5); said.push(notice()); } }
        out.push(said.filter((text, i) => text.startsWith('These') && text !== said[i - 1]), root.attributes.mw_save.length > 14000, root.attributes.mw_save.length < 16384, JSON.parse(root.attributes.mw_save).setups.length)""")
    assert out == [['These settings are too long to be kept. Delete a scene or a camera.'], True, True, 12]


SETUPS_PAGE = NOW + "key('o'); fire(find('MwTabs').GetChild(0)); const rows = find('MwOptions').FindChildrenWithClassTraverse('MwSetup'), shownRows = () => rows.filter((r) => r.visible).length, part = (i, c) => rows[i].FindChildrenWithClassTraverse(c)[0] || rows[i].FindChildTraverse(c);"


def test_page_of_the_scenes(ui):
    """a click on the drawing uses a scene; one click saves into the one in use, two into another one, and two delete"""
    out = ui(SETUPS_PAGE + """const lit = (name) => rows.map((r) => r.BHasClass(name)).indexOf(true), save2 = (i) => { fire(part(i, 'MwSaveAgain')); return [save().setups?.[i].views.length, lit('MwOn'), lit('MwChanged')]; };
        out.push(shownRows()); fire(part(2, 'MwDrawing')); out.push([areas().length, lit('MwOn'), lit('MwChanged')]); key('n'); out.push(lit('MwChanged'), save2(2), save2(1), save2(1), save().setups[1].name);
        fire(part(0, 'MwDelete')); wait(5); fire(part(0, 'MwDelete')); out.push(shownRows()); fire(part(0, 'MwDelete')); out.push(shownRows(), save().setups[0].name)""")
    assert out == [6, [2, 2, -1], 2, [3, 2, -1], [2, 2, -1], [3, 1, -1], 'One window', 6, 5, 'One window']


def test_the_second_click_is_for_the_same_setup(ui):
    """the next setup moves up under the mouse when one is deleted"""
    out = ui(SETUPS_PAGE + "const names = () => save().setups.map((s) => s.name); for (const i of [1, 0, 0, 1]) fire(part(i, 'MwDelete')); out.push(names().slice(0, 2), names().length); fire(part(1, 'MwDelete')); out.push(names().slice(0, 2))")
    assert out == [['One window', 'Side by side'], 5, ['One window', 'One large, two small']]


def test_a_setup_gets_a_name_and_a_key(ui):
    out = ui(SETUPS_PAGE + """const name = part(1, 'MwName'); name.text = '  Lane 1  '; name.events.oninputsubmit(); wait(0.3); out.push(save().setups[1].name, name.text); fire(part(1, 'MwKey')); key('y'); out.push(save().setups[1].key);
        key('o'); key('f5'); key('y'); out.push(areas().length); name.BHasKeyFocus = () => true; key('f5'); out.push(areas().length)""")
    assert out == ['Lane 1', 'Lane 1', 'y', 1, 1]


START_PAGE = """const box = find('MwOptions'), isOpen = () => box.visible && find('MwStartTab').BHasClass('MwOn'), choices = find('MwChoices').Children(), save = () => { wait(1.1); return JSON.parse(root.attributes.mw_save); };
    const dress = (name) => find('MwChoices').GetParent().all().find((p) => p.text === name && p.GetParent().BHasClass('MwWord')).GetParent();"""
GUIDE = {'window': {'guide': True}}


def test_the_page_to_start_with_opens_by_itself_once(ui):
    """as soon as there is somebody to show; the next time only if the user wants that"""
    out = ui(START_PAGE + "out.push(isOpen(), save().window.guide); key('o'); wait(5); out.push(isOpen(), find('MwChoices').GetParent().visible); key('o'); out.push(isOpen());", GUIDE)
    assert out == [True, False, False, True, True]
    assert ui(START_PAGE + 'wait(5); out.push(isOpen())', GUIDE, '{"window": {"guide": false}}') == [False]


@pytest.mark.parametrize('settings, before', [({'window': {'guide': True, 'open': False}}, ''), ({'window': {'guide': True, 'clean': True}}, ''), (GUIDE, 'nobody')])
def test_the_page_to_start_with_waits_for_a_second_view(ui, settings, before):
    out = ui(START_PAGE + ("out.push(isOpen()); key('v'); wait(1.2); out.push(isOpen())" if 'open' in settings['window'] else "wait(3); out.push(isOpen())"), settings)
    assert out[0] is (before == 'nobody') and (len(out) == 1 or out[1] is ('clean' not in settings['window']))


def test_arrangements_on_the_page_to_start_with(ui):
    """one click each, on the drawing or on the name; the one that is on is lit"""
    out = ui(START_PAGE + """const lit = () => choices.map((c) => c.BHasClass('MwOn')).indexOf(true); key('o'); out.push(...[0, 1].map((n) => choices.filter((c) => c.visible).map((c) => c.GetChild(1).GetChild(n).text)));
        for (const [i, part] of [[2, 0], [3, 1], [0, 0]]) { fire(choices[i].GetChild(part)); out.push([lit(), views().length]); }
        out.push(choices[3].GetChild(0).Children().filter((f) => f.visible).length)""")
    assert out == [['Main view only', 'One window', 'Side by side', 'One large, two small', 'Left team', 'Right team'], ['F5', 'F6', 'F8', 'F9', 'F10', 'F11'], [2, 2], [3, 3], [0, 0], 3]


def test_looks_on_the_page_to_start_with(ui):
    """for all scenes. The one that is on is lit; none after a change by hand"""
    out = ui(START_PAGE + """const now = () => out.push([['Simple', 'Full', 'Stream'].filter((name) => dress(name).BHasClass('MwOn')).join(), find('MwWindow1').BHasClass('MwNo_buffs')]);
        key('o'); now(); fire(dress('Simple')); now(); key('f8'); now(); fire(dress('Stream')); now(); out.push(save().window.border); fire(find('MwTabs').GetChild(1)); fire(box.all().find((p) => p.text === 'All scenes').GetParent());
        fire(box.all().find((p) => p.text === 'Buffs')); fire(find('MwStartTab')); now()""")
    assert out == [['Full', False], ['Simple', True], ['Simple', True], ['Stream', False], 2, ['', True]]


def test_page_to_start_with_when_there_is_nobody(ui):
    """it says how to get there, over the Esc menu of the hideout"""
    out = ui(START_PAGE + "key('o'); out.push(isOpen(), find('MwNobody').visible); key('o'); root.attributes.mw_blocked = 1; hud.AddClass('ShowEscapeMenu'); wait(1.2); fire(find('MwMenuEntry').GetChild(0)); wait(0.3); out.push(isOpen(), find('MwNobody').visible)")
    assert out == [True, False, True, True]


@pytest.mark.parametrize('orders, there', [
    ([], [2, 2, [2, 2]]), (['style 1'], [2, 1, [1, 1]]), (['style stream all'], [3, 3, [3, 3]]), (['style simple 1'], [2, 2, [2, 1]]), (['style simple 1', 'style stream scene'], [2, 3, [3, 1]]),
    (['style simple 1', 'reset 1'], [2, 2, [2, 2]]), (['style simple', 'reset scene'], [2, 2, [2, 2]]), (['look scene items off'], [2, 0, [0, 0]])])
def test_orders_for_a_look(ui, orders, there):
    """of all scenes, of the scene in use and of each view; 0 is none of the ready-made ones"""
    out = ui(NOW + "key('f8'); " + ''.join(f'order({json.dumps(text)}); ' for text in orders) + "const { style, styles } = state(); out.push([style.all, style.scene, style.views], styles, root.attributes.mw_order_refused || 0)")
    assert out == [there, ['Simple', 'Full', 'Stream'], 0]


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


def test_the_file_as_valve_delivers_it_keeps_the_game_as_a_mod_folder():
    """it has only Game lines. The game looks for its default keys in the folders called Mod: with ours alone it ends at the start"""
    stock = re.sub(r'\t\t\t(Mod|Write|AddonRoot|Game +citadel/grimoire).*\n', '', GAMEINFO).replace('Game                core', 'Game citadel\n\t\t\tGame core')
    text = play.gameinfo(stock, pathlib.Path('C:/Steam/Deadlock/game'), pathlib.Path('C:/mod/game'))
    assert re.findall(r'^\s*(Mod ".*")$', text, re.M) == ['Mod "citadel"', 'Mod "../../Steam/Deadlock/game/citadel"']
    assert text.index('Mod "citadel"') < text.index('Game "../../Steam/Deadlock/game/citadel"')


@pytest.mark.parametrize('folder, game, place', [('game', 'C:/Deadlock/game', 'C:/mods/multiwatch/game'), ('game', 'c:/Deadlock/game', 'C:/mods/multiwatch/game'),
                                                 ('game', 'D:/Deadlock/game', 'D:/deadlock-multiwatch'), ('', 'D:/Deadlock/game', 'D:/deadlock-multiwatch'),
                                                 ('D:/mine', 'D:/Deadlock/game', 'D:/mine'), ('../other', 'D:/Deadlock/game', 'C:/mods/other'), ('game', None, 'C:/mods/multiwatch/game')])
def test_the_second_folder_is_on_the_drive_of_the_game(monkeypatch, folder, game, place):
    monkeypatch.setattr(play, 'here', pathlib.Path('C:/mods/multiwatch'))
    assert play.second_folder({'folder': folder}, game and pathlib.Path(game)) == pathlib.Path(place)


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
                                            ({'window': {'buttons': 'always'}}, '"buttons" in "window" cannot be "always"'),
                                            ({'window': {'views': 2.5}}, '"views" in "window" cannot be 2.5'), ({'places': {'window_2': '0 0 000'}}, '"window_2" in "places" cannot be'),
                                            ({'view': {'shadows': 'false'}}, '"shadows" in "view" cannot be "false"'), ({'keys': None}, '"keys" must be a group'),
                                            ({'keys': {'next': 'pad_6', 'player_6': 'pad_6'}}, 'the key "pad_6" is there twice: for "next" and "player_6"')])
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


def test_a_hud_that_does_not_fit_leaves_the_second_folder_as_it_was(small, monkeypatch):
    game, folder, update = small
    update()
    before = contents(folder)
    (game / 'citadel/pak01_dir.vpk').write_text('newer version')

    def refuse(*_):
        raise ValueError('the stock HUD layout has no ModsContainer panel')
    monkeypatch.setattr(play.build, 'build', refuse)
    with pytest.raises(play.Problem, match='nothing was changed .*no ModsContainer panel'):
        update()
    assert contents(folder) == before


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


def test_remove_also_deletes_the_folder_for_lobbies(small, monkeypatch, capsys):
    game, folder, update = small
    monkeypatch.setattr(play, 'settings_file', folder.parent / 's.json')
    play.settings_file.write_text(json.dumps({'folder': str(folder)}))
    monkeypatch.setattr(play, 'find_game', lambda settings: game)
    lobby = folder.with_name(folder.name + '-lobby')
    (lobby / 'citadel').mkdir(parents=True)
    (lobby / 'multiwatch.json').write_text('{"made by": "Multiwatch"}')
    (lobby / 'holiday.jpg').write_text('x')
    with pytest.raises(play.Problem, match='Nothing was deleted'):
        play.main(['remove'])
    assert lobby.exists()
    (lobby / 'holiday.jpg').unlink()
    play.main(['remove'])
    assert not lobby.exists() and (game / 'bin/win64/deadlock.exe').exists()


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


@pytest.fixture
def start(small, tmp_path, monkeypatch):
    """play.py with Steam and the game replaced: what it starts, in which order"""
    game, folder, _ = small
    world = types.SimpleNamespace(done=[], steam=False, sign_in=3, code=None, settings={'folder': str(folder)})

    def pause(seconds):
        world.sign_in -= world.steam

    class Game:
        pid = 4711

        def __init__(self, command, env, **_):
            world.done.append('game')
            world.command, world.env = command, env

        def wait(self, seconds):
            if world.code is None:
                raise subprocess.TimeoutExpired('deadlock', seconds)
            return world.code

    def run(*args):
        play.settings_file.write_text(json.dumps(world.settings))
        play.main(list(args))
    world.run = run
    monkeypatch.setattr(play, 'settings_file', tmp_path / 's.json')
    monkeypatch.setattr(play, 'find_game', lambda settings: game)
    monkeypatch.setattr(play, 'running', lambda program: program == 'steam.exe' and world.steam)
    monkeypatch.setattr(play, 'steam', lambda key, name: {'SteamExe': 'C:/Steam/steam.exe', 'ActiveUser': int(world.sign_in <= 0)}[name])
    monkeypatch.setattr(play, 'user_settings', lambda folder: folder / 'settings')
    monkeypatch.setattr(play, 'start_dock', lambda settings, pid, *options: world.done.append(f'dock {pid}'))
    monkeypatch.setattr(play.time, 'sleep', pause)
    monkeypatch.setattr(play.os, 'startfile', lambda program, arguments: (world.done.append(f'{program} {arguments}'), setattr(world, 'steam', True)))
    monkeypatch.setattr(play.subprocess, 'Popen', Game)
    return world


def test_steam_is_started_before_the_game(start):
    start.run()
    assert start.done == ['C:/Steam/steam.exe -silent', 'game', 'dock 4711'] and start.sign_in <= 0


def test_a_running_steam_is_not_started_again(start):
    start.steam, start.sign_in = True, 0
    start.run()
    assert start.done == ['game', 'dock 4711']


def test_the_game_is_marked_as_changed_and_opens_no_console_to_the_network(start):
    start.run()
    assert {'-insecure', '-novconsole'} <= set(start.command)


def test_nothing_starts_until_somebody_is_signed_in_to_steam(start):
    start.sign_in = 10 ** 6
    with pytest.raises(play.Problem, match='not signed in'):
        start.run()
    assert start.done == ['C:/Steam/steam.exe -silent']


@pytest.mark.parametrize('key, said', [('o', 'Press O to'), ('f3', 'Press F3 to'), ('pad_1', 'Press PAD 1 to'), ('', 'opens by itself.')])
def test_the_start_says_what_to_do_next(start, capsys, key, said):
    start.settings['keys'] = {'options': key}
    start.run()
    text = capsys.readouterr().out
    assert 'Multiwatch Match.bat' in text and 'Multiwatch Lobby.bat' in text
    assert 'Profile > Match History > Replay > Watch Replay' in text and said in text and ('Press' in text) == bool(key)


def test_a_start_with_a_replay_needs_no_way_to_one(start, tmp_path, capsys):
    (tmp_path / 'mine.dem').write_bytes(b'replay')
    start.run(str(tmp_path / 'mine.dem'))
    assert '+playdemo' in start.command and 'with your replay' in (text := capsys.readouterr().out) and 'Match History' not in text


def test_a_game_that_closes_by_itself_is_told(start):
    start.code = 0
    start.run()
    start.code = 0xc0000005
    with pytest.raises(play.Problem, match='closed by itself .code 0xc0000005'):
        start.run()


def test_the_second_folder_can_be_removed_when_deadlock_is_gone(start, small, monkeypatch):
    def gone(settings):
        raise play.Problem('Deadlock was not found.')
    folder = small[1]
    start.run('update')
    assert folder.exists()
    monkeypatch.setattr(play, 'find_game', gone)
    start.run('remove')
    assert not folder.exists()


@pytest.fixture
def batch(tmp_path):
    """Multiwatch.bat in a folder of its own, with a stand-in for play.py that writes down its arguments"""
    folder = tmp_path / 'multi watch (1) & more'
    folder.mkdir()
    shutil.copy(ROOT / 'Multiwatch.bat', folder)
    (folder / 'play.py').write_text('import pathlib, sys\npathlib.Path(__file__).with_name("said.txt").write_text("|".join(sys.argv[1:]))')
    (tmp_path / 'explorer.bat').write_text(f'@echo %1>"{tmp_path / "page.txt"}"')

    def run(path, *args):
        env = {name: os.environ[name] for name in ('SystemRoot', 'ComSpec', 'PATHEXT', 'TEMP')}
        return subprocess.run([str(folder / 'Multiwatch.bat'), *args], env={**env, 'PATH': str(path)}, cwd=tmp_path, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    return folder, run


def test_the_batch_file_passes_everything_on(batch):
    folder, run = batch
    assert run(pathlib.Path(sys.executable).parent, 'my replay (2).dem').returncode == 0
    assert (folder / 'said.txt').read_text() == 'my replay (2).dem'


def test_the_batch_file_explains_a_missing_python(batch, tmp_path):
    folder, run = batch
    assert 'needs Python 3.10 or newer' in run(tmp_path).stdout
    assert (tmp_path / 'page.txt').read_text().strip() == '"https://www.python.org/downloads/"' and not (folder / 'said.txt').exists()


def test_the_batch_file_explains_a_zip_that_is_not_unpacked(batch):
    folder, run = batch
    (folder / 'play.py').unlink()                                               # Windows takes only the file that was clicked out of a ZIP
    done = run(pathlib.Path(sys.executable).parent)
    assert done.returncode == 1 and 'Unpack the whole ZIP file' in done.stdout


def test_settings_from_any_editor(game, tmp_path, monkeypatch):
    file = tmp_path / 's.json'
    file.write_bytes('\ufeff{"folder": "D:/Игры/Á"}'.encode('utf-8'))          # a byte order mark, and letters the Windows code page does not have
    monkeypatch.setattr(play, 'settings_file', file)
    monkeypatch.setattr(play, 'running', lambda program: False)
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


@pytest.fixture
def program():
    """something that runs for a while in place of the game, and a free port"""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    yield p, port
    p.kill()
    p.wait()


def test_dock_runs_as_long_as_the_game(program, capsys):
    game, port = program
    play.start_dock({'dock': {'port': port}}, game.pid, '--memory', f'Local\\MultiwatchTest{port}')
    assert f'http://127.0.0.1:{port}/' in capsys.readouterr().out
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/state', timeout=5) as answer:
        assert json.load(answer) == {'live': False, 'state': None}
    game.kill()
    end = time.monotonic() + 5
    with pytest.raises(OSError):
        while time.monotonic() < end:
            urllib.request.urlopen(f'http://127.0.0.1:{port}/state', timeout=5).close()


def test_password_of_the_dock_is_not_in_the_command_line(program, capsys, monkeypatch):
    """which every program on the computer can read"""
    game, port = program
    calls, real = [], subprocess.Popen
    monkeypatch.setattr(subprocess, 'Popen', lambda command, **more: calls.append((command, more['env'])) or real(command, **{**more, 'env': None}))
    play.start_dock({'dock': {'port': port, 'password': 'sesame'}}, game.pid, '--memory', f'Local\\MultiwatchTest{port}')
    (command, environment), = calls
    assert 'sesame' not in ' '.join(command) and environment['MULTIWATCH_DOCK_PASSWORD'] == 'sesame'


def test_dock_when_its_port_is_taken(program, capsys):
    game, port = program
    with socket.socket() as s:
        s.bind(('127.0.0.1', port))
        s.listen()
        play.start_dock({'dock': {'port': port}}, game.pid, '--memory', f'Local\\MultiwatchTest{port}')
    assert f'another program uses port {port}' in capsys.readouterr().out


def test_no_dock(program, capsys):
    game, port = program
    play.start_dock({'dock': {'on': False, 'port': port}}, game.pid)
    assert capsys.readouterr().out == ''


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


def test_starts_with_every_command_line(native):
    r = subprocess.run([native], capture_output=True, text=True)
    assert (r.returncode, r.stdout.strip()) == (0, 'goes on')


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


def test_parts_updated_for_every_picture_see_the_player_of_their_window(native):
    """crosshair, stamina, effects: a panel in a window with player 4, one of the game's own, then 9, a number nobody has, a closed window"""
    assert subprocess.run([native, 'pictures'], capture_output=True, text=True).stdout.split() == \
        ['clear', 'small0:4', '=7', 'own0:0', '=7', 'clear', 'small0:9', '=7', '=0', '=0', '0',
         'clear', 'small0:4', 'own0:0', 'own1:0', '3x5-0:0', 'small0:4', '0']      # the ones outside of the window stay with the main view, even in the middle of it


def test_window_collects_the_damage_numbers_of_its_own_player(native):
    """player 4, 4 again, 9, closed, 9: old numbers go when the player changes or the window opens again, not when the main view changes"""
    assert subprocess.run([native, 'numbers'], capture_output=True, text=True).stdout.split() == \
        ['clear', 'a1:4', 'b1:0', 'c2:4', 't3:4', 'l4:4', 'main-clear', 'main-souls', 'clear', 'd0:9', 'f0:0', 'clear', 'g1:9', '0']


def test_window_draws_the_health_bar_of_its_own_player(native):
    """player 4 (the bar in the main HUD: whoever is watched there), 9, closed: no player at all must not leave the bar without its parts"""
    said = subprocess.run([native, 'placing'], capture_output=True, text=True).stdout.split()
    assert [word for word in said if word != 'clear'] == ['3x5-0:4', '3x5-0:0', '3x5-0:9', '3x5-plain']


@pytest.mark.parametrize('speed, fps', [(90, 100), (90, 60), (-200, 144)])
def test_camera_turns_evenly(native, speed, fps):
    mean, worst = map(float, subprocess.run([native, 'smooth', str(speed), str(fps)], capture_output=True, text=True).stdout.split())
    assert abs(mean - speed) < 2 and worst < abs(speed) / 2


def test_two_windows_have_their_own_damage_numbers(native):
    """two windows and the main view: every message goes to the windows that show its player"""
    said = subprocess.run([native, 'two'], capture_output=True, text=True).stdout.split()
    assert [word for word in said if word != 'clear'] == ['a1:4', 'b1:9', 'c1:0', 'd1:9', 'e1:4', 'g1:4']


@pytest.mark.parametrize('width, height, upscaling, shape, picture', [
    (0, 0, 0, 2.3, '0,0 2560x1440 scaled 1280x720 shape 2.3000 fov 119.80, window 90.00 left -1 top 1 right 1 bottom -1'),        # no split screen: all as the game has it
    (120, 240, 0, 2.3, '0,0 1280x1440 scaled 640x720 shape 0.8889 fov 91.45, window 91.45 left -1 top 1 right 0 bottom -1'),
    (120, 240, 1, 2.3, '0,0 1280x1440 scaled 1280x1440 shape 0.8889 fov 91.45, window 91.45 left -1 top 1 right 0 bottom -1'),    # FSR 1 enlarges the picture later
    (80, 120, 1, 2.3, '0,0 853x720 scaled 853x720 shape 1.1847 fov 103.68, window 103.68 left -1 top 1 right -0.333333 bottom 0'),
    (160, 160, 0, 2.3, '0,0 1706x960 scaled 853x480 shape 1.7771 fov 119.80, window 119.80 left -1 top 1 right 0.333333 bottom -0.333333'),
    (0, 0, 0, 0, '0,0 2560x1440 scaled 1280x720 shape 1.7778 fov 106.26, window 90.00 left -1 top 1 right 1 bottom -1'),        # the game as it comes
    (120, 240, 0, 0, '0,0 1280x1440 scaled 640x720 shape 0.8889 fov 76.82, window 76.82 left -1 top 1 right 0 bottom -1'),
    (80, 120, 0, 0, '0,0 853x720 scaled 426x360 shape 1.1847 fov 89.06, window 89.06 left -1 top 1 right -0.333333 bottom 0'),
    (160, 160, 0, 0, '0,0 1706x960 scaled 853x480 shape 1.7771 fov 106.26, window 106.26 left -1 top 1 right 0.333333 bottom -0.333333')])
def test_main_picture_in_a_part_of_the_screen(native, width, height, upscaling, shape, picture):
    """width and height in 1/240 of a 2560x1440 screen; shape: r_aspectratio, 2.3 in many gameinfo.gi files, 0 = the game goes by the size of the picture. The main
    picture and another player's in a part of the same size have the same field of view; one with the shape of the screen shows as much as the whole screen would"""
    assert subprocess.run([native, 'pane', str(width), str(height), str(upscaling), str(shape)], capture_output=True, text=True).stdout.splitlines()[0] == picture


@pytest.mark.parametrize('width, height, upscaling, size', [(0, 0, 0, '1000x500'), (120, 240, 0, '500x500'), (160, 240, 0, '666.667x500'), (80, 120, 0, '333.333x250'),
    (0, 0, 1, '1000x500'), (120, 240, 1, '1000x1000'), (80, 120, 2, '333.333x250')])
def test_main_picture_looks_up_what_is_hidden_in_its_own_part(native, width, height, upscaling, size):
    """in the game's small copy of the depth picture, which is one of the whole screen; with another size floors and houses are missing. FSR 1 (upscaling 1)
    draws the main picture in full size in split screen, here twice as large as the game says"""
    assert subprocess.run([native, 'pane', str(width), str(height), str(upscaling), '0'], capture_output=True, text=True).stdout.splitlines()[1] == 'looks up ' + size


@pytest.mark.parametrize('fps', [50, 143])
def test_time_of_a_frame(native, fps):
    said = int(subprocess.run([native, 'time', str(fps)], capture_output=True, text=True).stdout)
    assert abs(said - 1e6 / fps) < 20


def test_time_of_a_frame_of_a_view(native):
    """counted by itself, and nothing for a view that is not drawn"""
    out = steps(native, '1:mw_want=4', 'run 200 100', '?1:mw_time', '?r:mw_time', '1:drawn=0', 'run 200 100', '?1:mw_time', '?r:mw_time')
    assert [round(int(t), -2) for t in out] == [10000, 10000, 0, 10000]


def steps(native, *step):
    """plays the steps with the made-up game of native_test.c (player 4 at 100 200 50, looks along x) and returns what they print"""
    r = subprocess.run([native, 'steps', *step], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-300:]
    return r.stdout.splitlines()


def eye(line):
    return [float(v) for v in line.split()]


def test_the_game_colours_no_view_for_what_happens_to_the_player_in_the_main_view(native):
    """its grey for a dead player (killed, black, in a hotel, blinded, in darkness) lies over all pictures at once. The sixth, for the start of a match, is everybody's"""
    assert steps(native, 'effects', '1:mw_want=4', 'effects', '1:mw_want=0', 'effects', '1:mw_free=1', 'effects') == \
        ['1 1 1 1 1 1', '0 0 0 0 0 1', '1 1 1 1 1 1', '0 0 0 0 0 1']


def test_where_the_cameras_are(native):
    follows, main = steps(native, '1:mw_want=4', 'run 4 100', '?1:mw_eye', '?0:mw_eye')
    assert (follows, main) == ('-35 166 136 0 0', '1000 2000 300 10 -90')


def test_spectator_slot_from_native_to_live_hud_and_back(native, ui):
    """Pass the C test game's seat and roster to the HUD, then have its real camera code follow the selected hero."""
    blocked, spectator, roster, playing = map(int, steps(native, 'seat 0', 'run 2 100', '?r:mw_blocked',
        'seat 1', 'run 2 100', '?r:mw_blocked', '?r:mw_players', 'seat 2', 'run 2 100', '?r:mw_blocked'))
    before, during, after = ui(f"""hud.AddClass('joined_team');
        Object.assign(root.attributes, {{ mw_players: {roster}, mw_main: 4 }});
        for (const blocked of [{blocked}, {spectator}, {playing}]) {{
            root.attributes.mw_blocked = blocked; wait(.3); out.push(players());
        }}""", before=LOBBY)
    assert (before, during, after) == ([], [9], [])
    result = steps(native, f'1:mw_want={during[0]}', 'seat 0', 'run 2 100', 'camera 1', 'seat 1', 'run 4 100',
                   'camera 1', 'seat 2', 'run 2 100', 'camera 1')
    assert result == ['nothing', '4865.00 -34.00 86.00 0.00 0.00', 'nothing']


def test_free_camera_starts_where_the_view_was(native):
    assert steps(native, '1:mw_want=4', 'run 4 100', '1:mw_free=1', 'run 4 100', '?1:mw_eye', '1:mw_want=0', 'run 4 100', 'camera 1') == ['-35 166 136 0 0', '-35.00 166.00 136.00 0.00 0.00']


def test_free_camera_of_a_new_view_starts_with_the_main_picture(native):
    assert steps(native, '1:mw_free=1', 'run 4 100', '?1:mw_eye') == ['1000 2000 300 10 -90']


def test_free_camera_goes_where_a_setup_wants_it(native):
    there, empty = steps(native, '1:mw_free=1', '1:mw_goto=1.5 -20 300.25 10 -90', 'run 4 100', '?1:mw_eye', '?1:mw_goto')
    assert (there, empty) == ('1.5 -20 300.25 10 -90', '')


@pytest.mark.parametrize('place', ['1 2 3 4', '1 2 x 4 5', '1 2 3 4 5e9', 'a', '12345678 0 0 0 0', '1,2,3,4,5'])
def test_places_that_make_no_sense(native, place):
    assert steps(native, '1:mw_free=1', 'run 4 100', '1:mw_goto=' + place, 'run 4 100', '?1:mw_eye', '?1:mw_goto') == ['1000 2000 300 10 -90', '']


def test_free_camera_stays_on_the_map(native):
    assert steps(native, '1:mw_free=1', '1:mw_goto=99999 -99999 0 120 270', 'run 4 100', '?1:mw_eye') == ['16000 -16000 0 89 -90']


@pytest.mark.parametrize('key, axis, sign', [(26, 0, 1), (22, 0, -1), (4, 1, 1), (7, 1, -1), (225, 2, 1), (229, 2, 1), (224, 2, -1), (228, 2, -1)],
                         ids=['w', 's', 'a', 'd', 'shift', 'right shift', 'ctrl', 'right ctrl'])
def test_keys_steer_a_free_camera(native, key, axis, sign):
    """the keys of the game's own free camera, at the speed that is set there (here 1200 units per second)"""
    out = steps(native, '1:mw_free=2', '1:mw_goto=0 0 0 0 0', 'run 4 100', f'key {key}', 'run 100 100', f'key {key}', 'run 100 100', '?1:mw_eye', 'run 100 100', '?1:mw_eye')
    there = eye(out[0])
    assert 1100 < there[axis] * sign < 1250 and [v for i, v in enumerate(there) if i != axis] == [0] * 4
    assert abs(eye(out[1])[axis] - there[axis]) < 1                             # it has come to rest


def test_free_camera_keeps_its_height_when_it_looks_down(native):
    x, y, z, _, _ = eye(steps(native, '1:mw_free=2', '1:mw_goto=0 0 0 30 90', 'run 4 100', 'key 26', 'run 100 100', '?1:mw_eye')[0])
    assert abs(x) < 1 and y > 900 and z == 0


@pytest.mark.parametrize('keys', [('key 26', 'key 7'), ('key 26', 'key 225'), ('key 26', 'key 7', 'key 224')], ids=['ahead, right', 'ahead, up', 'ahead, right, down'])
def test_free_camera_is_no_faster_in_several_directions(native, keys):
    one, several = (sum(way ** 2 for way in eye(steps(native, *FILM, *pressed, 'run 100 100', '?1:mw_eye')[0])[:3]) ** .5 for pressed in (keys[:1], keys))
    assert abs(several / one - 1) < 0.01


def test_free_camera_is_as_fast_at_every_frame_rate(native):
    slow, fast = (eye(steps(native, '1:mw_free=2', '1:mw_goto=0 0 0 0 0', 'run 4 60', 'key 26', f'run {fps} {fps}', 'key 26', f'run {fps} {fps}', '?1:mw_eye')[0])[0] for fps in (30, 180))
    assert abs(fast / slow - 1) < 0.05


def test_mouse_turns_a_free_camera_as_in_the_game(native):
    """a step of the mouse: 2 (sensitivity) * 0.05 (m_yaw) * 1.25 (zoom_sensitivity_ratio) * 90 (citadel_camera_hero_fov) / 75 * 2 degrees, to the right and up"""
    assert steps(native, '1:mw_free=2', '1:mw_goto=0 0 0 0 0', 'run 4 100', 'mouse 100 -50 0', 'run 2 100', '?1:mw_eye') == ['0 0 0 -15 -30']


@pytest.mark.parametrize('settings, pitch', [((4,), 15), ((5,), 15), ((4, 5), -15)], ids=['mouse_inverty', 'citadel_camera_pitch_inverted', 'both'])
def test_mouse_that_is_inverted_in_the_game_is_inverted_here(native, settings, pitch):
    assert steps(native, *FILM, *(f'inverted {n}' for n in settings), 'mouse 0 -50 0', 'run 2 100', '?1:mw_eye') == [f'0 0 0 {pitch} 0']


def test_mouse_pointer_that_comes_and_goes_does_not_turn_a_free_camera(native):
    """the game puts it into the middle of its window, which looks like a move of the mouse"""
    out = steps(native, *FILM, 'captured 0', 'mouse 300 200 0', 'run 2 100', '?1:mw_eye', 'captured 1', 'mouse 300 200 0', 'run 2 100', '?1:mw_eye', 'mouse 10 0 0', 'run 2 100', '?1:mw_eye')
    assert out == ['0 0 0 0 0', '0 0 0 0 0', '0 0 0 0 -3']


def test_mouse_of_another_program_does_not_turn_a_free_camera(native):
    assert steps(native, *FILM, 'focused 0', 'mouse 100 0 0', 'run 2 100', '?1:mw_eye') == ['0 0 0 0 0']


def test_what_somebody_types_does_not_move_a_free_camera(native):
    out = steps(native, *FILM, 'typing 1', 'run 2 100', f'{PRESS} 26 0', 'key 26', 'run 10 100', '?1:mw_eye', 'key 26', 'typing 0', 'run 2 100', f'{PRESS} 26 0', 'key 26', 'run 10 100', '?1:mw_eye')
    assert out[:3] == ['1', '0 0 0 0 0', '0'] and out[3] != '0 0 0 0 0'


def test_mouse_pointer_needs_the_right_button_to_turn_the_camera(native):
    out = steps(native, '1:mw_free=3', '1:mw_goto=0 0 0 0 0', 'run 4 100', 'mouse 100 0 0', 'run 2 100', '?1:mw_eye', 'mouse 100 0 1', 'run 2 100', '?1:mw_eye', 'mouse 100 0 4', 'run 2 100', '?1:mw_eye')
    assert out == ['0 0 0 0 0', '0 0 0 0 0', '0 0 0 0 -30']


def test_mouse_moves_from_before_do_not_turn_a_free_camera(native):
    assert steps(native, '1:mw_free=1', '1:mw_goto=0 0 0 0 0', 'run 4 100', 'mouse 500 500 0', 'run 50 100', '1:mw_free=2', 'run 10 100', '?1:mw_eye') == ['0 0 0 0 0']


def test_a_camera_that_stands_still_ignores_the_keys(native):
    assert steps(native, '1:mw_free=1', '1:mw_goto=0 0 0 0 0', 'run 4 100', 'key 26', 'mouse 100 0 4', 'run 50 100', '?1:mw_eye') == ['0 0 0 0 0']


MAIN, WINDOW = '1000.00 2000.00 300.00 10.00 -90.00 7', '-35.00 166.00 136.00 0.00 0.00 3'


@pytest.mark.parametrize('chosen, ears', [(0, MAIN), (1, WINDOW), (5, MAIN), (9, MAIN), (-1, MAIN)])
def test_place_the_sound_is_heard_from(native, chosen, ears):
    """5: a window that shows nothing"""
    assert steps(native, '1:mw_want=4', f'r:mw_sound={chosen}', 'run 8 100', 'ears') == [ears]


def test_nobodys_ears_at_a_free_camera(native):
    """the last number says whose own shots and steps are heard as the player hears them"""
    assert [t.split()[-1] for t in steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'ears', '1:mw_free=2', 'run 2 100', 'ears', '1:mw_free=0', '1:mw_want=9', 'run 2 100', 'ears')] == ['3', '-1', '8']


def test_purchases_are_announced_for_the_player_of_every_view(native):
    """with the sound only for the view that is heard, and for nobody who has no view"""
    assert steps(native, '1:mw_want=4', 'run 8 100', 'buys 0', 'buys 4', 'buys 9', 'r:mw_sound=1', 'run 2 100', 'buys 0', 'buys 4') == ['loud .', 'silent .', '.', 'silent .', 'loud .']
    assert steps(native, '1:mw_want=4', 'run 8 100', '1:mw_free=2', 'run 2 100', 'buys 4', '1:mw_free=0', '1:drawn=0', 'run 30 100', 'buys 4', 'menu', 'run 2 100', 'buys 0') == ['.', '.', 'loud .']


BOTH_DEAD = '1:mw_want=4', '4 dies', '9 dies', '9 gets 7', 'run 8 100'       # view 1 shows player 4, nobody watches player 9


def test_a_dead_players_purchase_is_announced_only_for_that_player(native):
    """the game does not name a dead buyer and takes every dead player for it: the one who has the item since the last picture is the buyer"""
    assert steps(native, *BOTH_DEAD, '4 gets 7', 'nobody buys 7', '9 gets 8', 'nobody buys 8') == ['silent .', '.']
    assert steps(native, *BOTH_DEAD, '9 gets 8', '4 gets 8', 'nobody buys 8', 'nobody buys 8') == ['silent .', '.']           # both in the same picture
    assert steps(native, *BOTH_DEAD, '4 gets 7', 'run 2 100', '9 loses 7', 'nobody sells 7', '4 loses 7', 'nobody sells 7') == ['.', 'silent .']
    assert steps(native, *BOTH_DEAD, 'nobody buys 7', '4 gets 8', 'run 2 100', 'nobody buys 8') == ['.', '.']                 # nobody has it since then


def test_a_dead_players_purchase_reaches_the_main_view_only_with_that_player_in_it(native):
    assert steps(native, *BOTH_DEAD[1:], 'main 4', '4 gets 8', 'nobody buys 8', '9 gets 5', 'nobody buys 5') == ['loud .', '.']


def test_hits_are_heard_of_the_player_whose_view_it_is(native):
    game = 'as the game does it'
    assert steps(native, '1:mw_want=4', 'run 8 100', 'hits', 'r:mw_sound=1', 'run 2 100', 'hits', '1:mw_free=2', 'run 2 100', 'hits', '1:mw_free=0', '1:mw_want=9', 'run 2 100', 'hits',
                 'r:mw_sound=5', 'run 2 100', 'hits', 'r:mw_sound=1', 'run 2 100', 'hits', '1:drawn=0', 'run 30 100', 'hits') == [game, '3', '-1', '8', game, '8', game]


def test_sound_goes_back_when_its_view_is_gone(native):
    assert steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'ears', '1:drawn=0', 'run 30 100', 'ears') == [WINDOW, MAIN]
    assert steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'menu', 'run 2 100', 'ears') == [MAIN]


@pytest.mark.parametrize('seat', [-1, 0, 2, 3], ids=['no player', 'no team yet', 'team 1', 'team 2'])
def test_nothing_of_it_without_a_spectators_seat(native, seat):
    out = steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', '?r:mw_blocked', f'seat {seat}', 'run 2 100', '?r:mw_blocked', 'ears', '1:mw_free=2', '5:mw_free=2', 'run 2 100',
                'camera 1', 'camera 5', '?1:mw_eye', 'seat 1', 'run 2 100', '?r:mw_blocked')
    assert out == ['0', '1', MAIN, 'nothing', 'nothing', '-35 166 136 0 0', '0']


def test_order_of_the_dock(native):
    """its number and text go to the script; it is taken when the script says so"""
    out = steps(native, 'server 8790 0', 'run 2 100', '?r:mw_docked', 'order 42 setup 2', 'run 2 100', '?r:mw_order', '?r:mw_order_n', 'memory', 'r:mw_order_done=42', 'run 2 100', 'memory')
    assert out == ['8790', 'setup 2', '42', '1 3144574d 2 0 0 ', '1 3144574d 3 42 0 ']


def test_order_from_before_the_match_is_not_carried_out(native):
    out = steps(native, 'order 41 setup 1', 'run 2 100', '?r:mw_order_n', 'menu', 'run 2 100', 'order 42 split', 'menu', 'run 2 100', '?r:mw_order_n', 'order 43 hud', 'run 2 100', '?r:mw_order_n', '?r:mw_order')
    assert out == ['', '', '43', 'hud']


def test_answers_to_orders(native):
    """carried out; makes no sense to the script; from before the match"""
    out = steps(native, 'run 2 100', 'order 7 add', 'run 2 100', 'order', 'r:mw_order_done=7', 'run 2 100', 'order', 'order 8 setup 99', 'run 2 100', 'r:mw_order_refused=8', 'r:mw_order_done=8', 'run 2 100', 'order',
                'menu', 'run 2 100', 'order 9 add', 'menu', 'run 2 100', 'order')
    assert out == ['claimed 7 taken 0 refused 0', 'claimed 7 taken 7 refused 0', 'claimed 8 taken 8 refused 8', 'claimed 8 taken 9 refused 9']


def test_order_that_nobody_waits_for_any_longer(native):
    """must not happen late; what the script has already got is finished"""
    out = steps(native, 'run 2 100', 'order 7 add', 'give up 7', 'run 2 100', '?r:mw_order_n', 'order', 'order 8 hud', 'run 2 100', 'give up 8', 'run 2 100', 'order', 'r:mw_order_done=8', 'run 2 100', '?r:mw_order', 'order')
    assert out == ['', 'claimed 7 taken 7 refused 7', 'claimed 8 taken 7 refused 7', 'hud', 'claimed 8 taken 8 refused 7']


def test_only_plain_words_come_in(native):
    assert steps(native, 'run 2 100', 'order 1 sound 1;quit', 'run 2 100', '?r:mw_order') == ['sound 1']
    assert steps(native, 'run 2 100', 'order 1 ' + 'a' * 300, 'run 2 100', '?r:mw_order') == ['a' * 255]


def test_the_longest_name_of_a_team_comes_in(native):
    order = 'team 1 ' + '\U0001F400'.encode().hex() * 24
    assert steps(native, 'run 2 100', f'order 1 {order}', 'run 2 100', '?r:mw_order') == [order]


def test_state_for_the_dock(native):
    """written once for every change; states is even when it is complete"""
    out = steps(native, 'run 2 100', 'r:mw_state={"a":1}', 'r:mw_states=1', 'run 2 100', 'memory', 'run 20 100', 'memory', 'r:mw_state={}', 'r:mw_states=2', 'run 2 100', 'memory', 'server 8790 1', 'run 2 100', '?r:mw_docked')
    assert out == ['1 3144574d 2 0 2 {"a":1}', '1 3144574d 12 0 2 {"a":1}', '1 3144574d 13 0 4 {}', str(8790 + 65536)]


FILM = '1:mw_free=2', '1:mw_goto=0 0 0 0 0', 'run 4 100'
PRESS, RELEASE, MOVE, CLICK, UNCLICK = 'sdl 300', 'sdl 301', 'sdl 400 0 0', 'sdl 401 1 0', 'sdl 402 1 0'


@pytest.mark.parametrize('key', [4, 7, 22, 26, 44, 224, 225, 228, 229])     # A D S W, Space, Ctrl and Shift on both sides
def test_steering_keys_are_kept_from_the_game(native, key):
    assert steps(native, *FILM, f'{PRESS} {key} 0', f'{PRESS} {key} 1', f'{RELEASE} {key} 0') == ['0', '0', '0']


@pytest.mark.parametrize('key', [8, 9, 20, 40, 41, 62, 300])     # E F Q, Enter, Esc, F5 and one beyond the usual ones
def test_other_keys_still_reach_the_game_while_steering(native, key):
    assert steps(native, *FILM, f'{PRESS} {key} 0', f'{RELEASE} {key} 0') == ['1', '1']


@pytest.mark.parametrize('free', [0, 1])
def test_game_has_all_keys_and_the_mouse_without_steering(native, free):
    assert steps(native, *FILM, f'1:mw_free={free}', 'run 4 100', f'{PRESS} 26 0', f'{RELEASE} 26 0', MOVE, CLICK, UNCLICK, 'wheel 1') == ['1'] * 6


def test_mouse_is_kept_from_the_game_while_it_steers(native):
    assert steps(native, *FILM, MOVE, CLICK, UNCLICK, 'wheel 1') == ['0'] * 4


def test_mouse_belongs_to_the_pointer_while_that_is_shown(native):
    assert steps(native, *FILM, '1:mw_free=3', 'run 4 100', MOVE, CLICK, UNCLICK, 'wheel 1', f'{PRESS} 26 0') == ['1', '1', '1', '1', '0']


def test_right_button_that_looks_around_beside_a_pointer_is_kept_from_the_game(native):
    """the main view would change its player, and the window would open the options"""
    assert steps(native, *FILM, '1:mw_free=3', 'run 4 100', 'sdl 401 3 0', 'sdl 402 3 0') == ['0', '0']


def test_space_goes_on_to_the_next_player(native):
    assert steps(native, *FILM, f'{PRESS} 44 0', 'run 2 100', '?r:mw_request') == ['0', '3']


@pytest.mark.parametrize('before', [('1:mw_free=0', 'run 4 100', f'{PRESS} 44 0'), ('r:mw_request=7', f'{PRESS} 44 1'), ('r:mw_request=7', f'{PRESS} 44 0')], ids=['not steered', 'repeated', 'another request waits'])
def test_space_changes_no_other_request(native, before):
    waiting = '7' if before[0] == 'r:mw_request=7' else ''
    assert steps(native, *FILM, *before, 'run 2 100', '?r:mw_request')[-1] == waiting


def test_key_held_since_before_steering_stays_with_the_game(native):
    """the game saw it go down, so it must see it go up"""
    assert steps(native, *FILM, '1:mw_free=0', 'run 4 100', f'{PRESS} 26 0', '1:mw_free=2', 'run 4 100', f'{PRESS} 26 1', f'{RELEASE} 26 0', f'{PRESS} 26 0') == ['1', '1', '1', '0']


def test_key_held_beyond_steering_never_reaches_the_game(native):
    assert steps(native, *FILM, f'{PRESS} 26 0', CLICK, '1:mw_free=0', 'run 4 100', f'{PRESS} 26 1', f'{RELEASE} 26 0', UNCLICK, f'{PRESS} 26 0') == ['0', '0', '0', '0', '0', '1']


def test_somebody_elses_filter_is_asked_as_well(native):
    assert steps(native, 'filter', *FILM, 'sdl 999 0 0', 'sdl 998 0 0', f'{PRESS} 26 0') == ['0', '1', '0']


@pytest.mark.parametrize('before, left', [([], 'none'), (['filter'], 'other')])
def test_filter_goes_with_the_code(native, before, left):
    assert steps(native, *before, *FILM, 'unload') == ['goes on', left]


def test_filter_that_came_after_ours_stays(native):
    assert steps(native, *FILM, 'filter', 'unload') == ['goes on', 'other']


def test_wheel_changes_the_speed(native):
    """five steps up and five down give the old speed again"""
    slow, normal, fast, same = (eye(steps(native, *FILM, *turns, 'key 26', 'run 100 100', '?1:mw_eye')[-1])[0]
                                for turns in (['wheel -1'] * 5, [], ['wheel 1'] * 5, ['wheel 1'] * 5 + ['wheel -1'] * 5))
    assert (slow / normal, fast / normal, same / normal) == pytest.approx((1 / 3.05, 3.05, 1), rel=.02)
