"""A stand-in for the game, to look at the dock without one:  python tests/fake_game.py

It starts the dock and shows it an invented match, which does what the buttons say. The page is http://127.0.0.1:8790/; Ctrl+C ends both.
--odd gives the players the strangest names; all other options go to dock.py, for example --port 8800."""
import argparse, json, mmap, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build

MEMORY = r'Local\DeadlockMultiwatchFake'                                        # not the memory of the real game
HEROES = ['Abrams', 'Lady Geist', 'Haze', 'Mo & Krill', 'Seven', 'Wraith', 'Infernus', 'Grey Talon', 'Ivy', 'McGinnis', 'Vindicta', 'Pocket']
NAMES = ['tallowick', 'Mrs. Pepper', 'nightshift', 'Oskar 77', 'lowtide', 'quietstorm', 'Benno', 'the_long_way_home', 'ivory', 'Captain Biscuit', 'zugzwang', 'pim']
ODD = ['<b>bold</b><img src=x onerror=alert(1)>', '</script><script>alert(1)</script>', 'W' * 32, '\u202egnp.exe', 'Z\u0351\u036b\u0343\u034c\u0321' * 6, '\U0001f468\u200d\U0001f469\u200d\U0001f467 family', '',
       ' ', 'مرحبا بالعالم', '名前' * 12, '"\'`${1}', 'two\nlines']
OPTIONS = {name.replace('_', ''): rule for group in ('window', 'show') for name, rule in build.CHOICES[group].items() if name not in ('open', 'views', 'split', 'tiles', 'x', 'y', 'width', 'sound')}
HALVES, SMALL = [[0, 0, 120, 240], [120, 0, 120, 240]], [[176, 10 + 66 * i, 56, 56] for i in range(3)] + [[8, 142, 56, 56], [8, 76, 56, 56]]
SETUPS = [('Side by side', 'F5', HALVES), ('Two small windows', 'F6', [[0, 0, 240, 240]] + SMALL[:2]), ('Main view and two', 'F7', [[0, 0, 160, 240], [160, 0, 80, 120], [160, 120, 80, 120]]),
          ('Four parts', 'F8', [[x, y, 120, 120] for y in (0, 120) for x in (0, 120)]), ('Six parts', '', [[x, y, 80, 120] for y in (0, 120) for x in (0, 80, 160)])]

LOOKS = build.choices({})['styles']


class Match:
    def __init__(self, names):
        self.players = [dict(n=n + 1, hero=HEROES[n].upper(), name=names[n], team=n // 6, dead=False) for n in range(12)]
        self.views = [dict(k=k, player=player, free=0) for k, player in enumerate((3, 8, 5, 12, 1, 9))]
        self.setups = [dict(name=name, key=key, views=views) for name, key, views in SETUPS]
        self.options = {name: rule['default'] for name, rule in OPTIONS.items()}
        self.own = None                                                      # the look made by hand
        self.before = {}                                                     # the last thickness, for switching on again
        self.state = dict(selected=0, sound=0, windows=True, split=True, larger=True, hud=True, clean=False, messages=True, max=6, setup=0, blocked=False)
        self.setup('3')

    def setup(self, which, number=0):
        if which == 'save' and len(self.setups) < 12:
            self.setups.append(dict(name=f'My setup {len(self.setups) + 1}', key='', views=self.places))
            which = len(self.setups)
        if which == 'update':
            self.setups[int(number) - 1]['views'] = self.places
            which = number
        now, last = self.state['setup'], len(self.setups)
        chosen = {'next': now % last + 1, 'previous': (now - 2) % last + 1}.get(which) or int(which)
        if 0 < chosen <= last:
            self.places = self.setups[chosen - 1]['views']
            self.state.update(setup=chosen, windows=True)

    def arrange(self, count):
        """the places for so many views, as the switches say"""
        columns = 1 if count == 1 else 2 if count < 5 else 3
        if self.state['larger']:
            split = [[0, 0, 160 if count > 1 else 240, 240]] + [[160, 240 * i // (count - 1), 80, 240 // (count - 1)] for i in range(count - 1)]
        else:
            split = [[240 // columns * (i % columns), 240 if count < 3 else 120 * (i // columns), 240 // columns, 240 if count < 3 else 120] for i in range(count)]
            split = HALVES if count == 2 else split
        self.places, self.state['setup'] = split if self.state['split'] else ([[0, 0, 240, 240]] + SMALL)[:count], 0

    def switch(self, name):
        self.state[name] = not self.state[name]
        if name in ('split', 'larger'):
            self.arrange(len(self.places))

    def add(self):
        self.arrange(min(6, len(self.places) + 1))

    def close(self, k):
        if 0 < int(k) < len(self.places):
            self.arrange(len(self.places) - 1)
            closed = self.views.pop(int(k))
            self.views.append(closed)
            for k, view in enumerate(self.views):
                view['k'] = k
            self.state.update(selected=0, sound=0)

    def player(self, n, k=None):
        self.views[self.state['selected'] if k is None else int(k)].update(player=(int(n) - 1) % 12 + 1, free=0)

    def main(self, k):
        a, b = self.views[0], self.views[int(k)]
        a['player'], b['player'] = b['player'], a['player']

    def free(self, k):
        self.views[int(k)]['free'] = 0 if self.views[int(k)]['free'] else 2

    def set(self, what, word=''):
        rule, now = OPTIONS[what], self.screen()['options'][what]
        values = [True, False] if isinstance(now, bool) else rule.get('values')
        if values:
            names = {True: 'on', False: 'off'}
            value = next(v for v in values if names.get(v, str(v).replace('_', '')) == word) if word else values[(values.index(now) + 1) % len(values)]
        else:
            if now and isinstance(now, int):
                self.before[what] = now
            value = (0 if now else self.before.get(what) or rule['default'] or round(rule['max'] / 4)) if word == '' else int(word) if isinstance(now, int) else word if word == 'team' else '#' + word.upper()
        if not build.fits(rule, value):
            raise ValueError(word)
        self.options[what] = value
        if what in ('hud', 'clean', 'messages'):
            self.state[what] = value not in (False, 'none')

    def look(self, n):
        """the options of a ready-made look"""
        given = {name.replace('_', ''): value for part in ('window', 'show') for name, value in LOOKS[n - 1].get(part, {}).items()}
        return {name: given.get(name, rule['default']) for name, rule in OPTIONS.items() if name not in ('hud', 'clean', 'soundfollows', 'guide')}

    def style(self, n):
        now = self.screen()
        if n not in ('0', 'own'):
            chosen = self.look(int(n))
        elif now['own']:
            chosen = self.own if now['style'] else now['options']
        else:
            raise LookupError
        if not now['style']:
            self.own = {name: now['options'][name] for name in self.look(1)}
        self.options.update({name: chosen[name] for name in self.look(1)})
        self.state.update(hud=True, clean=False, messages=chosen['messages'] != 'none')

    def do(self, order):
        """carries out an order; like the game it passes over what it does not know, and says so"""
        word, *rest = order.split() or ['']
        now = self.views[self.state['selected']]['player']
        actions = dict(setup=self.setup, style=self.style, set=self.set, add=self.add, close=self.close, player=self.player, main=self.main, free=self.free,
                       next=lambda: self.player(now + 1), previous=lambda: self.player(now - 1), tiles=lambda: self.switch('larger'),
                       select=lambda k: self.state.update(selected=int(k)), sound=lambda k: self.state.update(sound=int(k)),
                       **{name: lambda name=name: self.switch(name) for name in ('windows', 'split', 'hud', 'clean', 'messages')})
        try:
            actions[word](*rest)
            return True
        except (LookupError, TypeError, ValueError, StopIteration):
            return False

    def screen(self):
        places = self.places if self.state['windows'] else [[0, 0, 240, 240]]
        options = {**self.options, 'hud': self.state['hud'], 'clean': self.state['clean'], 'messages': ('none', 'all')[self.state['messages']]}
        style = next((n for n in range(1, len(LOOKS) + 1) if self.look(n).items() <= options.items()), 0)
        return dict(players=self.players, views=[dict(view, x=x, y=y, w=w, h=h) for view, (x, y, w, h) in zip(self.views, places)], setups=self.setups,
                    options=options, styles=[look['name'] for look in LOOKS], style=style, own=bool(self.own) or not style, **self.state)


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
