"""The pictures, name signs and typefaces of the dock. They come from the Deadlock that is installed on this computer; none of them is part of
Multiwatch. What the game does not have (another version, or no game folder given) is missing, and the page shows words in its place."""
import json, re, struct, sys, threading, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
import kv3, vpkx

PARTS = {                                                                       # name in the page: picture in the game, below panorama/images/
    'room': 'buttons/temp_background_environment.png', 'paper': 'textures/paper_panel_bg_01.png',
    'coin': 'hud/top_bar/coin_background.svg', 'shield': 'hud/top_bar/coin_background_selected.svg',
    'button': 'buttons/button_border.psd', 'button-full': 'buttons/button_border_fill.psd',
    'switch': 'buttons/switch_background.svg', 'switch-on': 'buttons/switch_handle_on.svg', 'switch-off': 'buttons/switch_handle_off.svg',
    'sound': 'icons/icon_sound_on.svg', 'camera': 'control_icons/move.png', 'cross': 'icons/icon_x.svg',
    'plus': 'control_icons/plus.png', 'crown': 'icons/icon_crown.svg', 'copy': 'icons/icon_copy.svg', 'check': 'control_icons/check.png',
    # the drawing of the overlay: the same pictures as in the preview in the game
    'still': 'buttons/temp_preview_panel_subtitles.png', 'around': 'buttons/temp_preview_panel_reticle.png', 'soul': 'hud/icons/icon_soul.svg',
    'dagger': 'hud/abilities/haze/haze_sleep_dagger.psd', 'smoke': 'hud/abilities/haze/haze_smoke_bomb.psd',
    'fixation': 'hud/abilities/haze/haze_fixation.psd', 'flurry': 'hud/abilities/haze/haze_bullet_flurry.psd',
    'weaponry': 'upgrades/mods_weapon/base_weaponry.psd', 'cannon': 'upgrades/mods_weapon/glass_cannon.psd',
    'booster': 'upgrades/mods_armor/healing_booster.psd', 'armor': 'upgrades/mods_armor/advanced_armor.psd', 'strike': 'upgrades/mods_armor/phantom_strike.psd',
    'charge': 'upgrades/mods_tech/extra_charge.psd', 'tech': 'upgrades/mods_tech/advanced_tech.psd', 'recharge': 'upgrades/mods_tech/rapid_recharge.psd',
    'rejuvenator': 'hud/icons/rejuvenator.svg', 'powerup': 'hud/icons/powerup_gun.svg',
    'west': 'icons/arrow_west.svg', 'east': 'icons/arrow_east.svg', 'swap': 'hud/zipline/icon_swap_request.svg', 'eye': 'icons/icon_eye.svg',
    'diagonal': 'icons/arrow_diagonal.svg', 'gear': 'icons/icon_gear.svg'}
FONTS = {'pulp': 'valvepulp-bold.ttf', 'radiance': 'radiance-regular.otf', 'radiance-bold': 'radiance-semibold.otf'}
HERO = {'face': 'm_strIconImageSmall', 'card': 'm_strIconHeroCard', 'sign': 'm_strLogoImageEnglish'}


def inside(picture):
    """where the game's archive keeps a picture: heroes/kali_sm.psd is panorama/images/heroes/kali_sm_psd.vtex_c"""
    name, _, kind = picture.replace('file://{images}/', '').rpartition('.')
    return f'panorama/images/{name}.vsvg_c' if kind == 'svg' else f'panorama/images/{name}_{kind}.vtex_c'


def content(data):
    """(start, end) of the part of a game file that holds its content"""
    first, count = struct.unpack_from('<II', data, 8)
    for at in range(8 + first, 8 + first + 12 * count, 12):
        if data[at:at + 4] == b'DATA':
            offset, size = struct.unpack_from('<II', data, at + 4)
            return at + 4 + offset, at + 4 + offset + size
    raise ValueError('a file without content')


def png(width, height, pixels):
    """a PNG file from pixels as the game keeps them: blue, green, red, opacity"""
    colors, line = bytearray(pixels), width * 4
    colors[0::4], colors[2::4] = pixels[2::4], pixels[0::4]
    part = lambda name, body: struct.pack('>I', len(body)) + name + body + struct.pack('>I', zlib.crc32(name + body))
    lines = b''.join(b'\0' + colors[at:at + line] for at in range(0, line * height, line))
    return (b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(lines)) + part(b'IEND', b''))


def picture(data):
    """(type, file for a browser) from a picture of the game"""
    start, end = content(data)
    drawing = re.search(rb'<svg.*</svg>', data[start:end], re.S)
    if drawing:
        return 'image/svg+xml', drawing[0]
    width, height, _, layout = struct.unpack_from('<HHHB', data, start + 20)
    pixels, size = data[end:], width * height * 4
    for kind, mark in (('image/png', b'\x89PNG'), ('image/jpeg', b'\xff\xd8')):
        if pixels.startswith(mark):                                             # already such a file
            return kind, pixels
    if layout != 28 or not 0 < size <= len(pixels):
        raise ValueError(f'a picture of kind {layout}')
    return 'image/png', png(width, height, pixels[-size:])                      # the smaller versions, if there are any, stand before the full one


class Art:
    """answers the addresses /art/…: `heroes`, `hero/<hero>/face|card|sign`, `part/<name>`, `font/<name>`"""
    def __init__(self, game):
        self.game, self.lock, self.places, self.files, self.ready = Path(game) / 'citadel' if game else None, threading.Lock(), {}, {}, {}

    def get(self, address):
        """(type, content), or None if there is no such thing"""
        with self.lock:
            if self.game and not self.files:
                self.files = {**{f'font/{name}': self.game / 'panorama/fonts' / file for name, file in FONTS.items()},
                              **{f'part/{name}': inside(file) for name, file in PARTS.items()}}
                self.attempt(self.look)
            if address not in self.ready and address in self.files:             # only what is on the list: an address never becomes a path
                self.attempt(self.fetch, address)
            return self.ready.get(address)

    @staticmethod
    def attempt(work, *what):
        try:
            work(*what)
        except (OSError, LookupError, ValueError, struct.error, zlib.error) as problem:
            print('Not available:', *what, repr(problem), file=sys.stderr)

    def look(self):
        """takes half a second, so only when a page asks for the first time"""
        self.places = {name: place for name, *place in vpkx.entries(str(self.game / 'pak01_dir.vpk')) if name.startswith(('panorama/images/', 'scripts/heroes.'))}
        names, data = {}, self.read('scripts/heroes.vdata_c')
        heroes = {key[5:]: hero for key, hero in kv3.read(data[slice(*content(data))]).items() if key.startswith('hero_') and isinstance(hero, dict)}
        for key, hero in heroes.items():
            self.files.update({f'hero/{key}/{kind}': inside(hero[field]) for kind, field in HERO.items() if inside(hero.get(field) or '.') in self.places})
        for file in sorted((self.game / 'resource/localization/citadel_gc_hero_names').glob('*.txt')):       # the game writes the name in its own language; #|mp|# is a mark for its grammar
            text = file.read_bytes()
            for key, name in re.findall(r'"hero_(\w+?)(?::n)?"\s+"(?:#\|\w+\|#)?([^"]+)"', text.decode('utf-16' if text[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig', 'replace')):
                if f'hero/{key}/face' in self.files:
                    names[name.strip()] = key, '#%02x%02x%02x' % tuple(heroes[key].get('m_colorUI', (128, 128, 128))[:3])
        self.ready['heroes'] = 'application/json', json.dumps(names, ensure_ascii=False).encode()

    def read(self, name):
        archive, offset, size, start, base = self.places[name]
        with open(self.game / ('pak01_dir.vpk' if archive == 0x7FFF else f'pak01_{archive:03d}.vpk'), 'rb') as file:
            file.seek(offset + (base if archive == 0x7FFF else 0))
            return start + file.read(size)

    def fetch(self, address):
        file = self.files[address]
        self.ready[address] = (f'font/{file.suffix[1:]}', file.read_bytes()) if isinstance(file, Path) else picture(self.read(file))
