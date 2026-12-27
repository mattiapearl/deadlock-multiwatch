"""build.py <Deadlock game folder> [settings.json] [out dir]

Builds the two files the installer copies into the game, from the game's own stock files, ui/ and settings.json:
  multiwatch_dir.vpk  the HUD layout with the windows for the other views, their script and their stylesheet
  multiwatch.cfg      console commands (mw_toggle, mw_next, mw_inset1..24, ...)
Nothing in the game folder is changed.
Env MW_DEV=<script file> appends that file to the script (live console for development)."""
import json, os, pathlib, re, subprocess, sys
here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here / 'tools'))
import laco, mkres, vpkx

LAYOUT = 'panorama/layout/hud.vxml_c'
SCRIPT = 'panorama/scripts/multiwatch.vts_c'
STYLE = 'panorama/styles/multiwatch.vcss_c'
SCRIPT_TEMPLATE = 'panorama/scripts/async.vts_c'                                # any stock file of the kind will do; these are small
STYLE_TEMPLATE = 'panorama/styles/citadel_hero_stats_armor_panel.vcss_c'
BEFORE = 'CitadelCommendNotification'                                           # menus, pop-ups and tooltips stay above the windows
COPIED = ('hud_passive_items', 'hud_signature', 'ActiveAbilitiesMenu', 'ModsContainer', 'StatusEffects', 'status_bars', 'hud_aura_modifiers')
                                                                                # abilities, items, buffs and debuffs in the stock HUD, repeated in the small HUDs
WINDOWS = 6                                                                     # as in native/multiwatch.c: number 0 for the main picture's own HUD, 1 to 5 for more views
COMMANDS = {'mw_toggle': (2, 'open or close all other views'), 'mw_next': (3, 'next player'), 'mw_prev': (4, 'previous player'),
            'mw_swap': (5, 'swap the active view with the main view'), 'mw_hud': (6, "those players' HUDs on or off"),
            'mw_size': (7, 'next window size'), 'mw_off': (8, 'close all other views'), 'mw_options': (9, 'open or close the options'),
            'mw_split': (10, 'split screen or windows'), 'mw_add': (11, 'one more view'), 'mw_select': (12, 'make the next view the active one'),
            'mw_setup_next': (13, 'next setup'), 'mw_setup_prev': (14, 'previous setup'), 'mw_setup_save': (15, 'keep what is on the screen as a new setup'),
            'mw_camera': (16, 'free camera in the active view, or back to the player'), 'mw_sound': (17, 'hear the active view, or the main view again'),
            'mw_clean': (18, 'only the pictures: no bars, buttons and messages'), 'mw_messages': (19, 'messages on the screen on or off'),
            **{f'mw_setup{n}': (200 + n, f'setup {n}') for n in range(1, 13)}}     # numbers as in ui/multiwatch.js
BOT_MATCH = ('sv_lan 1', 'sv_matchmaking_enabled 0', 'tv_enable 0', 'tv_broadcast 0', 'tv_citadel_auto_record 0', 'citadel_upload_replay_enabled 0',
             'citadel_send_gc_match_info_s 0', 'citadel_pregame_wait_duration 10', 'citadel_spawn_practice_bots 1',
             'citadel_spawn_practice_bots_count 6', 'citadel_server_all_players_disconnected_grace_period_s 20', 'map dl_midtown')    # stays on this computer

KEYS = ['', *'abcdefghijklmnopqrstuvwxyz0123456789', *(f'f{n}' for n in range(1, 25)), *(f'pad_{n}' for n in range(10)),
        *'pad_multiply pad_divide pad_plus pad_minus pad_decimal comma period slash backslash semicolon apostrophe backquote lbracket rbracket minus equal'.split(),
        *'insert delete home end pageup pagedown backspace capslock up down left right'.split()]
PLACE = '^([0-9]{1,5} [0-9]{1,5} (3[6-9][0-9]|[4-9][0-9]{2}|1[0-5][0-9]{2}|1600))?$'     # x, y and width (360 to 1600) of a window; empty = beside the others
CHOICES = {                                                                     # groups window, places, show and keys of settings.json: default and possible values
    'window': {'open': dict(default=True), 'views': dict(default=1, min=1, max=WINDOWS - 1), 'split': dict(default=False),
               'tiles': dict(default='equal', values=['equal', 'main']), 'x': dict(default=1200, min=0, max=10000), 'y': dict(default=390, min=0, max=10000),
               'width': dict(default=640, min=360, max=1600), 'hud': dict(default=True),
               'bar': dict(default='always', values=['always', 'hover', 'inside', 'never']), 'inside': dict(default='both', values=['both', 'name', 'controls']),
               'inside_controls': dict(default='buttons', values=['buttons', 'keys']), 'inside_corner': dict(default='outer', values=['outer', 'left', 'right']),
               'border': dict(default=1, min=0, max=8), 'border_color': dict(default='#FFEFD740', pattern='^(team|#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?)$'),
               'corners': dict(default=0, min=0, max=24),
               'shadow': dict(default=12, min=0, max=48), 'shadow_strength': dict(default=63, min=0, max=100),
               'shadow_color': dict(default='#000000', pattern='^(team|#[0-9A-Fa-f]{6})$'),
               'buttons': dict(default='pointer', values=['always', 'pointer', 'ctrl', 'never']),
               'box': dict(default='game', values=['game', 'own', 'hidden']), 'box_corner': dict(default='right', values=['left', 'right']),      # the game's "Spectating" with the keys
               **{'box_' + part: dict(default=True) for part in ('name', 'state', 'setups', 'keys', 'game_keys')},
               'messages': dict(default='all', values=['all', 'no_warnings', 'none']), 'clean': dict(default=False),
               'sound': dict(default=0, min=0, max=WINDOWS - 1), 'sound_follows': dict(default=False),      # the view that is heard, or always the active one
               'guide': dict(default=True)},                                    # the page to start with opens by itself, once
    'places': {f'window_{n}': dict(default='', pattern=PLACE) for n in range(2, WINDOWS)},
    'show': {name: dict(default=True) for name in ('name', 'health', 'level', 'souls', 'abilities', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts', 'status')},
    'keys': {name: dict(default=key, values=KEYS) for name, key in
             dict(toggle='v', split='l', add='n', select='t', next='period', previous='comma', swap='x', camera='f', sound='e', hud='h', size='', options='o',
                  setup_next='', setup_previous='', clean='',
                  **{f'player_{n}': f'pad_{key}' for n, key in enumerate([*range(1, 10), 0, 'minus', 'plus'], 1)}).items()}}    # the portraits from left to right
SETUPS = {'most': 12,                                                           # a setup: what is on the screen, to be brought back with one key
          'setup': {'name': dict(default='', pattern='^[^\\x00-\\x1f\\x7f]{1,24}$'), 'key': dict(default='', values=KEYS), 'split': dict(default=False),
                    'tiles': CHOICES['window']['tiles'], 'hud': dict(default=True), 'sound': CHOICES['window']['sound']},
          'view': {'player': dict(default=0, min=0, max=12), 'place': dict(default='', pattern=PLACE),      # its views, the main one first. player: number of the portrait
                   'camera': dict(default='', pattern='^(-?[0-9]{1,5}([.][0-9]{1,2})?( -?[0-9]{1,5}([.][0-9]{1,2})?){4})?$')}}   # from the left, 0 = whoever is there; camera: x y z pitch yaw
STANDARD = [{'name': 'Main view only', 'key': 'f5', 'views': [{}]}, {'name': 'One window', 'key': 'f6', 'views': [{}, {}]},
            {'name': 'Side by side', 'key': 'f8', 'split': True, 'views': [{}, {}]},
            {'name': 'One large, two small', 'key': 'f9', 'split': True, 'tiles': 'main', 'views': [{}, {}, {}]},
            {'name': 'Left team', 'key': 'f10', 'split': True, 'views': [{'player': n} for n in range(1, 7)]},
            {'name': 'Right team', 'key': 'f11', 'split': True, 'views': [{'player': n} for n in range(7, 13)]}]      # as in settings.json
STYLED = {'window': {name: rule for name, rule in CHOICES['window'].items() if name not in (
              'open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'hud', 'clean', 'sound', 'sound_follows', 'guide')}, 'show': CHOICES['show']}
STYLES = [{'name': 'Simple', 'show': dict.fromkeys(('level', 'souls', 'active_items', 'passive_items', 'items', 'buffs', 'crosshair', 'stamina', 'casts'), False)},
          {'name': 'Full'},
          {'name': 'Stream', 'window': {'bar': 'inside', 'inside': 'name', 'border': 2, 'border_color': 'team', 'buttons': 'never', 'box': 'hidden', 'messages': 'none'}}]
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


def setups(given):
    if not isinstance(given, list) or len(given) > SETUPS['most']:
        raise ValueError(f'"setups" must be a list of at most {SETUPS["most"]} setups')
    result = []
    for n, setup in enumerate(given, 1):
        views = setup.get('views') if isinstance(setup, dict) else None
        if not isinstance(views, list) or not 1 <= len(views) <= WINDOWS:
            raise ValueError(f'setup {n} must have a list of 1 to {WINDOWS} "views"')
        result.append({**group({name: value for name, value in setup.items() if name != 'views'}, SETUPS['setup'], f'setup {n}'),
                       'views': [group(view, SETUPS['view'], f'view {i} of setup {n}') for i, view in enumerate(views, 1)]})
        result[-1]['name'] = result[-1]['name'] or f'Setup {n}'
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
        if set(style) - {'name', *STYLED}:
            raise ValueError(f'there is no "{min(set(style) - {"name", *STYLED})}" in style {n}')
        result.append({'name': name, **{part: {key: value for key, value in group(style[part], rules, f'"{part}" of style {n}').items() if key in style[part]}
                                        for part, rules in STYLED.items() if part in style}})
    return result


def choices(settings, groups=CHOICES):
    """these groups as settings.json has them; what is missing gets its default, what is not possible is an error"""
    result = {name: group(settings.get(name, {}), rules, f'"{name}"') for name, rules in groups.items()}
    if 'keys' not in groups:
        return result
    result['setups'], result['styles'] = setups(settings.get('setups', STANDARD)), styles(settings.get('styles', STYLES))
    keys = [(f'"{name}"', result['keys'], name, name in settings.get('keys', {})) for name in result['keys']]
    keys += [(f'setup {n}', setup, 'key', 'setups' in settings) for n, setup in enumerate(result['setups'], 1)]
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


def layout(stock, out, view):
    """adds the windows to the stock layout; returns the panels the script needs from it"""
    tree = laco.dump_laco(str(stock))
    found = copied(tree)
    parts = tree['m_AST']['m_pRoot']['vecChildren']
    styles = next(p for p in parts if p['eType'] == 'STYLES')
    styles['vecChildren'].append(include(STYLE))
    parts.insert(parts.index(styles) + 1, {'eType': 'SCRIPTS', 'vecChildren': [include(SCRIPT)], 'sourceLineColumn': [7, 3]})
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
    windows = [panel('Panel', panel('Panel', *([monitor()] if n else []), id='MwView', hittest='true'),
                     id=f'MwWindow{n}', hittest='true', **{'class': 'MwWindow'}) for n in range(WINDOWS)]
    children[at:at] = [panel('Panel', id='MwBox', hittest='false'), panel('Panel', *windows, id='MwRoot', hittest='false'), panel('Panel', id='MwFront', hittest='false')]
    laco.rebuild(str(stock), str(out), laco.encode(tree))
    return found


def config():
    lines = ['// multiwatch.cfg - generated by build.py; console commands for the other views. Usable in "bind" too.']
    for name, (number, text) in COMMANDS.items():
        lines += [f'// {text}', f'alias {name} "spec_track -{number}"']
    lines.append('// mw_insetN: player N in the active window    mw_mainN: player N in the main view')
    for n in range(1, 25):
        lines += [f'alias mw_inset{n} "spec_track -{100 + n}"', f'alias mw_main{n} "spec_player {n}"']
    lines += ['// a match with bots on this computer: mw_botmatch, choose "Spectate", then mw_bots',
              f'alias mw_botmatch "{"; ".join(BOT_MATCH)}"', 'alias mw_bots "citadel_solo_bot_match 1"']
    return '\n'.join(lines) + '\n'


def script(settings, stock):
    """the script of the views with these settings; `stock`: see copied()"""
    code = ''.join((here / 'ui' / name).read_text(encoding='utf-8') for name in ('options.js', 'multiwatch.js'))
    return code.replace('MW_SETTINGS), MW_STOCK);', f'{json.dumps(CHOICES)}, {json.dumps(choices(settings))}, {json.dumps(SETUPS)}), {json.dumps(stock)});')


def build(game, settings_path, out):
    settings = json.loads(pathlib.Path(settings_path).read_text(encoding='utf-8-sig'))
    out.mkdir(parents=True, exist_ok=True)
    pak = pathlib.Path(game) / 'citadel/pak01_dir.vpk'
    stock = {inner: out / ('stock_' + inner.rsplit('/', 1)[1]) for inner in (LAYOUT, SCRIPT_TEMPLATE, STYLE_TEMPLATE)}
    for inner, path in stock.items():
        extract(pak, inner, path)
    code = script(settings, layout(stock[LAYOUT], out / 'hud.vxml_c', choices(settings, VIEW)['view']))
    if os.environ.get('MW_DEV'):
        code += '\n' + pathlib.Path(os.environ['MW_DEV']).read_text(encoding='utf-8')
    (out / 'multiwatch.js').write_text(code, encoding='utf-8')
    mkres.script(stock[SCRIPT_TEMPLATE], code, out / 'multiwatch.vts_c')
    mkres.style(stock[STYLE_TEMPLATE], (here / 'ui/multiwatch.css').read_text(encoding='utf-8'), out / 'multiwatch.vcss_c')
    subprocess.run([sys.executable, '-B', str(here / 'tools/vpkw.py'), str(out / 'multiwatch_dir.vpk'), f"{LAYOUT}={out / 'hud.vxml_c'}",
                    f"{SCRIPT}={out / 'multiwatch.vts_c'}", f"{STYLE}={out / 'multiwatch.vcss_c'}"], check=True, stdout=subprocess.DEVNULL)
    (out / 'multiwatch.cfg').write_text(config())
    return out / 'multiwatch_dir.vpk', out / 'multiwatch.cfg'


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    vpk, cfg = build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else here / 'settings.json',
                     pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else here / 'build')
    print('built', vpk, cfg)
