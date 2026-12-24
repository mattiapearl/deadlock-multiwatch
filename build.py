"""build.py <Deadlock game folder> [settings.json] [out dir]

Builds the two files the installer copies into the game, from the game's own stock files, ui/ and settings.json:
  multiwatch_dir.vpk  the HUD layout with the second-view window, its script and its stylesheet
  multiwatch.cfg      console commands (mw_toggle, mw_next, mw_inset1..24, ...)
Nothing in the game folder is changed.
Env MW_DEV=<script file> appends that file to the window's script (live console for development)."""
import json, os, pathlib, re, subprocess, sys
here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here / 'tools'))
import laco, mkres, vpkx

LAYOUT = 'panorama/layout/hud.vxml_c'
SCRIPT = 'panorama/scripts/multiwatch.vts_c'
STYLE = 'panorama/styles/multiwatch.vcss_c'
SCRIPT_TEMPLATE = 'panorama/scripts/async.vts_c'                                # any stock file of the kind will do; these are small
STYLE_TEMPLATE = 'panorama/styles/citadel_hero_stats_armor_panel.vcss_c'
BEFORE = 'CitadelCommendNotification'                                           # menus, pop-ups and tooltips stay above the window
COMMANDS = {'mw_toggle': (2, 'open or close the window'), 'mw_next': (3, 'next player'), 'mw_prev': (4, 'previous player'),
            'mw_swap': (5, 'swap the window with the main view'), 'mw_hud': (6, "that player's HUD on or off"),
            'mw_size': (7, 'next window size'), 'mw_off': (8, 'close the window'), 'mw_options': (9, 'open or close the options')}    # numbers as in ui/multiwatch.js
BOT_MATCH = ('sv_lan 1', 'sv_matchmaking_enabled 0', 'tv_enable 0', 'tv_broadcast 0', 'tv_citadel_auto_record 0', 'citadel_upload_replay_enabled 0',
             'citadel_send_gc_match_info_s 0', 'citadel_pregame_wait_duration 10', 'citadel_spawn_practice_bots 1',
             'citadel_spawn_practice_bots_count 6', 'citadel_server_all_players_disconnected_grace_period_s 20', 'map dl_midtown')    # stays on this computer

KEYS = ['', *'abcdefghijklmnopqrstuvwxyz0123456789', *(f'f{n}' for n in range(1, 13)), *(f'pad_{n}' for n in range(10)),
        *'pad_multiply pad_divide pad_plus pad_minus pad_decimal comma period slash backslash semicolon apostrophe backquote lbracket rbracket minus equal'.split(),
        *'insert delete home end pageup pagedown backspace capslock up down left right'.split()]
CHOICES = {                                                                     # groups window, show and keys of settings.json: default and possible values
    'window': {'open': dict(default=True), 'x': dict(default=1200, min=0, max=10000), 'y': dict(default=240, min=0, max=10000),
               'width': dict(default=640, min=360, max=1600), 'hud': dict(default=True),
               'bar': dict(default='always', values=['always', 'hover', 'never']),
               'border': dict(default=1, min=0, max=8), 'border_color': dict(default='#FFEFD740', pattern='^(team|#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?)$'),
               'corners': dict(default=0, min=0, max=24),
               'shadow': dict(default=12, min=0, max=48), 'shadow_strength': dict(default=63, min=0, max=100),
               'shadow_color': dict(default='#000000', pattern='^(team|#[0-9A-Fa-f]{6})$'),
               'buttons': dict(default='pointer', values=['always', 'pointer', 'ctrl', 'never'])},
    'show': {name: dict(default=True) for name in ('name', 'health', 'level', 'souls', 'abilities', 'active_items', 'passive_items', 'items', 'status')},
    'keys': {name: dict(default=key, values=KEYS) for name, key in
             dict(toggle='v', next='period', previous='comma', swap='x', hud='h', size='', options='o',
                  **{f'player_{n}': f'pad_{key}' for n, key in enumerate([*range(1, 10), 0, 'minus', 'plus'], 1)}).items()}}    # the portraits from left to right
VIEW = {'view': {'shadows': dict(default=True), 'decals': dict(default=True),    # what is drawn in the second picture; part of the layout, so not to be changed in the game
                 'screenspace_particles': dict(default=False), 'volumetric_fog': dict(default=False)}}


def fits(rule, value):                                                          # the same check as in ui/options.js
    if type(rule['default']) is int:
        return type(value) in (int, float) and rule['min'] <= value <= rule['max']
    if type(value) is not type(rule['default']):
        return False
    return value in rule['values'] if 'values' in rule else 'pattern' not in rule or bool(re.fullmatch(rule['pattern'], value))


def choices(settings, groups=CHOICES):
    """these groups as settings.json has them; what is missing gets its default, what is not possible is an error"""
    result = {}
    for group, rules in groups.items():
        given = settings.get(group, {})
        if not isinstance(given, dict):
            raise ValueError(f'"{group}" must be a group')
        for name, value in given.items():
            if name not in rules:
                raise ValueError(f'there is no "{name}" in "{group}"')
            if not fits(rules[name], value):
                raise ValueError(f'"{name}" in "{group}" cannot be {json.dumps(value)}')
        result[group] = {name: given.get(name, rule['default']) for name, rule in rules.items()}
    used = {}
    for name, key in result.get('keys', {}).items():
        if key and used.setdefault(key, name) != name:
            raise ValueError(f'"{key}" in "keys" is there twice: for "{used[key]}" and "{name}"')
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


def layout(stock, out, view):
    tree = laco.dump_laco(str(stock))
    parts = tree['m_AST']['m_pRoot']['vecChildren']
    styles = next(p for p in parts if p['eType'] == 'STYLES')
    styles['vecChildren'].append(include(STYLE))
    parts.insert(parts.index(styles) + 1, {'eType': 'SCRIPTS', 'vecChildren': [include(SCRIPT)], 'sourceLineColumn': [7, 3]})
    hud = laco.find_panel(tree, 'CitadelHud')
    assert hud, 'the stock HUD layout has no CitadelHud panel'
    children = hud['vecChildren']
    at = next((i for i, c in enumerate(children) if c.get('name') == BEFORE), None)
    assert at is not None, f'the stock HUD layout has no {BEFORE} panel'
    flag = lambda name: 'true' if view[name] else 'false'
    monitor = panel('CitadelMonitorPanel', id='MwMonitor', rendershadows=flag('shadows'), renderdecals=flag('decals'),
                    renderscreenspaceparticles=flag('screenspace_particles'), rendervolumetricfog=flag('volumetric_fog'),
                    renderportals='true', hittest='false')
    children.insert(at, panel('Panel', panel('Panel', panel('Panel', monitor, id='MwView', hittest='true'),
                                             id='MwWindow', hittest='true'), id='MwRoot', hittest='false'))
    laco.rebuild(str(stock), str(out), laco.encode(tree))


def config():
    lines = ['// multiwatch.cfg - generated by build.py; console commands for the second-view window. Usable in "bind" too.']
    for name, (number, text) in COMMANDS.items():
        lines += [f'// {text}', f'alias {name} "spec_track -{number}"']
    lines.append('// mw_insetN: player N in the window    mw_mainN: player N in the main view')
    for n in range(1, 25):
        lines += [f'alias mw_inset{n} "spec_track -{100 + n}"', f'alias mw_main{n} "spec_player {n}"']
    lines += ['// a match with bots on this computer: mw_botmatch, choose "Spectate", then mw_bots',
              f'alias mw_botmatch "{"; ".join(BOT_MATCH)}"', 'alias mw_bots "citadel_solo_bot_match 1"']
    return '\n'.join(lines) + '\n'


def build(game, settings_path, out):
    settings = json.loads(pathlib.Path(settings_path).read_text(encoding='utf-8-sig'))
    out.mkdir(parents=True, exist_ok=True)
    pak = pathlib.Path(game) / 'citadel/pak01_dir.vpk'
    stock = {inner: out / ('stock_' + inner.rsplit('/', 1)[1]) for inner in (LAYOUT, SCRIPT_TEMPLATE, STYLE_TEMPLATE)}
    for inner, path in stock.items():
        extract(pak, inner, path)
    layout(stock[LAYOUT], out / 'hud.vxml_c', choices(settings, VIEW)['view'])
    code = ''.join((here / 'ui' / name).read_text(encoding='utf-8') for name in ('options.js', 'multiwatch.js'))
    code = code.replace('MW_SETTINGS));', f'{json.dumps(CHOICES)}, {json.dumps(choices(settings))}));')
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
