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
    """three calls in the game's own drawing of the main view go to the C code, which calls what stood there before"""
    before, after = client.before, client.after
    sym, site = client.sym, client.site
    for place in 'viewport', 'widen', 'matrices':
        assert before.mem[site[place]] == after.mem[site[place]] == 0xE8, place
        assert before.target(site[place] + 1) == sym['game_' + place], place
        assert after.target(site[place] + 1) >= len(before.mem), place          # in the added section


@pytest.mark.parametrize('place', ['viewport', 'widen', 'matrices'])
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
    for name in b'MwBox', b'MwRoot', b'MwMonitor', b'MwFront', *(b'MwWindow%d' % n for n in range(6)):
        assert name in layout and name not in stock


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
    for name in 'mw_toggle', 'mw_next', 'mw_prev', 'mw_swap', 'mw_hud', 'mw_size', 'mw_split', 'mw_add', 'mw_select', 'mw_off', 'mw_options', 'mw_inset1', 'mw_inset24', 'mw_main24', 'mw_botmatch', 'mw_bots':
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
    line, chosen, again = options('''o.set('window', 'bar', 'never'); o.set('show', 'items', false); o.set('keys', 'size', 'g'); o.set('window', 'border', 1);
        const next = make(); next.load(o.line()); out = [JSON.parse(o.line()), o.chosen, next.chosen]''')
    assert line == {'window': {'bar': 'never'}, 'show': {'items': False}, 'keys': {'size': 'g'}}        # the border is as in settings.json
    assert again == chosen


def test_options_read_the_line_of_the_version_without_options(options):
    window = options("o.load('1 100 -20 800 0 1'); out = o.chosen.window")
    assert (window['x'], window['width'], window['hud'], window['open']) == (100, 800, False, True)
    assert window['y'] == build.CHOICES['window']['y']['default']               # -20 is not possible


SETTINGS = {group: value for group, value in build.choices({}).items() if group != 'styles'}           # the styles are not something to choose from game to game


@pytest.mark.parametrize('line', ['null', '7', '[]', '{"window": 5, "nonsense": {"x": 1}}', '{"window": {"border": 99, "x": "5", "bar": "top", "hud": 1, "corners": null}}',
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
    out = options("o.set('window', 'border', 7); o.set('window', 'corners', 9); o.reset([['window', 'border']]); out = o.chosen.window", {'window': {'border': 3}})
    assert (out['border'], out['corners']) == (3, 9)


def test_a_key_that_goes_back_to_the_settings_is_taken_from_what_has_it_now(options):
    keys = options("o.set('keys', 'next', 'pad_3'); o.reset([['keys', 'player_3']]); out = o.chosen.keys")
    assert (keys['next'], keys['player_3']) == ('', 'pad_3')


def test_settings_and_game_accept_the_same_values(options):
    values = [True, False, 0, 1, 8, 9, 24, 25, -1, 2.5, 640, 100, 20000, '', 'x', 'pad_0', 'space', 'team', '#FFEFD7', '#FFEFD740', '#FFF', 'red', 'always', None, [], {},
              '0 0 360', '10 20 1600', '0 0 359', '0 0 1601', '0 0 000', '0 0', '\u0661 0 480']
    in_game = options(f'''out = []; for (const group in o.rules) for (const name in o.rules[group]) for (const value of {json.dumps(values)}) {{
        const one = make(); one.chosen[group][name] = 'before'; one.load(JSON.stringify({{ [group]: {{ [name]: value }} }})); out.push(one.chosen[group][name] !== 'before'); }}''')
    assert in_game == [build.fits(rule, value) for rules in build.CHOICES.values() for rule in rules.values() for value in values]
    assert [value for value in values if build.fits(build.CHOICES['places']['window_2'], value)] == ['', '0 0 360', '10 20 1600']


def test_settings_file_lists_all_choices():
    settings, groups = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8')), {**build.CHOICES, **build.DOCK}
    assert {group: list(settings[group]) for group in groups} == {group: list(rules) for group, rules in groups.items()}
    assert build.choices(settings, groups) == build.choices({}, groups) and settings['setups'] == build.STANDARD


SETUP = {'name': 'Mid boss', 'key': 'f13', 'split': True, 'tiles': 'main', 'hud': False, 'sound': 1,
         'views': [{'player': 0, 'place': '', 'camera': ''}, {'player': 7, 'place': '', 'camera': '-120 3500 700.5 25 -90.25'}]}


SIMPLE = {name: False for name in ('level', 'souls', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts')}
STREAM = {'bar': 'inside', 'inside': 'name', 'border': 2, 'border_color': 'team', 'buttons': 'never', 'box': 'hidden', 'messages': 'none'}


def test_ready_made_looks(options):
    """everything that a look does not mention is as in settings.json; the one there at the start is Full"""
    names, first, simple, stream, full = options("""const look = () => ({ n: o.style(), ...JSON.parse(o.line()) }); out = [o.styles.map((s) => s.name), look()];
        for (const n of [1, 3, 2]) { o.useStyle(n); out.push(look()); }""")
    assert names == ['Simple', 'Full', 'Stream'] and first == full == {'n': 2}
    assert simple == {'n': 1, 'show': SIMPLE} and stream == {'n': 3, 'window': STREAM}


def test_a_look_made_by_hand_can_be_had_again(options):
    """also the next time, and after a change of another look; what is not part of a look stays"""
    out = options("""const now = () => [o.style(), o.hasOwn(), o.chosen.window.border, o.chosen.show.items, o.chosen.show.souls, o.chosen.window.width]; out = [now()];
        o.set('window', 'border', 3); o.set('show', 'items', false); o.set('window', 'width', 40); out.push(now()); o.useStyle(1); out.push(now()); o.useStyle(3); out.push(now());
        const next = make(); next.load(o.line()); next.useStyle(0); out.push([next.style(), next.chosen.window.border, next.chosen.show.items, next.chosen.show.souls]); next.useStyle(0); out.push(next.chosen.window.border);
        next.useStyle(2); next.set('show', 'souls', false); next.useStyle(0); out.push([next.chosen.window.border, next.chosen.show.souls])""")
    width = out[0][-1]
    assert out == [[2, False, 1, True, True, width], [0, True, 3, False, True, 40], [1, True, 1, False, False, 40], [3, True, 2, True, True, 40], [0, 3, False, True], 3, [1, False]]


@pytest.mark.parametrize('line, there', [('{"own": 5}', None), ('{"own": {"show": {"items": "no"}, "window": {"hud": false}, "keys": {"next": "y"}}}', {}), ('{"own": {"show": {"items": false, "souls": 1}}}', {'show': {'items': False}})])
def test_a_damaged_look_leaves_out_what_is_not_possible(options, line, there):
    assert options(f'o.load({json.dumps(line)}); out = [JSON.parse(o.line()).own || null, o.chosen.window.hud, o.chosen.keys.next]')[1:] == [True, build.choices({})['keys']['next']]
    assert options(f'o.load({json.dumps(line)}); out = JSON.parse(o.line()).own || null') == there


def test_a_look_counts_from_the_settings_file(options):
    """what the user has set there is the base of every look"""
    out = options("out = [o.style()]; o.useStyle(1); out.push(o.chosen.window.border, o.chosen.show.items); o.useStyle(2); out.push(o.style(), o.chosen.window.border, o.chosen.show.buffs)", {'window': {'border': 4}, 'show': {'buffs': False}})
    assert out == [2, 4, False, 2, 4, False]


def test_a_look_brings_the_picture_back(options):
    """without the small HUD, or in the clean picture, nothing of it would be seen"""
    assert options("o.set('window', 'hud', false); o.set('window', 'clean', true); o.useStyle(1); out = [o.chosen.window.hud, o.chosen.window.clean]") == [True, False]


@pytest.mark.parametrize('word, number', [('1', 1), ('stream', 3), ('full', 2), ('own', None), ('4', None), ('', None), ('0', None), ('constructor', None)])
def test_a_look_by_number_or_name(options, word, number):
    assert options(f'out = o.styleOf({json.dumps(word)}) ?? null') == number


@pytest.mark.parametrize('styles', [5, [5], [{}], [{'name': 'A', 'keys': {}}], [{'name': 'A', 'show': {'nonsense': True}}], [{'name': 'A', 'window': {'border': 99}}], [{'name': 'A', 'window': {'guide': True}}],
                                    [{'name': 'A', 'window': {'x': 5}}], [{'name': 'A'}] * 7])
def test_looks_that_are_not_possible(styles):
    with pytest.raises(ValueError):
        build.choices({'styles': styles})


def test_the_settings_file_has_the_ready_made_looks():
    given = json.loads((ROOT / 'settings.json').read_text(encoding='utf-8'))
    assert build.choices(given)['styles'] == build.choices({})['styles'] and given['window']['guide'] is True


def test_a_setup_is_kept_until_the_next_time(options):
    n, line, chosen, again = options(f'''const n = o.add({json.dumps(SETUP)}), next = make(); next.load(o.line()); out = [n, JSON.parse(o.line()), o.chosen, next.chosen]''')
    assert n == len(build.STANDARD) + 1 and chosen['setups'][-1] == SETUP and again == chosen
    assert line == {'setups': [*build.STANDARD, {**SETUP, 'views': [{}, {'player': 7, 'camera': '-120 3500 700.5 25 -90.25'}]}]}      # without what is not special
    assert options('out = o.line()') == '{}'


def test_a_key_is_for_a_setup_or_for_an_action(options):
    keys, setups, line = options("o.setKey(1, 'v'); o.setKey(2, 'f8'); o.setKey('hud', 'f9'); out = [o.chosen.keys, o.chosen.setups.map((s) => s.key), o.line()]")
    assert (keys['toggle'], keys['hud'], setups) == ('', 'f9', ['v', 'f8', '', '', 'f10', 'f11'])
    assert options(f'o.load({json.dumps(line)}); out = [o.chosen.keys, o.chosen.setups.map((s) => s.key)]') == [keys, setups]
    assert options("o.setKey('hud', 'f9'); o.resetSetups(); out = o.chosen.setups.map((s) => s.key)") == ['f5', 'f6', 'f8', '', 'f10', 'f11']


def test_setups_that_are_not_possible_are_left_out(options):
    given = [None, 5, {}, {'views': []}, {'views': [{}] * 7}, {'views': 'x'}, {'views': [{'player': 13, 'place': '1 2', 'camera': '1 2 3'}], 'name': 'a\nb', 'key': 'space', 'sound': 6}]
    assert options(f'o.load(JSON.stringify({{ setups: {json.dumps(given)} }})); out = o.chosen.setups') == build.setups([{'views': [{}]}])
    assert len(options(f'o.load(JSON.stringify({{ setups: Array(20).fill({{ views: [{{}}] }}) }})); out = o.chosen.setups')) == 12


def test_names_of_setups(options):
    assert options('''o.rename(1, '  Süd "1" <b>  '); o.rename(2, ' '); o.rename(3, 'x'.repeat(25)); o.rename(4, 'a' + String.fromCharCode(10) + 'b');
        o.add({ name: 'One window', views: [{}] }); o.add({ views: [{}] }); out = o.chosen.setups.map((s) => s.name)''') == [
        'Süd "1" <b>', 'One window', 'Side by side', 'One large, two small', 'Left team', 'Right team', 'Setup 7', 'Setup 8']


def test_settings_and_game_accept_the_same_setups(options):
    values = {'name': ['', 'ok', 'x' * 24, 'x' * 25, 'a\tb', 'é"\\', 5], 'place': ['', '0 0 360', '0 0 359'], 'player': [0, 12, 13, '1', 1.5],
              'camera': ['', '1 2 3 4 5', '-1.5 2 3 4.25 -5', '1 2 3 4', '1 2 3 4 5 6', '1.234 2 3 4 5', '100000 2 3 4 5', '1  2 3 4 5', '1,5 2 3 4 5']}
    for name, list_ in values.items():
        rule = {**build.SETUPS['setup'], **build.SETUPS['view']}[name]
        where = 'views[0]' if name in build.SETUPS['view'] else name
        in_game = options(f'''out = {json.dumps(list_)}.map((value) => {{ const s = o.make({{ views: [{{ {name}: value }}], {name}: value }}); return s.{where}{'.' + name if where != name else ''} === value; }})''')
        assert in_game == [build.fits(rule, value) or value == rule['default'] for value in list_], name


@pytest.mark.parametrize('settings, words', [
    ({'setups': {}}, 'list'), ({'setups': [{'views': [{}]}] * 13}, 'at most 12'), ({'setups': [{'name': 'x'}]}, 'setup 1'), ({'setups': [{'views': [{}] * 7}]}, '1 to 6'),
    ({'setups': [{'views': [{'player': 13}]}]}, 'view 1 of setup 1'), ({'setups': [{'views': [{}], 'colour': 1}]}, 'colour'),
    ({'setups': [{'views': [{}], 'key': 'v'}], 'keys': {'toggle': 'v'}}, 'there twice'), ({'keys': {'toggle': 'n', 'add': 'n'}}, 'there twice')])
def test_mistakes_in_the_settings_are_named(settings, words):
    with pytest.raises(ValueError, match=words):
        build.choices(settings)


def test_settings_file_of_the_version_without_options_still_works():
    chosen = build.choices({'window': {'open': False, 'x': 5}, 'keys': {'toggle': 'n'}})
    assert (chosen['window']['open'], chosen['window']['x'], chosen['window']['bar'], chosen['keys']['toggle'], chosen['show']['name']) == (False, 5, 'always', 'n', True)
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

    def run(code, settings={}, kept='-'):
        settings = {**settings, 'window': {'guide': False, **settings.get('window', {})}}              # or the page to start with would be open in every test
        code = '\n'.join([(ROOT / 'tests/panorama.js').read_text(encoding='utf-8'), f'const out = []; root.attributes.mw_saved = {json.dumps(kept)};', build.script(settings, STOCK),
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


def test_title_bar_between_the_games_display_of_the_mid_boss_and_the_crosshair(ui):
    """the display hangs between the portraits, where the title bar of a picture in the middle has its place; the others keep theirs"""
    out = ui("""const boss = new Panel('Panel', hud, 'objectives_health_friendly'), teams = new Panel('Panel', boss, 'player_teams_container');
        const attacked = new Panel('Panel', teams, 'team_friendly_container'), neutral = new Panel('Panel', boss, 'team_neutral_container');
        const put = (panel, y, height) => { panel.at = { x: 0, y: y * world.scale }; panel.size = [433, height * world.scale]; };
        const show = (y, tall, y2, tall2) => { put(attacked, y, tall); put(neutral, y2, tall2); wait(0.3);
            out.push([[0, 1, 2, 3].map((k) => parseFloat(find('MwBar', k).style.margin)), parseFloat(find('MwNotice').style.margin || 240)]); };
        key('l'); for (let i = 0; i < 4; i++) key('n');
        wait(1); show(120, 0, 160, 0); show(120, 0, 160, 50); show(120, 80, 240, 0); show(120, 86, 246, 56); show(2.5e38, 0, 2.5e38, 50);""")
    assert out[0] == out[4] == [[186, 186, 186, None], 240]
    assert out[1] == [[186, 214, 186, None], 268]
    assert out[2] == [[186, 204, 186, None], 258]       # the empty part below it does not count
    assert out[3] == [[186, 217, 186, None], 360]       # both at once: the crosshair in the middle, 269, stays free; the frame rate notice is below the display


def test_small_display_of_the_mid_boss_above_a_view_of_half_the_height(ui):
    out = ui("""const boss = new Panel('Panel', hud, 'objectives_health_friendly'), parts = ['team_friendly_container', 'team_enemy_container', 'team_neutral_container'].map((id) => new Panel('Panel', boss, id));
        const look = () => { wait(0.3); out.push([views().length, ...parts.map((part) => part.style.uiScale || null)]); };
        look(); key('l'); look(); for (let i = 0; i < 4; i++) { key('n'); look(); } key('l'); look();""")
    full, small = [None] * 3, ['75%'] * 3
    assert out[:4] == [[1] + full, [2] + full, [3] + full, [4] + full] and out[5] == [6] + small and out[6][1:] == full


def test_clicks_reach_every_part_of_the_split_screen(ui):
    """the game's large panel in front of it lets them through, and a click on an ability or item counts for the view it is in"""
    out = ui("""const large = () => find('HudEventIndicatorsPanel').hittest, chosen = () => views().find((v) => v.active).k;
        out.push(large()); key('l'); key('n'); out.push(large());
        for (const [id, k] of [['MwPicture', 0], ['MwHud', 2], ['MwPicture', 1], ['MwHud', 0]]) { press(id, k, 'onmousedown'); out.push(chosen()); }
        key('l'); out.push(large());""")
    assert out == [True, False, 0, 2, 1, 0, True]


INSIDE = """const inside = (k) => { const p = find('MwInside', k); return [root.children[k].BHasClass('MwRight') ? 'right' : 'left', parseFloat(p.style.marginTop)]; };
    const lines = (k) => find('MwList', k).Children().filter((l) => l.visible).map((l) => l.id + ' ' + l.GetChild(0).text);
    const six = () => { key('l'); for (let i = 0; i < 4; i++) key('n'); };"""


@pytest.mark.parametrize('tiles, corner, wanted', [
    # view 0 is the main one, top left; 8 is the edge of the screen, 32 is below the game's own numbers in the top right corner, 194 is below the portraits
    ('main', 'outer', [['left', 8], ['right', 32], ['right', 8], ['left', 8], ['left', 8], ['right', 8]]),
    ('equal', 'outer', [['left', 8], ['left', 194], ['right', 32], ['left', 8], ['left', 8], ['right', 8]]),
    ('equal', 'left', [['left', 8], ['left', 194], ['left', 194], ['left', 8], ['left', 8], ['left', 8]]),
    ('equal', 'right', [['right', 194], ['right', 194], ['right', 32], ['right', 8], ['right', 8], ['right', 8]])])
def test_corner_of_the_name_inside_the_picture(ui, tiles, corner, wanted):
    """not under the portraits, which leave only the corners of the screen free"""
    out = ui(INSIDE + "six(); out.push([0, 1, 2, 3, 4, 5].map(inside), views().map((v) => v.place))", {'window': {'bar': 'inside', 'tiles': tiles, 'inside_corner': corner}})
    assert out[0] == wanted, out[1]


def test_name_inside_a_window_is_at_the_top_left(ui):
    assert ui(INSIDE + "out.push(inside(1), find('MwCalled', 1).GetChild(0).text === find('MwTitle', 1).GetChild(0).text)", {'window': {'bar': 'inside'}}) == [['left', 8], True]


@pytest.mark.parametrize('bar, wanted', [('always', 226), ('inside', 260)])
def test_remark_below_portraits_and_name(ui, bar, wanted):
    """'DEAD' and the seconds until the return, in the upper middle of a picture"""
    out = ui(INSIDE + "six(); out.push([0, 1, 2, 3, 4, 5].map((k) => parseFloat(find('MwNote', k).style.margin)))", {'window': {'bar': bar}})
    assert out == [[wanted] * 3 + [None] * 3]


def test_keys_inside_the_picture(ui):
    """the list has the user's own keys, leaves out what has none, stands in the active view only and can be clicked"""
    out = ui(INSIDE + """const listed = () => root.children.map((w) => w.BHasClass('MwListed'));
        out.push(lines(1), listed()); key('n'); out.push(lines(2).includes('select T'), listed(), players());
        fire(find('MwList', 1).FindChildTraverse('next')); out.push(players(), listed());""",
             {'window': {'bar': 'inside', 'inside_controls': 'keys'}, 'keys': {'next': 'g', 'hud': '', 'options': 'f6'}})
    assert out[0] == ['next G', 'previous ,', 'swap X', 'camera F', 'sound E', 'add N', 'split L', 'options F6', 'toggle V']
    assert out[1:] == [[False, True, False, False, False, False], True, [False, False, True, False, False, False], [2, 3], [4, 3], [False, True, False, False, False, False]]


def test_short_list_of_keys_in_a_small_picture(ui):
    assert ui(INSIDE + "out.push(lines(1))", {'window': {'bar': 'inside', 'inside_controls': 'keys', 'width': 400}}) == [['next .', 'previous ,', 'swap X', 'camera F', 'sound E', 'hud H', 'options O']]


@pytest.mark.parametrize('settings, there', [({}, False), ({'inside': 'controls'}, False), ({'inside': 'name'}, True), ({'inside_controls': 'keys'}, False)])
def test_button_for_the_options_when_the_picture_has_none(ui, settings, there):
    assert ui("world.pointer = true; root.attributes.mw_cursor = 1; wait(0.3); out.push(find('MwEdgeGear').visible)", {'window': {'bar': 'inside', **settings}}) == [there]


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


BOX = """const box = () => [find('spectate_target').GetParent().visible, find('MwBox').visible]; players(); wait(1);
    const lines = (id) => find(id).Children().filter((l) => l.visible).map((l) => l.Children().map((x) => x.text).join(' '));"""


@pytest.mark.parametrize('kind, seen', [('game', [True, False]), ('own', [False, True]), ('hidden', [False, False])])
def test_spectator_box_is_the_games_our_own_or_none(ui, kind, seen):
    code = BOX + "out.push(box()); root.attributes.mw_blocked = 1; wait(1); out.push(box());"
    assert ui(code, {'window': {'box': kind}}) == [seen, [True, False]]       # without the mod's part in the game its own box is back


def test_our_own_spectator_box_shows_the_player_the_setups_and_the_keys(ui):
    code = BOX + """out.push(find('MwBoxTitle').text, find('MwBoxName').Children().map((x) => x.text), find('MwBoxState').text, lines('MwBoxSetups').slice(0, 2), lines('MwBoxOurs'), lines('MwBoxGames').length);
        find('MwBoxSetups').Children()[0].events.onactivate(); wait(1); out.push(find('MwBoxState').text);"""
    assert ui(code, {'window': {'box': 'own'}}) == [
        'Text of #hud_spectating', ['Hero 1', 'Name 1'], 'One window', ['F5 Main view only', 'F6 One window'],
        ['V Other views', 'L Split screen', 'N One more view', 'F Free camera', 'H HUD of players', 'O Options'], 7, 'Main view only']


def test_a_clean_picture_has_no_words_on_it():
    """neither name, dead nor marks"""
    style = (ROOT / 'ui' / 'multiwatch.css').read_text(encoding='utf-8')
    gone = {name for rule in re.findall(r'([^{}]+)\{ visibility: collapse; \}', style) for name in re.findall(r'\.MwClean (#\w+)', rule)}
    assert {'#MwName', '#MwNote', '#MwMark', '#MwWhole'} <= gone


def test_size_by_key_while_the_main_view_is_the_active_one(ui):
    """the main view has no size of its own, so it is the first window's"""
    out = ui("const wide = () => views()[0].place[2]; const before = wide(); key('t'); key('q'); out.push(wide() !== before, notice())", {'keys': {'size': 'q'}})
    assert out == [True, '']


def test_the_views_go_on_without_the_panel_of_the_crosshair(ui):
    """whoever took it away: the rest is still up to date"""
    assert ui("const sight = find('MwSight', 1); sight.DeleteAsync(); wait(0.3); pick(9); out.push(players()); key('n'); out.push(players().length)") == [[9], 2]


def test_what_is_at_the_right_edge_stands_below_our_own_spectator_box(ui):
    """the game's damage report starts 250 from the top, our buttons 90 below it"""
    out = ui(BOX + """const at = () => [find('CitadelHudDamageReport').style.marginTop, find('MwOpen').style.margin];
        out.push(at());
        find('MwBox').size = [448, 405]; wait(1); out.push(at());
        find('MwBox').size = [448, 100]; wait(1); out.push(at());""", {'window': {'box': 'own', 'open': False}})
    assert out == [[None, None], ['360px', '450px 22px 0px 0px'], ['250px', None]]


def test_our_own_spectator_box_is_not_in_a_split_screen_or_a_clean_picture(ui):
    code = BOX + "key('l'); wait(1); out.push(box()); key('l'); wait(1); out.push(box()); key('r'); wait(1); out.push(box());"
    assert ui(code, {'window': {'box': 'own'}, 'keys': {'clean': 'r'}}) == [[False, False], [False, True], [False, False]]


@pytest.mark.parametrize('part, panel', [('name', 'MwBoxName'), ('state', 'MwBoxState'), ('setups', 'MwBoxSetups'), ('keys', 'MwBoxOurs'), ('game_keys', 'MwBoxGames')])
def test_every_part_of_our_own_spectator_box_can_be_left_out(ui, part, panel):
    code = BOX + "out.push(['MwBoxName', 'MwBoxState', 'MwBoxSetups', 'MwBoxOurs', 'MwBoxGames'].filter((id) => !find(id).visible));"
    assert ui(code, {'window': {'box': 'own', 'box_' + part: False}}) == [[panel]]


@pytest.mark.parametrize('off, seen', [('', ['button_hints_container', 'gun', 'dash', 'progress', 'progress']), ('crosshair', ['dash', 'progress', 'progress']),
                                       ('stamina', ['button_hints_container', 'gun', 'progress', 'progress']), ('casts', ['button_hints_container', 'gun', 'dash'])])
def test_crosshair_stamina_and_cast_bars_can_be_left_out(ui, off, seen):
    """marks on other heroes stand where the main view sees them, so they are never shown in a small HUD"""
    out = ui("key('l'); for (const k of [0, 1]) out.push(find('MwSight', k).Children().filter((p) => p.style.opacity !== '0').map((p) => p.id))",
             {'show': {off: False}} if off else {})
    assert out == [seen] * 2


def test_effects_of_the_main_player_stay_in_the_main_picture(ui):
    out = ui("""const state = () => out.push([find('stunned_screen_effect').style.width, find('stunned_screen_effect').style.height, find('LowHealthWarning').style.margin]);
        state(); key('l'); state(); key('n'); key('n'); state(); key('l'); state()""")
    assert out == [[None] * 3, ['50%', '100%', '260px 960px 0px 0px'], ['50%', '50%', '130px 960px 540px 0px'], [None] * 3]


def test_swap(ui):
    assert ui("key('n'); key('x'); out.push(root.attributes.mw_main, players()); key('l'); key('x'); out.push(players())") == [3, [2, 1], [1, 2, 3]]


def test_next_player_leaves_out_those_on_the_screen(ui):
    assert ui("key('n'); key('t'); key('t'); key('period'); out.push(players()); key('comma'); key('comma'); out.push(players())") == [[4, 3], [12, 3]]


def test_main_picture_is_whole_again_without_the_split_screen(ui):
    """also behind the menu, the shop and other parts of the game that need the whole screen"""
    out = ui("""key('l'); const map = find('minimap_persp').style, state = () => out.push([root.attributes.mw_pane, find('gameplay_hud_alive').style.clip, map.uiScale, map.margin,
            find('CitadelHudGameAnnouncements').style.width]);
        state(); for (const name of ['ShowEscapeMenu', 'HudHidden']) { hud.AddClass(name); wait(0.3); state(); hud.RemoveClass(name); wait(0.3); }
        find('TopBar').AddClass('gShopOpen'); wait(0.3); state(); find('TopBar').RemoveClass('gShopOpen'); wait(0.3); state(); game(7); wait(0.3); state(); game(7); wait(0.3); state();
        game(7); wait(0.3); key('l'); state()""")
    there, whole = [120 * 256 + 240, 'rect( 0%, 50%, 100%, 0% )', '60%', None, '50%'], [0, None, None, None, None]
    larger = [160 * 256 + 240, 'rect( 0%, 66.66666666666667%, 100%, 0% )', '60%', '0px 640px 0px 0px', '66.66666666666667%']
    assert out == [there, whole, whole, whole, there, larger, there, whole]


def test_game_knows_the_parts_of_the_split_screen(ui):
    """it gives all of them the same field of view; a window of its own has another one"""
    out = ui("""const parts = () => out.push(root.children.slice(1, 4).map((w) => w.attributes.mw_part || 0));
        key('n'); parts(); key('l'); parts(); game(7); wait(0.3); parts(); key('l'); parts()""")
    size = lambda width, height: width * 256 + height
    assert out == [[0] * 3, [size(120, 120)] * 2 + [0], [size(80, 120)] * 2 + [0], [0] * 3]


def test_health_bar_makes_room_for_the_hero_in_high_parts(ui):
    """the narrower a part, the further left the hero stands in it: the bar moves there too, above the souls, and stays in the picture"""
    out = ui("""const bar = (k) => { const m = find('health_and_abilities_container', k).style.margin.split(' ').map(parseFloat); return [m[3], m[2]]; };
        out.push(bar(1)); key('l'); out.push(bar(0), bar(1)); game(7); wait(0.3); out.push(bar(0), bar(1)); key('l'); out.push(bar(1))""")
    window, half, other_half, larger, narrow, again = out
    assert window == again == [195, 0] and half == other_half
    assert 195 > larger[0] > half[0] > narrow[0] > 0 and 0 < larger[1] < half[1] <= narrow[1] <= 80


def test_window_is_moved_and_resized_and_stays_there(ui):
    out = ui("""key('n'); const places = () => views().map((v) => v.place); out.push(places()); pull(find('MwTitle', 2), 100, 50); out.push(places()); pull(find('MwCornerBR', 2), 100, 0);
        out.push(places()); pull(find('MwTitle', 1), -5000, 5000); out.push(places()); wait(1.1); out.push(root.attributes.mw_save); press('MwClose', 2); key('n'); out.push(places())""")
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
    """and "Back to the settings" of all pages leaves nothing behind"""
    out = ui("""const seen = (p) => !p || p.visible && seen(p.GetParent()); key('o'); const pages = find('MwOptions').FindChildrenWithClassTraverse('MwPage'), tabs = [...find('MwTabs').Children(), find('MwStartTab')];
        tabs.forEach((tab, i) => { fire(tab); out.push(pages.map((p) => p.visible)); for (const b of pages[i].all().filter((p) => p.type.endsWith('Button') && seen(p))) { fire(b); if (b.BHasClass('MwKey')) world.keys.i(); } });
        wait(1.1); out.push(JSON.parse(root.attributes.mw_save)); tabs.forEach((tab, i) => { fire(tab); for (let n = i ? 1 : 2; n; n--) fire(find('MwOptions').FindChildrenWithClassTraverse('MwReset')[0]); }); wait(1.1); out.push(JSON.parse(root.attributes.mw_save))""")
    *shown, clicked, back = out
    assert shown == [[i == k for k in range(len(shown))] for i in range(len(shown))]
    assert set(clicked) - {'places'} == {'window', 'keys', 'show', 'setups', 'own'}
    assert set(back) <= {'window', 'places', 'own'} and set(back.get('window', {})) <= {'x', 'y', 'width', 'guide'}        # the look made by hand can still be had


OPTION = "const option = (text) => fire(find('MwOptions').all().find((p) => p.text === text)), places = () => out.push(views().map((v) => v.place));"


def test_nobody_is_twice_on_a_split_screen(ui):
    """not after windows of which one showed the main view's player, not when the free camera ends at somebody who has a view, not when players come back"""
    out = ui("""key('n'); root.attributes.mw_main = 3; wait(0.3); out.push(players()); key('l'); out.push(players());
        root.attributes.mw_main = 0; wait(0.3); root.attributes.mw_main = 2; wait(0.3); out.push(players());
        root.attributes.mw_players = 3; wait(0.3); out.push(players()); root.attributes.mw_players = 0xfff; wait(0.3); out.push(players())""")
    assert out == [[2, 3], [3, 2, 1], [2, 3, 1], [2, 1, 1], [2, 1, 3]]


def test_windows_come_back_where_they_were(ui):
    """also after the first one was closed, whose place the next new window gets"""
    first, moved, left, line, again = ui(OPTION + """key('n'); places(); pull(find('MwTitle', 2), -300, 200); places(); press('MwClose', 1); places();
        wait(1.1); out.push(root.attributes.mw_save); key('n'); places()""")
    assert left == [moved[1]] != [first[1]] and again == moved
    assert ui(OPTION + 'places()', kept=line) == [left]
    assert ui(OPTION + "key('n'); key('l'); press('MwClose', 1); key('l'); places()") == [first[:1]], 'a split screen has no windows to move'
    assert ui(OPTION + "key('n'); press('MwClose', 1); key('o'); option('Views'); option('Reset this page'); places()") == [first[:1]]


def test_a_smaller_screen_leaves_the_places_as_they_were(ui):
    small, large, line = ui(OPTION + "places(); hud.size = root.size = [3360, 1440]; wait(0.3); places(); wait(1.1); out.push(root.attributes.mw_save)",
                            {'window': {'x': 1480, 'y': 650, 'width': 480, 'views': 2}, 'places': {'window_2': '1980 650 480'}})
    assert [x + w <= 1920 for x, _, w, _ in small] == [True] * 2 and [place[:2] for place in large] == [[1480, 650], [1980, 650]]
    assert not {'x', 'y', 'width', 'window_2'} & {name for group in json.loads(line).values() for name in group}


def test_pictures_stay_where_they_are_without_the_title_bar(ui):
    """also those of windows that are closed at the moment"""
    before, after = ui(OPTION + "key('n'); pull(find('MwTitle', 2), 300, 200); places(); press('MwClose', 2); key('o'); option('Never'); key('n'); places()", {'window': {'bar': 'always'}})
    assert len(before) == 2 and after == [[x, y + 30, w, h - 30] for x, y, w, h in before]


def test_a_held_window_is_let_go_when_the_split_screen_comes(ui):
    out = ui(OPTION + """const bar = find('MwTitle', 1); bar.hover = true; world.mouse = [1000, 1000]; bar.events.onmousedown(); wait(0.1); world.mouse = [700, 1100]; wait(0.1);
        out.push(hud.BHasClass('MwDragging')); key('l'); out.push(hud.BHasClass('MwDragging')); places()""")
    assert out[:2] == [True, False] and out[2:] == ui(OPTION + "key('l'); places()")


def test_the_map_follows_the_shape_of_the_screen(ui):
    out = ui("const right = () => out.push(px(find('minimap_persp').style.margin)[1]); key('l'); right(); hud.size = root.size = [3360, 1440]; wait(0.3); right()", {'window': {'tiles': 'main'}})
    assert out == [640, 840]


def test_remark_follows_the_bar(ui):
    out = ui(OPTION + "const top = () => out.push(parseFloat(find('MwNote', 1).style.margin)); key('l'); top(); option('Inside'); top()")
    assert out[1] == out[0] + 34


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
    out = ui(OPTION + """let on = true; const notices = () => option((on = !on) ? 'All' : 'No warnings'); key('o'); option('Views'); root.attributes.mw_time = 10000; wait(3); key('n'); notices(); wait(4); out.push(notice()); wait(4); out.push(notice());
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


def test_a_saved_setup_brings_everything_back(ui):
    """places, players, sound, HUD and standing cameras; also after a restart, and only the players where they were asked for"""
    make = NOW + """key('n'); pull(find('MwTitle', 1), -300, 200); pick(7); key('e'); key('h'); key('t'); key('f'); const which = root.children.findIndex((w) => w.attributes.mw_free);
        root.children[which].attributes.mw_eye = '1.5 -20 300 10 -90'; wait(0.3); """
    look = "out.push([players(), areas(), sound(), free().map((f) => f > 0), JSON.parse(root.attributes.mw_state).hud]);"
    before, off, after, line = ui(make + "state();" + look + "order('setup save players'); key('f5');" + look + "game(207); wait(0.2);" + look + "wait(1.1); out.push(root.attributes.mw_save)")
    assert off[0] == [] and after == before and before[2] > 0 and True in before[3] and before[4] is False
    setup = json.loads(line)['setups'][-1]
    assert [bool(v.get('player')) for v in setup['views']].count(True) == 2 and [v['camera'] for v in setup['views'] if v.get('camera')] == ['1.5 -20 300 10 -90']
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


def test_a_setup_brings_the_sound_back_that_follows_the_active_view(ui):
    """the view that was heard becomes the active one, and the sound goes on following"""
    out = ui(NOW + "key('n'); out.push(sound()); order('setup save'); out.push(save().setups[6].sound); key('t'); out.push(sound()); order('setup 7'); out.push(sound()); key('t'); out.push(sound())",
             {'window': {'sound_follows': True}})
    assert out == [2, 2, 0, 2, 0]


def test_no_more_setups_than_there_is_room_for(ui):
    out = ui(NOW + "for (let i = 0; i < 8; i++) game(15); out.push(save().setups.length, notice())")
    assert out == [12, 'There are 12 setups already, more are not possible.']


def test_sound_of_a_view(ui):
    """of the chosen one, and with the same key back to the main view; it stays with its view when another one closes, and ends with its own"""
    out = ui(NOW + "key('n'); key('n'); const now = () => out.push([sound(), notice()]); key('e'); now(); press('MwClose', 1); now(); key('e'); now(); key('e'); press('MwClose', 3); now();"
             "press('MwSound', 2); now(); out.push(views().map((v) => root.children[v.k].BHasClass('MwHeard')))")
    assert out == [[3, 'Sound: Hero 4'], [3, 'Sound: Hero 4'], [0, 'Sound: main view'], [0, 'Sound: Hero 4'], [2, 'Sound: Hero 3'], [True]]


def test_sound_can_follow_the_chosen_view(ui):
    out = ui(NOW + "key('n'); const now = () => out.push(sound()); now(); key('t'); now(); key('t'); now(); key('e'); now(); key('t'); now()", {'window': {'sound_follows': True}})
    assert out == [2, 0, 1, 0, 0], 'a sound chosen by hand no longer follows'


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


def test_ctrl_flies_down_and_shows_no_buttons_then(ui):
    ctrl = "const ctrl = (on) => { root.attributes.mw_ctrl = on; wait(0.3); out.push(world.commands.filter((c) => c === 'hud_free_cursor 1').length); }; "
    assert ui(ctrl + "ctrl(1); ctrl(0); key('f'); ctrl(1); ctrl(0); key('f'); ctrl(1)", {'window': {'buttons': 'ctrl'}}) == [1, 1, 1, 1, 2]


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


def test_only_the_pictures(ui):
    """no bar, no button, no message; the keys go on working"""
    out = ui("world.pointer = true; root.attributes.mw_cursor = 1; key('r'); const bare = () => hud.BHasClass('MwBar_never') && hud.BHasClass('MwClean') && !find('MwEdgeGear').visible; out.push(bare(), notice()); key('n'); out.push(players(), notice()); key('r'); out.push(bare(), notice() !== '')",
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
    ('player 5 1', [[1, [5]], 0]), ('player 5 0', [[5, [2]], 0]), ('main 1', [[2, [1]], 0]), ('sound 1', [[1, [2]], 1]), ('setup 5', [[1, [1, 2, 3, 4, 5, 6]], 0]),
    ('add', [[1, [2, 3]], 0]), ('windows', [[1, []], 0]), ('close 1', [[1, []], 0]), ('split', [[1, [1, 2]], 0]), ('select 0', [[1, [2]], 0]), ('next', [[1, [3]], 0]),
    *[(text, [[1, [2]], 0]) for text in ('', 'player', 'player 99 1', 'player 5 9', 'setup 99', 'setup update', 'close 0', 'main 7', 'sound 9', 'toString', 'constructor', '__proto__', 'player 5 1x')]])
def test_orders_of_the_dock(ui, given, there):
    """what makes no sense is left out, and every order is answered once"""
    out = ui(NOW + f"order({json.dumps(given)}); out.push([root.attributes.mw_main, players()], sound(), root.attributes.mw_order_done, root.attributes.mw_order_refused || 0)")
    assert out == [*there, 1, int(there == [[1, [2]], 0] and given != 'select 0')]


@pytest.mark.parametrize('orders, group, name, value', [
    (['set buffs'], 'show', 'buffs', False), (['set buffs', 'set buffs'], 'show', 'buffs', True), (['set crosshair off'], 'show', 'crosshair', False), (['set stamina on'], 'show', 'stamina', True),
    (['set activeitems off'], 'show', 'active_items', False), (['set hud off'], 'window', 'hud', False), (['set border 0'], 'window', 'border', 0), (['set border 8'], 'window', 'border', 8),
    (['set border'], 'window', 'border', 0), (['set border 3', 'set border', 'set border'], 'window', 'border', 3), (['set corners'], 'window', 'corners', 6),
    (['set bordercolor team'], 'window', 'border_color', 'team'), (['set bordercolor 69e799'], 'window', 'border_color', '#69E799'), (['set bordercolor 69e79980'], 'window', 'border_color', '#69E79980'),
    (['set bar inside'], 'window', 'bar', 'inside'), (['set bar'], 'window', 'bar', 'hover'), (['set insidecorner left'], 'window', 'inside_corner', 'left'),
    (['set insidecorner', 'set insidecorner', 'set insidecorner'], 'window', 'inside_corner', 'outer'), (['set messages nowarnings'], 'window', 'messages', 'no_warnings')])
def test_an_order_sets_an_option(ui, orders, group, name, value):
    out = ui(NOW + ''.join(f'order({json.dumps(text)}); ' for text in orders) + f"out.push(state().options[{json.dumps(name.replace('_', ''))}], Object(save()[{json.dumps(group)}])[{json.dumps(name)}], root.attributes.mw_order_refused || 0)")
    assert out == [value, None if value == build.CHOICES[group][name]['default'] else value, 0]       # only what differs is kept


@pytest.mark.parametrize('given', ['set', 'set width 800', 'set open off', 'set split on', 'set sound 1', 'set constructor', 'set proto on', 'set border 9', 'set border 1x', 'set border 1 2',
                                   'set buffs maybe', 'set buffs 1', 'set bordercolor', 'set bordercolor red', 'set bordercolor fff', 'set bar left', 'set activeitems off now'])
def test_an_option_that_does_not_exist_changes_nothing(ui, given):
    out = ui(NOW + f"const before = [JSON.stringify(save()), state()]; order({json.dumps(given)}); out.push(before[0] === JSON.stringify(save()), JSON.stringify(before[1]) === JSON.stringify(state()), root.attributes.mw_order_refused)")
    assert out == [True, True, 1]


def test_the_dock_knows_every_option_that_is_seen(ui):
    own = {'open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'sound'}                         # these have orders of their own
    seen = {name.replace('_', ''): rule['default'] for group in ('window', 'show') for name, rule in build.CHOICES[group].items() if name not in own}
    assert ui(NOW + 'out.push(state().options)') == [{**seen, 'guide': False}]


@pytest.mark.parametrize('given', ['setup update 0x3', 'setup update 3e0', 'setup update 99', 'setup update 3 4', 'setup 3 4', 'setup constructor', 'setup save all', 'hud 1', 'clean off', 'add 3', 'next 2', 'player 0x5', 'free 1 1'])
def test_orders_with_a_mistake_change_nothing(ui, given):
    out = ui(NOW + f"const before = [JSON.stringify(save()), state()]; order({json.dumps(given)}); out.push(before[0] === JSON.stringify(save()), JSON.stringify(before[1]) === JSON.stringify(state()), root.attributes.mw_order_refused)")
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
    out = ui(NOW + "out.push(root.attributes.mw_state || ''); key('f9'); key('e'); hud.all().find((p) => p.attributes.mw_slot === 1).AddClass('Dead'); out.push(state()); const n = root.attributes.mw_states; wait(3); out.push(root.attributes.mw_states - n)")
    assert out[0] == '' and out[2] == 0, 'only for a dock, and only when something changed'
    now = out[1]
    assert {k: now[k] for k in ('blocked', 'selected', 'sound', 'windows', 'split', 'larger', 'hud', 'clean', 'messages', 'max', 'setup')} == \
        dict(blocked=False, selected=1, sound=1, windows=True, split=True, larger=True, hud=True, clean=False, messages=True, max=6, setup=4)
    assert [v['player'] for v in now['views']] == [1, 2, 3] and [[v[k] for k in 'xywh'] for v in now['views']] == [[0, 0, 160, 240], [160, 0, 80, 120], [160, 120, 80, 120]]
    assert len(now['players']) == 12 and now['players'][0] == {'n': 1, 'hero': 'Hero 1', 'name': now['players'][0]['name'], 'team': 0, 'dead': 1 == 1}
    assert [s['name'] for s in now['setups']][:3] == ['Main view only', 'One window', 'Side by side'] and now['setups'][2]['key'] == 'F8' and len(now['setups'][4]['views']) == 6


SETUPS_PAGE = NOW + "key('o'); fire(find('MwTabs').GetChild(0)); const rows = find('MwOptions').FindChildrenWithClassTraverse('MwSetup'), shownRows = () => rows.filter((r) => r.visible).length, part = (i, c) => rows[i].FindChildrenWithClassTraverse(c)[0] || rows[i].FindChildTraverse(c);"


def test_page_of_the_setups(ui):
    """a click on the drawing uses a setup; saving over it and deleting it need a second click"""
    out = ui(SETUPS_PAGE + """out.push(shownRows()); fire(part(2, 'MwDrawing')); out.push(areas().length, rows.map((r) => r.BHasClass('MwOn')).indexOf(true));
        key('n'); fire(part(2, 'MwSaveAgain')); out.push(save().setups === undefined); fire(part(2, 'MwSaveAgain')); out.push(save().setups[2].views.length, save().setups[2].name);
        fire(part(0, 'MwDelete')); wait(5); fire(part(0, 'MwDelete')); out.push(shownRows()); fire(part(0, 'MwDelete')); out.push(shownRows(), save().setups[0].name)""")
    assert out == [6, 2, 2, True, 3, 'Side by side', 6, 5, 'One window']


def test_the_second_click_is_for_the_same_setup(ui):
    """the next setup moves up under the mouse when one is deleted"""
    out = ui(SETUPS_PAGE + "const names = () => save().setups.map((s) => s.name); for (const i of [1, 0, 0, 1]) fire(part(i, 'MwDelete')); out.push(names().slice(0, 2), names().length); fire(part(1, 'MwDelete')); out.push(names().slice(0, 2))")
    assert out == [['One window', 'Side by side'], 5, ['One window', 'One large, two small']]


def test_a_setup_gets_a_name_and_a_key(ui):
    out = ui(SETUPS_PAGE + """const name = part(1, 'MwName'); name.text = '  Lane 1  '; name.events.oninputsubmit(); wait(0.3); out.push(save().setups[1].name, name.text); fire(part(1, 'MwKey')); key('y'); out.push(save().setups[1].key);
        key('o'); key('f5'); key('y'); out.push(areas().length); name.BHasKeyFocus = () => true; key('f5'); out.push(areas().length)""")
    assert out == ['Lane 1', 'Lane 1', 'y', 1, 1]


START_PAGE = """const box = find('MwOptions'), isOpen = () => box.visible && find('MwStartTab').BHasClass('MwOn'), choices = find('MwChoices').Children(), save = () => { wait(1.1); return JSON.parse(root.attributes.mw_save); };
    const dress = (name) => box.all().find((p) => p.text === name && p.GetParent().BHasClass('MwWord')).GetParent();"""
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
    """the one that is on is lit; a look made by hand gets a button of its own"""
    out = ui(START_PAGE + """const lit = () => ['Simple', 'Full', 'Stream', 'Yours'].filter((name) => dress(name).visible && dress(name).BHasClass('MwOn')).join(), now = () => out.push([lit(), dress('Yours').visible, save().show?.items ?? true]);
        key('o'); now(); fire(dress('Simple')); now(); fire(box.all().find((p) => p.text === 'Buffs and debuffs')); now(); fire(dress('Stream')); now(); fire(dress('Yours')); now()""")
    assert out == [['Full', False, True], ['Simple', False, False], ['Yours', True, False], ['Stream', True, True], ['Yours', True, False]]


def test_page_to_start_with_when_there_is_nobody(ui):
    """it says how to get there, over the Esc menu of the hideout"""
    out = ui(START_PAGE + "key('o'); out.push(isOpen(), find('MwNobody').visible); key('o'); root.attributes.mw_blocked = 1; hud.AddClass('ShowEscapeMenu'); wait(1.2); fire(find('MwMenuEntry').GetChild(0)); wait(0.3); out.push(isOpen(), find('MwNobody').visible)")
    assert out == [True, False, True, True]


@pytest.mark.parametrize('order, there', [('style 1', [1, 0]), ('style stream', [3, 0]), ('style 0', [2, 1]), ('style own', [2, 1]), ('style 4', [2, 1]), ('style simple 1', [2, 1]), ('style', [2, 1])])
def test_order_for_a_look(ui, order, there):
    out = ui(START_PAGE + f"root.attributes.mw_order = {json.dumps(order)}; root.attributes.mw_order_n = 1; root.attributes.mw_docked = 8790; wait(0.3); const s = JSON.parse(root.attributes.mw_state); out.push([s.style, root.attributes.mw_order_refused || 0], s.styles, s.own)")
    assert out == [there, ['Simple', 'Full', 'Stream'], False]


@pytest.mark.parametrize('order', ['style 0', 'style own'])
def test_order_for_the_look_made_by_hand(ui, order):
    """a ready-made one does not lose it, and asking for it twice changes nothing"""
    out = ui(START_PAGE + """let n = 0; const say = (text) => { root.attributes.mw_docked = 8790; root.attributes.mw_order = text; root.attributes.mw_order_n = ++n; wait(0.3);
        const s = JSON.parse(root.attributes.mw_state); out.push([s.style, s.options.border, s.own]) };
        ['set border 4', 'style 3', 'ORDER', 'ORDER'].forEach(say)""".replace('ORDER', order))
    assert out == [[0, 4, True], [3, 2, True], [0, 4, True], [0, 4, True]]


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
                                            ({'window': {'buttons': True}}, '"buttons" in "window" cannot be true'),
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

        def __init__(self, command, **_):
            world.done.append('game')
            world.command = command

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
    assert subprocess.run([native, 'pane', str(width), str(height), str(upscaling), str(shape)], capture_output=True, text=True).stdout.strip() == picture


@pytest.mark.parametrize('fps', [50, 143])
def test_time_of_a_frame(native, fps):
    said = int(subprocess.run([native, 'time', str(fps)], capture_output=True, text=True).stdout)
    assert abs(said - 1e6 / fps) < 20


def steps(native, *step):
    """plays the steps with the made-up game of native_test.c (player 4 at 100 200 50, looks along x) and returns what they print"""
    r = subprocess.run([native, 'steps', *step], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-300:]
    return r.stdout.splitlines()


def eye(line):
    return [float(v) for v in line.split()]


def test_where_the_cameras_are(native):
    follows, main = steps(native, '1:mw_want=4', 'run 4 100', '?1:mw_eye', '?0:mw_eye')
    assert (follows, main) == ('-35 166 136 0 0', '1000 2000 300 10 -90')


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


def test_hits_are_heard_of_the_player_whose_view_it_is(native):
    game = 'as the game does it'
    assert steps(native, '1:mw_want=4', 'run 8 100', 'hits', 'r:mw_sound=1', 'run 2 100', 'hits', '1:mw_free=2', 'run 2 100', 'hits', '1:mw_free=0', '1:mw_want=9', 'run 2 100', 'hits',
                 'r:mw_sound=5', 'run 2 100', 'hits', 'r:mw_sound=1', 'run 2 100', 'hits', '1:drawn=0', 'run 30 100', 'hits') == [game, '3', '-1', '8', game, '8', game]


def test_sound_goes_back_when_its_view_is_gone(native):
    assert steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'ears', '1:drawn=0', 'run 30 100', 'ears') == [WINDOW, MAIN]
    assert steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'menu', 'run 2 100', 'ears') == [MAIN]


def test_nothing_of_it_while_playing(native):
    out = steps(native, '1:mw_want=4', 'r:mw_sound=1', 'run 8 100', 'plays', 'run 2 100', 'ears', '1:mw_free=2', '5:mw_free=2', 'run 2 100', 'camera 1', 'camera 5', '?1:mw_eye')
    assert out == [MAIN, 'nothing', 'nothing', '-35 166 136 0 0']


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
    assert steps(native, 'run 2 100', 'order 1 ' + 'a' * 200, 'run 2 100', '?r:mw_order') == ['a' * 47]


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
