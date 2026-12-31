"""A stand-in for the game, to look at the dock without one:  python tests/fake_game.py

It starts the dock and shows it an invented match, which does what the buttons say. The page is http://127.0.0.1:8790/; Ctrl+C ends both.
--odd gives the players the strangest names; all other options go to dock.py, for example --port 8800."""
import argparse, json, mmap, os, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build

MEMORY = r'Local\DeadlockMultiwatchFake'                                        # not the memory of the real game
HEROES = ['Abrams', 'Lady Geist', 'Haze', 'Mo & Krill', 'Seven', 'Wraith', 'Infernus', 'Grey Talon', 'Ivy', 'McGinnis', 'Vindicta', 'Pocket']
NAMES = ['tallowick', 'Mrs. Pepper', 'nightshift', 'Oskar 77', 'lowtide', 'quietstorm', 'Benno', 'the_long_way_home', 'ivory', 'Captain Biscuit', 'zugzwang', 'pim']
ODD = ['<b>bold</b><img src=x onerror=alert(1)>', '</script><script>alert(1)</script>', 'W' * 32, '\u202egnp.exe', 'Z\u0351\u036b\u0343\u034c\u0321' * 6, '\U0001f468\u200d\U0001f469\u200d\U0001f467 family', '',
       ' ', 'مرحبا بالعالم', '名前' * 12, '"\'`${1}', 'two\nlines']
plain = lambda rules: {name.replace('_', ''): rule for name, rule in rules.items()}               # the names as they stand in an order
LOOK = plain(build.SETUPS['look'])
OPTIONS = plain({name: build.CHOICES['window'][name] for name in ('buttons', 'guide')} | {'team_' + name: build.CHOICES['teams'][name] for name in ('names', 'logos')})
RATES = [144, 113, 88, 71, 62, 38]                # frames per second with one to six views
WHOLE, HALVES, SMALL = [0, 0, 240, 240], [[0, 0, 120, 240], [120, 0, 120, 240]], [[176, 10 + 66 * i, 56, 56] for i in range(3)] + [[8, 142, 56, 56], [8, 76, 56, 56]]
SETUPS = [('Side by side', 'F5', 'equal', HALVES), ('Two small windows', 'F6', 'windows', [WHOLE] + SMALL[:2]),
          ('Main view and two', 'F7', 'main', [[0, 0, 160, 240], [160, 0, 80, 120], [160, 120, 80, 120]]),
          ('Four parts', 'F8', 'equal', [[x, y, 120, 120] for y in (0, 120) for x in (0, 120)]), ('Six parts', '', 'equal', [[x, y, 80, 120] for y in (0, 120) for x in (0, 80, 160)])]
STYLES = [(style['name'], plain(style['look'])) for style in build.choices({})['styles']]


def styled(look, scope):
    """all values of a ready-made look for all scenes, a scene or a view, which has no spectator box"""
    return {name: look.get(name, rule['default']) for name, rule in LOOK.items() if name not in ('box', 'objectives') or scope in ('all', 'scene')}


def spelled(digits):
    """the text of a name in an order; one the game would not take is a ValueError"""
    name = bytes.fromhex(digits).decode()
    if name and not re.match(build.NAME, name):
        raise ValueError('not a name')
    return name


class Match:
    def __init__(self, names):
        self.players = [dict(n=n + 1, hero=HEROES[n].upper(), name=names[n], team=n // 6, dead=False) for n in range(12)]
        self.teams = [dict(name='', logo='', game=name) for name in ('The Hidden King', 'The Archmother')]
        self.views = [dict(k=k, player=player, free=0, camera=0) for k, player in enumerate((3, 8, 5, 12, 1, 9))]
        self.setups = [dict(name=name, key=key, views=views, layout=layout, sources=[0] * len(views), look={}, looks=[{} for _ in range(6)]) for name, key, layout, views in SETUPS]
        self.cameras = [dict(n=1, name='Mid boss', key='F12'), dict(n=2, name='Left base', key='')]
        self.all = {name: rule['default'] for name, rule in LOOK.items()}      # the look of all scenes; what a scene has of its own is in it
        self.options = {name: rule['default'] for name, rule in OPTIONS.items()}
        self.before = {}                                                     # the last thickness, for switching on again
        self.state = dict(selected=0, sound=0, sound_active=False, windows=True, clean=False, messages=True, max=6, setup=0, blocked=False)
        self.setup('3')

    # ---- scenes

    scene = property(lambda self: self.setups[self.state['setup'] - 1] if self.state['setup'] else None)
    count = property(lambda self: len(self.places))

    def setup(self, which, number=''):
        now, last = self.state['setup'], len(self.setups)
        if which == 'delete':
            del self.setups[self.index(number)]
            self.state['setup'] = 0
            return
        if which in ('save', 'update'):
            seen = dict(views=self.places, layout=self.layout, sources=[f'c{view["camera"]}' if view['camera'] else 'free' if view['free'] else 0 for view in self.views[:self.count]])
            if which == 'save':
                if last == 12:
                    raise LookupError
                old = self.scene or dict(look={}, looks=[{} for _ in range(6)])
                self.setups.append(dict(seen, name=f'Scene {last + 1}', key='', look=dict(old['look']), looks=[dict(look) for look in old['looks']]))
                self.state['setup'] = last + 1
            else:
                self.setups[self.index(number or now)].update(seen)
                self.state['setup'] = int(number or now)
            return
        chosen = {'next': now % last + 1, 'previous': (now - 2) % last + 1}.get(which) or self.index(which) + 1
        self.state.update(setup=chosen, windows=True)
        self.places, self.layout = self.scene['views'], self.scene['layout']
        if self.state['selected'] >= self.count:
            self.state['selected'] = 0
        for k, source in enumerate(self.scene['sources']):
            if source:
                self.start(k, source)

    def index(self, number):
        return range(len(self.setups))[range(1, len(self.setups) + 1).index(int(number))]

    def start(self, k, source):
        view = self.views[k]
        if source == 'free':
            view.update(free=1, camera=0)
        elif str(source)[0] == 'c':
            view.update(free=1, camera=int(source[1:]))
        else:
            view.update(player=int(source), free=0, camera=0)

    def source(self, view, what):
        k, camera = int(view), what[0] == 'c'
        if self.scene is None or not (int(what[1:]) in [camera['n'] for camera in self.cameras] if camera else 0 <= int(what) <= 12):
            raise LookupError
        self.scene['sources'][k] = what if camera else int(what)
        if what != '0':
            self.start(k, what)

    def setupname(self, number, name=''):
        at = self.index(number)
        self.setups[at]['name'] = spelled(name) or f'Scene {at + 1}'

    # ---- the arrangement

    def arrange(self, layout=None, count=None):
        """the places for so many views"""
        self.layout, count = layout or self.layout, min(6, max(1, count or self.count))
        columns = 1 if count == 1 else 2 if count < 5 else 3
        if self.layout == 'main':
            self.places = [[0, 0, 160 if count > 1 else 240, 240]] + [[160, 240 * i // (count - 1), 80, 240 // (count - 1)] for i in range(count - 1)]
        elif self.layout == 'equal':
            self.places = HALVES if count == 2 else [[240 // columns * (i % columns), 120 * (i // columns), 240 // columns, 240 if count < 3 else 120] for i in range(count)]
        elif self.layout == 'windows':
            self.places = ([WHOLE] + SMALL)[:count]
        else:
            raise LookupError
        if self.state['selected'] >= count:
            self.state['selected'] = 0

    def changed(self):
        """whether the screen is another than the scene in use says"""
        if self.scene is None:
            return False
        starts = [source in (0, view['player'] if not view['free'] else f'c{view["camera"]}' if view['camera'] else 'free') and (source != 0 or not view['free'])
                  for source, view in zip(self.scene['sources'], self.views)]
        return self.places != self.scene['views'] or not all(starts)

    def close(self, k):
        if not 0 < int(k) < self.count:
            raise LookupError
        self.views.append(self.views.pop(int(k)))
        for k, view in enumerate(self.views):
            view['k'] = k
        self.arrange(count=self.count - 1)
        self.state.update(selected=0, sound=0)

    def view(self, k=None):
        return self.views[:self.count][self.state['selected'] if k is None else int(k)]

    def player(self, n, k=None):
        self.view(k).update(player=(int(n) - 1) % 12 + 1, free=0, camera=0)

    def main(self, k):
        a, b = self.views[0], self.view(k)
        for what in 'player', 'free', 'camera':
            a[what], b[what] = b[what], a[what]

    def free(self, k):
        view = self.view(k)
        view.update(free=0 if view['free'] == 2 else 2, camera=0)

    def sound(self, k):
        if k != 'active':
            self.view(k)
        self.state.update({'sound_active': True} if k == 'active' else {'sound_active': False, 'sound': int(k)})

    def select(self, k):
        self.state['selected'] = self.view(k)['k']

    # ---- saved cameras

    def camera(self, which, *more):
        numbers = [camera['n'] for camera in self.cameras]
        if which == 'save':
            number = next(n for n in range(1, 25) if n not in numbers)
            self.cameras = sorted([*self.cameras, dict(n=number, name='', key='')], key=lambda camera: camera['n'])
            self.view(*more).update(free=1, camera=number)
        elif which in ('update', 'delete'):
            number = numbers[numbers.index(int(more[0]))]
            for view in self.views:
                view['camera'] = 0 if view['camera'] == number else view['camera']
            if which == 'delete':
                del self.cameras[numbers.index(number)]
            else:
                self.view(*more[1:]).update(free=1, camera=number)
        else:
            view = self.view(*more)
            at = numbers.index(view['camera']) if view['camera'] else -1 if which == 'next' else 0
            number = numbers[(at + (1 if which == 'next' else -1)) % len(numbers)] if which in ('next', 'previous') else numbers[numbers.index(int(which))]
            view.update(free=1, camera=number)

    def cameraname(self, number, name=''):
        next(camera for camera in self.cameras if camera['n'] == int(number))['name'] = spelled(name) or f'Camera {int(number)}'

    # ---- names and logos

    def team(self, side, name=''):
        self.teams[int(side) - 1]['name'] = spelled(name)

    def logo(self, side, number=''):
        self.teams[int(side) - 1]['logo'] = number

    def swap(self, _):
        a, b = self.teams
        for what in 'name', 'logo':
            a[what], b[what] = b[what], a[what]

    # ---- visuals

    def own(self, scope):
        """what this has of its own: all scenes, the scene in use or one of its views"""
        if scope == 'all':
            return self.all
        if self.scene is None:
            raise LookupError
        return self.scene['look'] if scope == 'scene' else self.scene['looks'][self.view(scope)['k']]

    def seen(self, scope):
        return {**self.all, **({} if scope == 'all' or self.scene is None else self.own('scene')), **({} if scope in ('all', 'scene') else self.own(scope))}

    def value(self, rule, now, word, name):
        values = [True, False] if isinstance(now, bool) else rule.get('values')
        if values:
            names = {True: 'on', False: 'off'}
            return next(v for v in values if names.get(v, str(v).replace('_', '')) == word) if word else values[(values.index(now) + 1) % len(values)]
        if now and isinstance(now, int):
            self.before[name] = now
        value = (0 if now else self.before.get(name) or rule['default'] or round(rule['max'] / 4)) if word == '' else int(word) if isinstance(now, int) else word if word == 'team' else '#' + word.upper()
        if not build.fits(rule, value):
            raise ValueError(word)
        return value

    def wider(self, scope):
        """how it is there without anything of its own"""
        return self.all if scope == 'scene' else self.seen('scene')

    def look(self, scope, name, word=''):
        own, value = self.own(scope), self.value(LOOK[name], self.seen(scope)[name], word, name)
        own[name] = value
        if scope != 'all' and value == self.wider(scope)[name]:
            del own[name]

    def style(self, which, scope='scene'):
        look = (STYLES[int(which) - 1] if which.isdigit() else next(style for style in STYLES if style[0].lower() == which))[1]
        look = styled(look, scope)
        if scope == 'all' or any(self.wider(scope)[name] != value for name, value in look.items()):
            self.own(scope).update(look)
        else:
            self.own(scope).clear()

    def reset(self, scope):
        if scope == 'all':
            raise LookupError
        self.own(scope).clear()

    def set(self, what, word=''):
        if what in LOOK:
            self.look('scene' if self.scene else 'all', what, word)
        else:
            self.options[what] = self.value(OPTIONS[what], self.options[what], word, what)

    def switch(self, name):
        self.state[name] = not self.state[name]

    def do(self, order):
        """carries out an order; like the game it passes over what it does not know, and says so"""
        word, *rest = order.split() or ['']
        player, names = lambda more: self.player(self.view()['player'] + more), [name for name in ('setup', 'setupname', 'source', 'close', 'player', 'main', 'free', 'sound', 'select', 'camera', 'cameraname', 'team', 'logo', 'look', 'style', 'reset', 'set')]
        actions = dict({name: getattr(self, name) for name in names}, teams=self.swap, layout=lambda layout: self.arrange(layout), views=lambda count: self.arrange(count=int(count) + 1),
                       add=lambda: self.arrange(count=self.count + 1), split=lambda: self.arrange('equal' if self.layout == 'windows' else 'windows'), tiles=lambda: self.arrange('equal' if self.layout == 'main' else 'main'),
                       next=lambda: player(1), previous=lambda: player(-1), hud=lambda: self.set('hud'),
                       **{name: lambda name=name: self.switch(name) for name in ('windows', 'clean', 'messages')})
        try:
            actions[word](*rest)
            return True
        except (LookupError, TypeError, ValueError, StopIteration):
            return False

    def screen(self):
        places, scopes = self.places if self.state['windows'] else [WHOLE], ['all', *(['scene', *range(self.count)] if self.scene else [])]
        style = {scope: next((n for n, (_, look) in enumerate(STYLES, 1) if styled(look, scope).items() <= self.seen(scope).items()), 0) for scope in scopes}
        return dict(self.state, players=self.players, views=[dict(view, x=x, y=y, w=w, h=h, fps=RATES[len(places) - 1]) for view, (x, y, w, h) in zip(self.views, places)],
                    setups=[dict({name: setup[name] for name in ('name', 'key', 'views', 'sources')}, fps=[RATES[len(setup['views']) - 1], n == self.state['setup']]) for n, setup in enumerate(self.setups, 1)], changed=self.changed(), cameras=self.cameras,
                    split=self.layout != 'windows', larger=self.layout == 'main', hud=self.seen('scene')['hud'], sound=self.state['selected' if self.state['sound_active'] else 'sound'],
                    options={**self.options, **self.seen('scene')}, look=dict(all=self.all, scene=self.scene['look'] if self.scene else {}, views=self.scene['looks'][:self.count] if self.scene else []),
                    styles=[name for name, _ in STYLES], style=dict(all=style['all'], scene=style.get('scene', 0), views=[style.get(k, 0) for k in range(self.count)]), teams=self.teams, logos=[])


def main(args):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--odd', action='store_true')
    parser.add_argument('--memory', default=MEMORY, help=argparse.SUPPRESS)
    a, others = parser.parse_known_args(args)
    memory = mmap.mmap(-1, 32768, tagname=a.memory)
    numbers, match, written = memoryview(memory)[:44].cast('I'), Match(ODD if a.odd else NAMES), None
    numbers[0] = 0x3144574D
    dock = subprocess.Popen([sys.executable, Path(__file__).resolve().parents[1] / 'dock' / 'dock.py', '--pid', str(os.getpid()), '--memory', a.memory, *others])
    try:
        while dock.poll() is None:
            numbers[1] += 1
            if numbers[2] != numbers[3]:
                number, order = numbers[2], memory[64:4096].split(b'\0')[0].decode('ascii')
                print(order)
                numbers[8] = number
                if numbers[10] == number or not match.do(order):
                    numbers[9] = number
                numbers[3] = number
            for player in match.players:                                        # now and then one of them is dead for a while
                player['dead'] = (int(time.time()) // 4 + player['n'] * 5) % 12 < 2
            state = json.dumps(match.screen(), ensure_ascii=False).encode()
            if state != written:
                numbers[4] += 1
                memory[4096:4096 + len(state)] = written = state
                numbers[5] = len(state)
                numbers[4] += 1
            time.sleep(1 / 60)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main(sys.argv[1:])
