"""build.py <Deadlock game folder> [settings.json] [out dir]

Builds the two files the installer copies into the game, from the game's own stock files, ui/ and settings.json:
  multiwatch_dir.vpk  the HUD layout with the windows for the other views, their script and their stylesheet
  multiwatch.cfg      console commands (mw_toggle, mw_next, mw_inset1..24, ...)
Nothing in the game folder is changed.
Env MW_DEV=<script file> appends that file to the script (live console for development), MW_DEV_MENU=<script file> to that of the main menu."""
import copy, json, os, pathlib, re, subprocess, sys
here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here / 'tools'))
import laco, logos, mkres, vpkx

LAYOUT = 'panorama/layout/hud.vxml_c'
SCRIPT = 'panorama/scripts/multiwatch.vts_c'
STYLE = 'panorama/styles/multiwatch.vcss_c'
MENU = 'panorama/layout/dashboard.vxml_c'                                        # the main menu and the page after a match
STATUS = 'panorama/layout/citadel_client_status.vxml_c'                          # the logo of the game at the top left
OVERLAY = 'panorama/layout/citadel_hud_and_db_overlay.vxml_c'                    # what lies above game and menu
MENU_SCRIPT = 'panorama/scripts/multiwatch_menu.vts_c'
NOTICE = 'Multiwatch observer version', 'For spectators only'                   # beside the logo of the game, in the hideout and in the menu
SCRIPT_TEMPLATE = 'panorama/scripts/async.vts_c'                                # any stock file of the kind will do; these are small
STYLE_TEMPLATE = 'panorama/styles/citadel_hero_stats_armor_panel.vcss_c'
BEFORE = 'CitadelCommendNotification'                                           # menus, pop-ups and tooltips stay above the windows
COPIED = ('hud_passive_items', 'hud_signature', 'ActiveAbilitiesMenu', 'ModsContainer', 'StatusEffects', 'status_bars', 'hud_aura_modifiers')
                                                                                # abilities, items, buffs and debuffs in the stock HUD, repeated in the small HUDs
WINDOWS = 6                                                                     # as in native/multiwatch.c: number 0 for the main picture's own HUD, 1 to 5 for more views
COMMANDS = {'mw_toggle': (2, 'open or close all other views'), 'mw_next': (3, 'next player'), 'mw_prev': (4, 'previous player'),
            'mw_swap': (5, 'swap the active view with the main view'), 'mw_hud': (6, "those players' HUDs on or off"),
            'mw_off': (8, 'close all other views'), 'mw_options': (9, 'open or close the options'),
            'mw_split': (10, 'split screen or windows'), 'mw_add': (11, 'one more view'), 'mw_select': (12, 'make the next view the active one'),
            'mw_setup_next': (13, 'next scene'), 'mw_setup_prev': (14, 'previous scene'), 'mw_setup_save': (15, 'keep what is on the screen as a new scene'),
            'mw_camera': (16, 'free camera in the active view, or back to the player'), 'mw_sound': (17, 'hear the active view, or the main view again'),
            'mw_clean': (18, 'only the pictures: no bars, buttons and messages'), 'mw_messages': (19, 'messages on the screen on or off'),
            'mw_swap_teams': (20, 'the two teams exchange their names and logos'),
            'mw_camera_next': (21, 'the active view stands at the next saved camera'), 'mw_camera_prev': (22, 'the active view stands at the previous saved camera'),
            'mw_camera_save': (23, 'keep the place of the active view as a saved camera'),
            **{f'mw_setup{n}': (200 + n, f'scene {n}') for n in range(1, 13)},
            **{f'mw_camera{n}': (300 + n, f'the active view stands at saved camera {n}') for n in range(1, 25)}}     # numbers as in ui/multiwatch.js
BOT_MATCH = ('sv_lan 1', 'sv_matchmaking_enabled 0', 'tv_enable 0', 'tv_broadcast 0', 'tv_citadel_auto_record 0', 'citadel_upload_replay_enabled 0',
             'citadel_send_gc_match_info_s 0', 'citadel_pregame_wait_duration 10', 'citadel_spawn_practice_bots 1',
             'citadel_spawn_practice_bots_count 6', 'citadel_server_all_players_disconnected_grace_period_s 20', 'map dl_midtown')    # stays on this computer

KEYS = ['', *'abcdefghijklmnopqrstuvwxyz0123456789', *(f'f{n}' for n in range(1, 25)), *(f'pad_{n}' for n in range(10)),
        *'pad_multiply pad_divide pad_plus pad_minus pad_decimal comma period slash backslash semicolon apostrophe backquote lbracket rbracket minus equal'.split(),
        *'insert delete home end pageup pagedown backspace capslock up down left right'.split()]
NAME = '^[^\\x00-\\x1f\\x7f]{1,24}$'
PLACE = '^([0-9]{1,5} [0-9]{1,5} (3[6-9][0-9]|[4-9][0-9]{2}|1[0-5][0-9]{2}|1600))?$'     # x, y and width (360 to 1600) of a window; empty = beside the others
CHOICES = {                                                                     # groups window, places, show and keys of settings.json: default and possible values
    'window': {'open': dict(default=True), 'views': dict(default=1, min=1, max=WINDOWS - 1), 'split': dict(default=False),
               'tiles': dict(default='equal', values=['equal', 'main']), 'x': dict(default=1200, min=0, max=10000), 'y': dict(default=390, min=0, max=10000),
               'width': dict(default=640, min=360, max=1600), 'hud': dict(default=True),
               'border': dict(default=1, min=0, max=8), 'border_color': dict(default='#FFEFD740', pattern='^(team|#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?)$'),
               'shadow': dict(default=True), 'buttons': dict(default=True),     # buttons: below the portraits, while the pointer is shown
               'box': dict(default='game', values=['game', 'own', 'hidden']),   # the game's "Spectating" with the keys
               'objectives': dict(default=False),                               # the game's health bars of objectives and of the mid boss in a split screen, where they lie on a view
               'messages': dict(default='all', values=['all', 'no_warnings', 'none']), 'clean': dict(default=False),
               'sound': dict(default=0, min=-1, max=WINDOWS - 1),               # the view that is heard, -1: always the active one
               'scene': dict(default=2, min=0, max=12),                         # the setup in use: its look counts. 0: none
               'guide': dict(default=True)},                                    # the page to start with opens by itself, once
    'places': {f'window_{n}': dict(default='', pattern=PLACE) for n in range(2, WINDOWS)},
    'show': {name: dict(default=True) for name in ('name', 'health', 'level', 'souls', 'abilities', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts', 'status')}
            | {'team': dict(default=True), 'name_above': dict(default=False)},                              # name and team right above the abilities
    'teams': {'names': dict(default='below', values=['below', 'instead', 'off']),       # below or instead of The Hidden King (1) and The Archmother (2)
              'logos': dict(default=False),
              **{f'name_{n}': dict(default='', pattern=NAME.replace('1,', '0,')) for n in (1, 2)}, **{f'logo_{n}': dict(default='', pattern='^([0-9a-f]{16})?$') for n in (1, 2)}},
    'keys': {name: dict(default=key, values=KEYS) for name, key in
             dict(toggle='v', split='l', add='n', select='t', next='period', previous='comma', swap='x', camera='f', camera_save='', camera_next='', camera_previous='',
                  sound='e', hud='h', options='o', setup_next='', setup_previous='', clean='', swap_teams='',
                  **{f'player_{n}': f'pad_{key}' for n, key in enumerate([*range(1, 10), 0, 'minus', 'plus'], 1)}).items()}}    # the portraits from left to right
SPOT = '-?[0-9]{1,5}([.][0-9]{1,2})?( -?[0-9]{1,5}([.][0-9]{1,2})?){4}'         # where a camera stands and looks: x y z pitch yaw
SETUPS = {'most': 12,                                                           # a setup, a "scene" on the screen: what is seen, to be brought back with one key
          'setup': {'name': dict(default='', pattern=NAME), 'key': dict(default='', values=KEYS), 'split': dict(default=False),
                    'tiles': CHOICES['window']['tiles'], 'sound': CHOICES['window']['sound']},
          'view': {'player': dict(default=0, min=0, max=12), 'place': dict(default='', pattern=PLACE),      # its views, the main one first. player: number of the portrait
                   'camera': dict(default='', pattern=f'^(#[1-9][0-9]?|{SPOT})?$')},                        # from the left, 0 = whoever is there. camera: #number of a saved one
          'look': {**CHOICES['show'], **{name: CHOICES['window'][name] for name in ('hud', 'border', 'border_color', 'shadow', 'box', 'objectives')}},
                                                                                # what a setup, and a view in it ("look"), can have different from the groups window and show
          'cameras': 24,                                                        # saved cameras: places on the map that a view can show instead of a player
          'camera': {'number': dict(default=0, min=0, max=24), 'name': dict(default='', pattern=NAME), 'key': dict(default='', values=KEYS), 'at': dict(default='', pattern=f'^({SPOT})?$')}}
STANDARD = [{'name': 'Main view only', 'key': 'f5', 'views': [{}]}, {'name': 'One window', 'key': 'f6', 'views': [{}, {}]},
            {'name': 'Side by side', 'key': 'f8', 'split': True, 'views': [{}, {}]},
            {'name': 'One large, two small', 'key': 'f9', 'split': True, 'tiles': 'main', 'views': [{}, {}, {}]},
            {'name': 'Left team', 'key': 'f10', 'split': True, 'views': [{'player': n} for n in range(1, 7)]},
            {'name': 'Right team', 'key': 'f11', 'split': True, 'views': [{'player': n} for n in range(7, 13)]}]      # as in settings.json
STYLES = [{'name': 'Simple', 'look': dict.fromkeys(('level', 'souls', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts'), False)},
          {'name': 'Full'},
          {'name': 'Stream', 'look': {'border': 2, 'border_color': 'team', 'box': 'hidden'}}]
DOCK = {'dock': {'on': dict(default=True), 'port': dict(default=8790, min=1024, max=65535), 'password': dict(default='', pattern='^[A-Za-z0-9_-]{0,64}$')}}
VIEW = {'view': {'shadows': dict(default=True), 'decals': dict(default=True),    # what is drawn in the other pictures; part of the layout, so not to be changed in the game
                 'screenspace_particles': dict(default=False), 'volumetric_fog': dict(default=False)}}


def fits(rule, value):                                                          # the same check as in ui/options.js
    if type(rule['default']) is int:
        return type(value) is int and rule['min'] <= value <= rule['max']
    if type(value) is not type(rule['default']):
        return False
    return value in rule['values'] if 'values' in rule else 'pattern' not in rule or bool(re.fullmatch(rule['pattern'], value))


def group(given, rules, where):
    """one group of settings, completed with the defaults; what is not possible is an error"""
    if not isinstance(given, dict):
        raise ValueError(f'{where} must be a group')
    for name, value in given.items():
        if name not in rules:
            raise ValueError(f'there is no "{name}" in {where}')
        if not fits(rules[name], value):
            raise ValueError(f'"{name}" in {where} cannot be {json.dumps(value)}')
    return {name: given.get(name, rule['default']) for name, rule in rules.items()}


def some(given, rules, where):
    """the same without the defaults: only what is given"""
    return {name: value for name, value in group(given, rules, where).items() if name in given}


def dressed(given, rules, where):
    """a setup or a view: its own values, and its look: what is different there"""
    if not isinstance(given, dict):
        raise ValueError(f'{where} must be a group')
    return {**group({name: value for name, value in given.items() if name != 'look'}, rules, where),
            'look': some(given.get('look', {}), SETUPS['look'], f'the look of {where}')}


def setups(given):
    if not isinstance(given, list) or len(given) > SETUPS['most']:
        raise ValueError(f'"setups" must be a list of at most {SETUPS["most"]} setups')
    result = []
    for n, setup in enumerate(given, 1):
        views = setup.get('views') if isinstance(setup, dict) else None
        if not isinstance(views, list) or not 1 <= len(views) <= WINDOWS:
            raise ValueError(f'setup {n} must have a list of 1 to {WINDOWS} "views"')
        result.append({**dressed({name: value for name, value in setup.items() if name != 'views'}, SETUPS['setup'], f'setup {n}'),
                       'views': [dressed(view, SETUPS['view'], f'view {i} of setup {n}') for i, view in enumerate(views, 1)]})
        result[-1]['name'] = result[-1]['name'] or f'Scene {n}'
    return result


def cameras(given, setups):
    if not isinstance(given, list) or len(given) > SETUPS['cameras']:
        raise ValueError(f'"cameras" must be a list of at most {SETUPS["cameras"]} cameras')
    result = [group(camera, SETUPS['camera'], f'camera {n}') for n, camera in enumerate(given, 1)]
    for n, camera in enumerate(result, 1):
        camera['number'] = camera['number'] or n
        camera['name'] = camera['name'] or f'Camera {camera["number"]}'
        if not camera['at']:
            raise ValueError(f'camera {n} must have a place: "at" with x y z pitch yaw')
    numbers = [camera['number'] for camera in result]
    if len(set(numbers)) < len(numbers):
        raise ValueError('two cameras have the same "number"')
    for n, setup in enumerate(setups, 1):
        for view in setup['views']:
            if view['camera'].startswith('#') and int(view['camera'][1:]) not in numbers:
                raise ValueError(f'setup {n} needs camera {view["camera"][1:]}, but there is none')
    return result


def styles(given):
    """ready-made looks; what a style does not mention is as in the groups window and show"""
    if not isinstance(given, list) or len(given) > 6:
        raise ValueError('"styles" must be a list of at most 6 styles')
    result = []
    for n, style in enumerate(given, 1):
        name = style.get('name') if isinstance(style, dict) else None
        if not name or not fits(SETUPS['setup']['name'], name):
            raise ValueError(f'style {n} must have a "name" of 1 to 24 characters')
        if set(style) - {'name', 'look'}:
            raise ValueError(f'there is no "{min(set(style) - {"name", "look"})}" in style {n}')
        result.append({'name': name, 'look': some(style.get('look', {}), SETUPS['look'], f'style {n}')})
    return result


def choices(settings, groups=CHOICES):
    """these groups as settings.json has them; what is missing gets its default, what is not possible is an error"""
    result = {name: group(settings.get(name, {}), rules, f'"{name}"') for name, rules in groups.items()}
    if 'keys' not in groups:
        return result
    result['setups'], result['styles'] = setups(settings.get('setups', STANDARD)), styles(settings.get('styles', STYLES))
    result['cameras'] = cameras(settings.get('cameras', []), result['setups'])
    keys = [(f'"{name}"', result['keys'], name, name in settings.get('keys', {})) for name in result['keys']]
    keys += [(f'setup {n}', setup, 'key', 'setups' in settings) for n, setup in enumerate(result['setups'], 1)]
    keys += [(f'camera {n}', camera, 'key', True) for n, camera in enumerate(result['cameras'], 1)]
    given, used = {place[name] for _, place, name, own in keys if own}, {}
    for what, place, name, own in keys:
        if not own and place[name] in given:                                    # a default key that was chosen for something else
            place[name] = ''
        if place[name] and used.setdefault(place[name], what) != what:
            raise ValueError(f'the key "{place[name]}" is there twice: for {used[place[name]]} and {what}')
    return result


def extract(pak, inner, out):
    for name, arc, off, ln, pre, base in vpkx.entries(str(pak)):
        if name == inner:
            src = pak if arc == 0x7FFF else pak.with_name(pak.name.replace('_dir.vpk', f'_{arc:03d}.vpk'))
            with open(src, 'rb') as f:
                f.seek(base + off if arc == 0x7FFF else off)
                out.write_bytes(pre + f.read(ln))
            return
    raise SystemExit(f'{inner} not found in {pak}')


def panel(tag, *children, **attrs):
    return {'eType': 'PANEL', 'name': tag, 'vecChildren': [laco.attr(k, v) for k, v in attrs.items()] + list(children), 'sourceLineColumn': [900, 4]}


def include(inner):
    return {'eType': 'INCLUDE', 'child': {'eType': 'REFERENCE_COMPILED', 'name': inner.removesuffix('_c')}, 'sourceLineColumn': [8, 4]}


def copied(tree):
    """The panels COPIED of the stock layout with all they hold, for the script: {id: [type, id, attributes, [the panels in it]]}. The places for
    active items and the blocks of items are not the same in every version of the game."""
    def copy(node):
        parts = node.get('vecChildren', [])
        attrs = {c['name']: c['child']['name'] for c in parts if c['eType'] == 'PANEL_ATTRIBUTE'}
        return [node['name'], attrs.pop('id', ''), attrs, [copy(c) for c in parts if c['eType'] == 'PANEL']]
    found = {name: copy(laco.find_panel(tree, name) or {'name': ''}) for name in COPIED}
    for name, (_, there, _, _) in found.items():
        if there != name:
            raise ValueError(f'the stock HUD layout has no {name} panel')
    return found


def with_script(tree, inner):
    """the layout runs this script; returns its list of styles"""
    parts = tree['m_AST']['m_pRoot']['vecChildren']
    styles = next(p for p in parts if p['eType'] == 'STYLES')
    parts.insert(parts.index(styles) + 1, {'eType': 'SCRIPTS', 'vecChildren': [include(inner)], 'sourceLineColumn': [7, 3]})
    return styles['vecChildren']


def menu(stock, out):
    """the main menu runs ui/menu.js"""
    tree = laco.dump_laco(str(stock))
    with_script(tree, MENU_SCRIPT)
    laco.rebuild(str(stock), str(out), laco.encode(tree))


def with_style(tree):
    next(p for p in tree['m_AST']['m_pRoot']['vecChildren'] if p['eType'] == 'STYLES')['vecChildren'].append(include(STYLE))


def muted(stock, out):
    """the sign for muted sound goes below the name of the main view: multiwatch.css has its place"""
    tree = laco.dump_laco(str(stock))
    if not laco.find_panel(tree, 'MutedPanel'):
        raise ValueError('it has no sign for muted sound')
    with_style(tree)
    laco.rebuild(str(stock), str(out), laco.encode(tree))


def notice(stock, out):
    """beside the logo of the game stands that this is the observer version"""
    tree = laco.dump_laco(str(stock))
    logo = laco.find_panel(tree, 'DefaultStatus')
    if not logo:
        raise ValueError('it has no place for the notice')
    with_style(tree)
    logo['vecChildren'].append(panel('Panel', *[panel('Label', text=line) for line in NOTICE], id='MwObserver'))
    laco.rebuild(str(stock), str(out), laco.encode(tree))


def layout(stock, out, view, windows=True):
    """adds the windows to the stock layout; returns the panels the script needs from it"""
    tree = laco.dump_laco(str(stock))
    found = copied(tree)
    with_script(tree, SCRIPT).append(include(STYLE))
    hud = laco.find_panel(tree, 'CitadelHud')
    if not hud:
        raise ValueError('the stock HUD layout has no CitadelHud panel')
    children = hud['vecChildren']
    at = next((i for i, c in enumerate(children) if c.get('name') == BEFORE), None)
    if at is None:
        raise ValueError(f'the stock HUD layout has no {BEFORE} panel')
    flag = lambda name: 'true' if view[name] else 'false'
    monitor = lambda: panel('CitadelMonitorPanel', id='MwMonitor', rendershadows=flag('shadows'), renderdecals=flag('decals'),
                            renderscreenspaceparticles=flag('screenspace_particles'), rendervolumetricfog=flag('volumetric_fog'),
                            renderportals='true', hittest='false')
    monitors = [panel('Panel', panel('Panel', *([monitor()] if n else []), id='MwView', hittest='true'),
                     id=f'MwWindow{n}', hittest='true', **{'class': 'MwWindow'}) for n in range(WINDOWS)]
    if windows:
        children[at:at] = [panel('Panel', id='MwBack', hittest='false'), panel('Panel', id='MwBox', hittest='false'), panel('Panel', *monitors, id='MwRoot', hittest='false'), panel('Panel', id='MwFront', hittest='false')]
    laco.rebuild(str(stock), str(out), laco.encode(tree))
    return found


def config():
    lines = ['// multiwatch.cfg - generated by build.py; console commands for the other views. Usable in "bind" too.']
    for name, (number, text) in COMMANDS.items():
        lines += [f'// {text}', f'alias {name} "spec_track -{number}"']
    lines.append('// mw_insetN: player N in the active window    mw_mainN: player N in the main view')
    for n in range(1, 25):
        lines += [f'alias mw_inset{n} "spec_track -{100 + n}"', f'alias mw_main{n} "spec_player {n}"']
    lines += ['// a match with bots on this computer: mw_botmatch, then mw_bots',
              f'alias mw_botmatch "{"; ".join(BOT_MATCH)}"', 'alias mw_bots "citadel_solo_bot_match 1"']
    return '\n'.join(lines) + '\n'


def windows_only(rules, chosen):
    """for Multiwatch Live: the other views come from games of their own, with the HUD of their player. The main view cannot be made smaller, so there is no split screen"""
    for group in chosen['window'], *chosen['setups']:
        group['split'] = False
    for keys in rules['keys'], chosen['keys']:
        del keys['split'], keys['sound'], keys['hud']
    seen = [{**setup, 'name': '', 'key': ''} for setup in chosen['setups']]
    chosen['setups'] = [setup for n, setup in enumerate(chosen['setups']) if seen[n] not in seen[:n]]      # side by side is one window now, like the setup before it


def script(settings, stock, live=False, pictures=()):
    """the script of the views with these settings; `stock`: see copied(), `pictures`: [(number, name)] of the logos"""
    rules, chosen = copy.deepcopy(CHOICES), choices(settings)
    if live:
        windows_only(rules, chosen)
    code = ''.join((here / 'ui' / name).read_text(encoding='utf-8') for name in ('options.js', 'multiwatch.js'))
    return code.replace('MW_SETTINGS), MW_STOCK);', f'{json.dumps(rules)}, {json.dumps(chosen)}, {json.dumps({**SETUPS, "logos": list(pictures)})}), {json.dumps(stock)});')


def menu_script(settings, known=()):
    """the script of the main menu with the teams of these settings; `known`: the numbers of the logos in the package"""
    teams = choices(settings)['teams']
    start = {'way': teams['names'], 'logos': teams['logos'], 'name': [teams['name_1'], teams['name_2']],
             'logo': [teams[name] if teams[name] in known else '' for name in ('logo_1', 'logo_2')]}
    code = (here / 'ui/menu.js').read_text(encoding='utf-8').replace('(MW_TEAMS);', f'({json.dumps(start)});')
    if os.environ.get('MW_DEV_MENU'):
        code += '\n' + pathlib.Path(os.environ['MW_DEV_MENU']).read_text(encoding='utf-8')
    return code


def main_menu(pak, settings, template, out, known=()):
    """[(name in the package, file)] of the main menu. A menu that an update of the game changed must not stop the game"""
    mkres.script(template, menu_script(settings, known), out / 'multiwatch_menu.vts_c')
    entries = [(MENU_SCRIPT, out / 'multiwatch_menu.vts_c')]
    for name, change, lost in ((STATUS, notice, 'notice in the main menu'), (MENU, menu, 'team names after a match'), (OVERLAY, muted, 'other place for the sign of muted sound')):
        stock, new = out / f'stock_{pathlib.Path(name).name}', out / pathlib.Path(name).name
        try:
            extract(pak, name, stock)
            change(stock, new)
            entries.append((name, new))
        except (Exception, SystemExit) as error:
            print(f'No {lost}: {error}', file=sys.stderr)
    return entries


def team_logos(pak, folder, out):
    """the pictures in the folder logos/, as files for the package: [(number, name, file)]. One that cannot be used must not stop the game"""
    good, bad = logos.found(folder)
    made = []
    try:
        if good:
            extract(pak, logos.STOCK, out / 'stock_logo.vtex_c')
            stock = (out / 'stock_logo.vtex_c').read_bytes()
        for number, name, picture in good:
            (out / f'logo_{number}.vtex_c').write_bytes(logos.texture(picture, stock))
            made.append((number, name, out / f'logo_{number}.vtex_c'))
    except (Exception, SystemExit) as error:
        bad.append(f'No team logos: {error}')
        made = []
    for line in bad:
        print(line, file=sys.stderr)
    return made


def build(game, settings_path, out, live=None, kept=''):
    """live: None, or 'main' or 'seat' for the two kinds of games of Multiwatch Live, see live/live.py. kept: the choices of its last session"""
    settings = json.loads(pathlib.Path(settings_path).read_text(encoding='utf-8-sig'))
    out.mkdir(parents=True, exist_ok=True)
    pak = pathlib.Path(game) / 'citadel/pak01_dir.vpk'
    stock = {inner: out / ('stock_' + inner.rsplit('/', 1)[1]) for inner in (LAYOUT, SCRIPT_TEMPLATE, STYLE_TEMPLATE)}
    for inner, path in stock.items():
        extract(pak, inner, path)
    found = layout(stock[LAYOUT], out / 'hud.vxml_c', choices(settings, VIEW)['view'], live != 'seat')
    pictures = team_logos(pak, pathlib.Path(settings_path).parent / 'logos', out) if live != 'seat' else []
    code = script(settings, found, bool(live), [one[:2] for one in pictures]) if live != 'seat' else ''
    css = (here / 'ui/multiwatch.css').read_text(encoding='utf-8') if live != 'seat' else ''
    if live:
        code, css = (text + (here / 'live' / (live + end)).read_text(encoding='utf-8') for text, end in ((code, '.js'), (css, '.css')))
    if kept:
        code = f'globalThis.mwKept = {json.dumps(kept)};\n{code}'
    if os.environ.get('MW_DEV'):
        code += '\n' + pathlib.Path(os.environ['MW_DEV']).read_text(encoding='utf-8')
    (out / 'multiwatch.js').write_text(code, encoding='utf-8')
    mkres.script(stock[SCRIPT_TEMPLATE], code, out / 'multiwatch.vts_c')
    mkres.style(stock[STYLE_TEMPLATE], css, out / 'multiwatch.vcss_c')
    more = main_menu(pak, settings, stock[SCRIPT_TEMPLATE], out, [one[0] for one in pictures]) if live != 'seat' else []
    subprocess.run([sys.executable, '-B', str(here / 'tools/vpkw.py'), str(out / 'multiwatch_dir.vpk'), f"{LAYOUT}={out / 'hud.vxml_c'}",
                    f"{SCRIPT}={out / 'multiwatch.vts_c'}", f"{STYLE}={out / 'multiwatch.vcss_c'}",
                    *(f'{inner}={path}' for inner, path in more), *(f'{logos.INSIDE.format(number)}={path}' for number, _, path in pictures)], check=True, stdout=subprocess.DEVNULL)
    (out / 'multiwatch.cfg').write_text(config())
    return out / 'multiwatch_dir.vpk', out / 'multiwatch.cfg'


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    vpk, cfg = build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else here / 'settings.json',
                     pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else here / 'build')
    print('built', vpk, cfg)
