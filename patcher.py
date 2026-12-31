"""patcher.py: puts the compiled native/multiwatch.obj into a copy of the game's client.dll.

Every address is looked up in the DLL itself (class names, strings, field names, a few byte patterns), so the same code fits several
game versions. If anything is not found exactly as expected, PatchError is raised and nothing is written.

  python patcher.py <stock client.dll> [<output dll>]     without an output file it only checks and lists what it found
"""
import hashlib, re, struct, sys
from pathlib import Path

OBJ = Path(__file__).resolve().parent / 'native/multiwatch.obj'


class PatchError(Exception):
    pass


def need(ok, what):
    if not ok:
        raise PatchError(what)


def u16(b, at): return struct.unpack_from('<H', b, at)[0]
def u32(b, at): return struct.unpack_from('<I', b, at)[0]
def i32(b, at): return struct.unpack_from('<i', b, at)[0]
def u64(b, at): return struct.unpack_from('<Q', b, at)[0]
def align(n, a): return (n + a - 1) // a * a


def pattern(text):
    return re.compile(b''.join(b'.' if x == '??' else re.escape(bytes.fromhex(x)) for x in text.split()), re.S)


class Image:
    """client.dll as it lies in memory; all positions are offsets from its first byte (RVAs)."""

    def __init__(self, data):
        pe = u32(data, 0x3c)
        need(data[:2] == b'MZ' and data[pe:pe + 6] == b'PE\0\0\x64\x86', 'not a 64-bit DLL')
        self.head, self.opt = pe + 4, pe + 24                                   # file positions of the two headers
        self.table = self.opt + u16(data, self.head + 16)                       # ... and of the section table
        self.base = u64(data, self.opt + 24)
        self.section_align, self.file_align = u32(data, self.opt + 32), u32(data, self.opt + 36)
        # name, size in memory, RVA, size in the file, position in the file
        self.sections = [struct.unpack_from('<8sIIII', data, self.table + 40 * i) for i in range(u16(data, self.head + 2))]
        # RVA and size of the tables: 1 imports, 3 functions, 4 signature (a position in the file, not an RVA)
        self.dirs = [struct.unpack_from('<II', data, self.opt + 112 + 8 * i) for i in range(5)]
        mem = bytearray(u32(data, self.opt + 56))
        for _, size, rva, raw_size, raw in self.sections:
            part = data[raw:raw + min(raw_size, size)]
            mem[rva:rva + len(part)] = part
        self.mem = bytes(mem)
        name, size, rva, raw_size, _ = self.sections[0]
        need(name.rstrip(b'\0') == b'.text', 'first section is not .text')
        self.code = (rva, rva + min(size, raw_size))

    def file_pos(self, rva):
        return next(raw + rva - at for _, _, at, raw_size, raw in self.sections if at <= rva < at + raw_size)

    def search(self, text, start=None, end=None):
        start, end = start or self.code[0], end or self.code[1]
        return [m.start() for m in pattern(text).finditer(self.mem, start, end)]

    def one(self, name, text, start=None, end=None):
        hits = self.search(text, start, end)
        need(len(hits) == 1, f'{name}: expected one match, found {len(hits)}')
        return hits[0]

    def target(self, at):               # of the 4-byte relative address at `at`
        return at + 4 + i32(self.mem, at)

    def all(self, needle, step=1):
        at = self.mem.find(needle)
        while at >= 0:
            if at % step == 0:
                yield at
            at = self.mem.find(needle, at + 1)

    def string(self, text, whole=True):
        hits = [p + 1 for p in self.all(b'\0' + text.encode() + (b'\0' if whole else b''))]
        need(len(hits) == 1, f'string {text!r}: found {len(hits)}')
        return hits[0]

    def vtable(self, cls):              # virtual function table of a class, by its type name
        types = [p - 16 for p in self.all(b'.?AV' + cls.encode() + b'@@\0')]
        need(len(types) == 1, f'class {cls}: found {len(types)}')
        found = []
        for p in self.all(struct.pack('<I', types[0]), 4):
            loc = p - 12
            if loc > 0 and u32(self.mem, loc) == 1 and u32(self.mem, loc + 4) == 0 and u32(self.mem, loc + 20) == loc:
                found += [q + 8 for q in self.all(struct.pack('<Q', self.base + loc), 8)]
        need(len(found) == 1, f'class {cls}: found {len(found)} function tables')
        return found[0]

    def fields(self, name):            # records of the networked/schema fields with this name: {char *name; type; int32 offset; ...}
        return [q for p in self.all(b'\0' + name.encode() + b'\0') for q in self.all(struct.pack('<Q', self.base + p + 1), 8)]

    def field(self, name, beside=None):                 # its offset. Several classes have it: the one whose record is close to the one of "beside"
        found = self.fields(name)
        if beside:
            here = self.fields(beside)
            need(len(here) == 1, f'field {beside}: found {len(here)} records')
            found = [q for q in found if abs(q - here[0]) < 0x2000]
        offsets = {i32(self.mem, q + 16) for q in found}
        need(len(offsets) == 1, f'field {name}: found {sorted(offsets)}')
        return offsets.pop()

    def imported(self, dll, name):
        text = lambda at: self.mem[at:self.mem.index(b'\0', at)]
        entry = self.dirs[1][0]
        while u32(self.mem, entry + 12):                                        # one entry per DLL: names, _, _, DLL name, addresses
            if text(u32(self.mem, entry + 12)).lower() == dll.lower().encode():
                names, slots = u32(self.mem, entry), u32(self.mem, entry + 16)
                while u64(self.mem, names):
                    if not u64(self.mem, names) >> 63 and text(u64(self.mem, names) + 2) == name.encode():
                        return slots
                    names, slots = names + 8, slots + 8
            entry += 20
        raise PatchError(f'{dll}!{name} is not imported')


VIEWED = '48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 0F B6 F1 33 C9 E8 ?? ?? ?? ?? 48 8B D8 48 85 C0 74 14 0F B6 80 ?? ?? ?? ?? 3C 02 72 04 ' \
         '3C 03 76 05 40 B7 01 EB 08 40 32 FF 48 85 DB 74 '


def locate(img):
    """symbols (name -> address) for the object file, field offsets, and the places to patch"""
    mem, sym, site = img.mem, {}, {}
    # player number -> player controller; gives the entity list and the entity lookup
    f = img.one('slot_to_controller', '48 83 EC 28 48 8B 05 ?? ?? ?? ?? 48 85 C0 74 1D 85 C9 78 19 3B 48 10 7D 14 8D 51 01 48 8B 0D ?? ?? ?? ?? E8 ?? ?? ?? ??')
    sym['game_controller'], sym['game_entities'], sym['game_entity_by_index'] = f, img.target(f + 31), img.target(f + 36)
    # console variables: lea rdx,[name] ; (one more instruction ;) lea rcx,[variable]. The value block hangs off variable+8
    for variable, between in (('spec_track', ''), ('r_farz', '33 C0 '), ('hud_free_cursor', ''), ('r_citadel_upscaling', ''), ('citadel_camera_hero_fov', '48 89 44 24 28 '),
                              ('sensitivity', '48 89 44 24 28 '), ('m_yaw', '33 C0 '), ('zoom_sensitivity_ratio', '48 89 44 24 28 '), ('mouse_inverty', ''),
                              ('citadel_camera_pitch_inverted', ''), ('citadel_observer_roaming_speed', '?? ' * 95)):
        name = img.string(variable)
        regs = [m for m in img.search(f'48 8D 15 ?? ?? ?? ?? {between}48 8D 0D ?? ?? ?? ??') if img.target(m + 3) == name]
        need(len(regs) == 1, f'{variable} registration: found {len(regs)}')
        sym['game_' + variable] = img.target(regs[0] + 10 + len(between.split())) + 8
    # UI engine: loaded 1Ah bytes before its well-known error text is
    name = img.string("Can't call Panorama Symbol constructor outside panorama.dll", whole=False)
    uses = [m for m in img.search('48 8D 0D ?? ?? ?? ??') if img.target(m + 3) == name]
    need(uses and all(mem[m - 26:m - 23] == b'\x48\x8b\x0d' for m in uses), 'UI engine: unexpected code')
    engines = {img.target(m - 23) for m in uses}
    need(len(engines) == 1, 'UI engine: more than one candidate')
    sym['game_ui'] = engines.pop()
    # the per-frame HUD update and the call to it
    f = img.one('HUD update caller', '40 57 48 83 EC 60 48 83 3D ?? ?? ?? ?? 00 48 8B F9 0F 84 ?? ?? ?? ??')
    hud = img.target(f + 9) + 1                                                 # cmp [HUD],0 has one more byte after the address
    call = f + 0xD9
    need(mem[call] == 0xE8 and mem[call - 7:call - 4] == b'\x48\x8b\x0d' and img.target(call - 4) == hud, 'HUD update call: unexpected code')
    site['hud_call'] = call
    sym['game_hud_update'] = img.target(call + 1)
    # the two "pawn of the player being watched" functions
    site['viewed'] = [img.one('viewed pawn A', VIEWED + '6C'), img.one('viewed pawn B', VIEWED + '6B')]
    # health numbers: the HUD update calls them for its own health panel (mov rcx,[hud+..] ; call), and they ask for the watched pawn first
    f = [img.target(m + 8) for m in img.search('48 8B 8E ?? ?? 00 00 E8 ?? ?? ?? ??', sym['game_hud_update'], sym['game_hud_update'] + 0x4000)]
    f = {t for t in f if any(img.target(m + 3) == site['viewed'][0] for m in img.search('B1 01 E8 ?? ?? ?? ??', t, t + 0x40))}
    need(len(f) == 1, f'health numbers: found {len(f)}')
    sym['game_health_labels'] = f.pop()
    f = img.one('health numbers -> local controller', '33 C9 E8 ?? ?? ?? ?? 48 85 C0', sym['game_health_labels'], sym['game_health_labels'] + 0x30)
    sym['game_local_controller'] = img.target(f + 3)
    img.one('local controller', '33 C0 83 F9 FF 0F 44 C8 48 63 C1 48 8D 0D ?? ?? ?? ?? 48 8B 04 C1 C3', sym['game_local_controller'], sym['game_local_controller'] + 23)
    # HUD panels' per-frame callback thunk
    site['tick'] = img.one('tick thunk', '48 8B C1 48 8B 49 08 48 FF 60 10 CC CC CC CC CC')
    # function table entries
    sym['slot_event'] = img.vtable('CCitadelHudUtils') + 8
    sym['slot_camera'] = img.vtable('CCitadel_UI_MonitorPanel') + 0x2A8
    sym['slot_place'] = img.vtable('CCitadel_Hud_Health') + 0x40
    sym['slot_listener'] = img.vtable('CSource2Client') + 0x1A0
    for key in ('event', 'camera', 'place', 'listener'):
        site[key] = sym.pop('slot_' + key)
        sym['game_' + key] = u64(mem, site[key]) - img.base
        need(img.code[0] <= sym['game_' + key] < img.code[1], f'{key}: table entry is not code')
    need(mem[sym['game_camera']:][:5] == b'\x48\x89\x5c\x24\x08', 'camera: unexpected code')
    # where the sound is heard from: begins with the place and the angles of the main view
    f = sym['game_listener']
    img.one('listener', '48 89 5C 24 08 57 48 83 EC 20 41 8B C8 41 8B D8 48 8B FA E8 ?? ?? ?? ?? 8B CB F2 0F 10 00 F2 0F 11 07 8B 40 08 89 47 08 '
            'E8 ?? ?? ?? ?? 8B CB F2 0F 10 00 F2 0F 11 47 0C 8B 40 08 89 47 14', f, f + 0x3E)
    sym['game_view_origin'], sym['game_view_angles'] = img.target(f + 0x14), img.target(f + 0x29)
    need(all(img.code[0] <= sym[key] < img.code[1] for key in ('game_view_origin', 'game_view_angles')), 'listener: calls something that is not code')
    # the sounds of hits given and taken are made for the watched player only. Playing what was collected: xor ecx,ecx ; call local controller ;
    # mov cl,1 ; mov r14,rax ; call viewed pawn ; mov rsi,rax ; test rax,rax ; ... ; call handle of ; cmp [rax],ebx (whose sounds these are)
    f = img.one('hit sounds', '33 C9 E8 ?? ?? ?? ?? B1 01 4C 8B F0 E8 ?? ?? ?? ?? 48 8B F0 48 85 C0 74 ?? 48 8D 94 24 ?? ?? ?? ?? 48 8B C8 E8 ?? ?? ?? ?? 39 18 74')
    name = img.string('CCitadelAudioLimiter::PlayAllSounds')
    need(any(img.target(r + 3) == name for r in img.search('48 8D 0D ?? ?? ?? ??', f - 0x100, f)), 'hit sounds: another function')
    need(img.target(f + 3) == sym['game_local_controller'] and img.target(f + 13) == site['viewed'][0], 'hit sounds: does not ask for the viewed pawn')
    # ... collecting them. Message about damage: mov cl,1 ; call viewed pawn ; test rax,rax ; jz out ; cmp rax,rbp (who hit) ; jne out ; cmp esi,3 (how)
    # Its sound: mov cl,1 ; mov ebx,edx (who was hit) ; call viewed pawn ; ... ; mov rbp,rax ; call entity ; mov r14,rax ; test rax,rax ; jz out
    # Shots that arrive: cmp [rcx],0 (name) ; jz out ; mov cl,1 ; call viewed pawn ; test rax,rax ; jz ok ; cmp rax,rbx (who shot) ; je ok ; ... own team: out
    given = [img.one('hits given: ' + what, pattern) + at for what, pattern, at in (
        ('message', 'B1 01 E8 ?? ?? ?? ?? 48 85 C0 0F 84 ?? ?? ?? ?? 48 3B C5 0F 85 ?? ?? ?? ?? 83 FE 03', 2),
        ('sound', 'B1 01 8B DA E8 ?? ?? ?? ?? 48 8B 0D ?? ?? ?? ?? 8B D3 48 8B E8 E8 ?? ?? ?? ?? 4C 8B F0 48 85 C0 0F 84', 4),
        ('shots', '80 39 00 0F 84 ?? ?? ?? ?? B1 01 E8 ?? ?? ?? ?? 48 85 C0 74 ?? 48 3B C3 74', 11))]
    need(all(img.target(at + 1) == site['viewed'][0] for at in given), 'hits given: does not ask for the viewed pawn')
    # ... and those the server sends for certain players only (start, stop, stop by number, set a value, set fields). mov cl,1 ; mov r14,rdx (message) ;
    # call viewed pawn ; mov rbp,rax ; test rax,rax ; jz out ; lea rcx,[r14+48h] (the players it is for)
    sent = list(img.search('B1 01 4C 8B F2 E8 ?? ?? ?? ?? 48 8B E8 48 85 C0 0F 84 ?? ?? ?? ?? 49 8D 4E 48'))
    need(len(sent) == 5 and all(img.target(r + 6) == site['viewed'][0] for r in sent), 'sounds for certain players: not five places that ask for the viewed pawn')
    site['hits'] = [f + 12, *given, *(r + 5 for r in sent)]
    for name, cls in dict(health='Hud_Health_Container', abilities='Hud_Abilities', passives='Hud_PassiveAbilities', icon='AbilityIcon',
                          souls='Hud_SoulAP_Container', status='StatusEffects', crosshair='AbilityHUDPanels_Container', card='Hud_TopBar_Player').items():
        sym['vt_' + name] = img.vtable('CCitadel_' + cls)
    need(u64(mem, sym['vt_status'] + 0x2a8) == u64(mem, sym['vt_souls'] + 0x2a8), 'status effects: another way of setting their player')
    for name, cls in dict(actives='CActiveAbilitiesMenu', active_icon='CDraggableAbilityIcon', items='CCitadelModsPurchasedPanel',
                          item_icon='CCitadelModIcon').items():
        sym['vt_' + name] = img.vtable(cls)
    # What colours the whole picture, once per frame: add rbx,20h (the first number of events) ; mov r13d,6 ; ... ; movss [rbx+18h],xmm6 ; mov rcx,rsi ; ... ;
    # add rbx,28h ; sub r13,1. It belongs to the one object whose function table has this function as the 22nd.
    f = img.one('effects on the whole picture', '48 83 C3 20 41 BD 06 00 00 00')
    img.one('effects on the whole picture: next one', '48 83 C3 28 49 83 ED 01', f, f + 0x120)
    tables = [p - 21 * 8 for back in range(0x40, 0x90) if mem[f - back - 1] == 0xcc for p in img.all(struct.pack('<Q', img.base + f - back), 8)]
    owners = [p for t in tables for p in img.all(struct.pack('<Q', img.base + t), 8)]
    need(len(owners) == 1, f'effects on the whole picture: found {len(owners)} owners')
    sym['game_effects'] = owners[0]
    # The health bar has its own function for putting its parts in place, which asks for the watched pawn first. Other panels only pass the call on.
    f, plain = sym['game_place'], u64(mem, sym['vt_health'] + 0x40) - img.base
    need(any(img.target(c + 1) == site['viewed'][0] for c in img.search('E8 ?? ?? ?? ??', f, f + 0x40)), 'health bar: does not ask for the viewed pawn')
    need(mem[plain:plain + 10] == bytes.fromhex('48 8B 49 08 48 8B 01 48 FF A0'), 'health bar: unexpected code')
    sym['game_place_plain'] = plain
    # Panels that are updated by a callback for one event of the user interface, once for every picture: lea rdx,[callback] ; mov [rsp+..],rdx ;
    # lea r8,[rsp+..] ; movzx edx,[event] ; mov r9b,1 ; mov [rsp+..],panel ; call [rax+150h]. The effects panel shows which event it is.
    regs = {}
    for m in re.finditer(rb'\x48\x8d\x15(....)\x48\x89(?:.|\x54\x24).\x4c\x8d(?:.|\x44\x24).\x0f\xb7\x15(....)\x41\xb1\x01.{4,7}?\xff\x90\x50\x01\0\0', mem, re.S):
        if img.code[0] <= m.start() < img.code[1]:
            regs.setdefault(img.target(m.start(2)), []).append(m.start(1))
    made = [m for m in img.search('48 8D 05 ?? ?? ?? ??') if img.target(m + 3) == sym['vt_status']]
    each = [event for event, places in regs.items() if len(places) > 25 and any(m < p < m + 0x400 for m in made for p in places)]
    need(len(each) == 1, f'event for every picture: found {len(each)}')
    site['picture'] = [(p, img.target(p)) for p in regs[each[0]]]
    need(all(img.code[0] <= f < img.code[1] and f % 16 == 0 for _, f in site['picture']), 'callbacks for every picture')
    # The constructors of the health and souls panel register a handler for "another player is being watched": lea r8,[handler] ; lea rdx,[event
    # name], and handlers for messages of the server: lea rcx,[handler] ; mov [rsp+20h],rdi (the panel) ; mov [rsp+28h],rcx
    name, tables, site['message'] = img.string('spec_target_updated'), img.search('48 8D 05 ?? ?? ?? ??'), []
    for panel, handler, count in (('health', 'game_health_clear', 2), ('souls', 'game_souls_target', 1)):
        made = [m for m in tables if img.target(m + 3) == sym['vt_' + panel]]
        regs = [r for m in made for r in img.search('4C 8D 05 ?? ?? ?? ?? 48 8D 15 ?? ?? ?? ??', m, m + 0x200) if img.target(r + 10) == name]
        need(len(regs) == 1, f'{panel} panel event: found {len(regs)}')
        sym[handler], site[handler] = img.target(regs[0] + 3), regs[0]
        direct = [r for m in made for r in img.search('48 8D 0D ?? ?? ?? ?? 48 89 7C 24 20 48 89 4C 24 28', m, m + 0x200)]
        need(len(direct) == count, f'{panel} panel messages: found {len(direct)}')
        site['message'] += direct
    # The text in the middle ("Petrified") and the list of effects at the left hear from the server directly, too, when an effect begins:
    # mov [rsi+30h],rdi (the panel) ; lea rax,[handler] ; mov [rsi+38h],rax    and    lea r8,[handler] ; mov [rdi+0B8h],rax
    for cls, code, skip in (('CCitadelHudModifierMessage', '48 89 7E 30 48 8D 05 ?? ?? ?? ?? 48 89 46 38', 4),
                            ('CCitadel_Hud_Modifiers', '4C 8D 05 ?? ?? ?? ?? 48 89 87 B8 00 00 00', 0)):
        vt = img.vtable(cls)
        direct = [r + skip for m in tables if img.target(m + 3) == vt for r in img.search(code, m, m + 0x200)]
        need(len(direct) == 1, f'{cls} messages: found {len(direct)}')
        site['message'] += direct
    # the crosshair panel's handler for that event only sets a mark: make all parts again with the next picture
    made = [m for m in tables if img.target(m + 3) == sym['vt_crosshair']]
    regs = {img.target(r + 3) for m in made for r in img.search('4C 8D 05 ?? ?? ?? ?? 48 8D 15 ?? ?? ?? ??', m, m + 0x200) if img.target(r + 10) == name}
    need(len(regs) == 1, f'crosshair panel event: found {len(regs)}')
    sym['game_crosshair_renew'] = f = regs.pop()
    need(mem[f:f + 2] == b'\xc6\x81' and mem[f + 6:f + 8] == b'\x01\xc3', 'crosshair panel: unexpected code')
    for i, m in enumerate(site['message']):
        f = sym[f'game_message{i}'] = img.target(m + 3)
        need(any(img.target(c + 1) == site['viewed'][0] for c in img.search('E8 ?? ?? ?? ??', f, f + 0x150)), f'message {i}: does not ask for the viewed pawn')
    # "Item purchased": the panel with the wanted items registers a handler, lea rcx,[handler] ; mov [rbp-20h],rdi (the panel), which asks for
    # the viewed pawn and at its end makes the notice: mov rcx,rsi ; mov [rsp+80h],eax ; call
    name, vt = img.string('UserMsg_ItemPurchaseNotification'), img.vtable('CCitadel_Hud_Quickbuy')
    regs = [r for m in tables if img.target(m + 3) == vt for r in img.search('48 8D 0D ?? ?? ?? ?? 48 89 7D', m, m + 0x600)
            if any(img.target(t + 3) == name for t in img.search('48 8D 05 ?? ?? ?? ??', img.target(r + 3), img.target(r + 3) + 0x60))]
    need(len(regs) == 1, f'purchases: found {len(regs)}')
    site['bought'], f = regs[0], img.target(regs[0] + 3)
    need(any(img.target(c + 1) == site['viewed'][0] for c in img.search('E8 ?? ?? ?? ??', f, f + 0x90)), 'purchases: does not ask for the viewed pawn')
    site['toast'] = img.one('notice of a purchase', '48 8B CE 89 84 24 ?? ?? ?? ?? E8 ?? ?? ?? ?? FF D3', f, f + 0x120) + 10
    sym['game_bought'], sym['game_toast'] = f, img.target(site['toast'] + 1)
    # the health panel's handler for that event only jumps to "forget the numbers", as its handler for "new hero" does at its end
    clear, f = sym['game_health_clear'], sym['game_message0']
    need(mem[clear] == 0xE9 and any(img.target(j + 1) == img.target(clear + 1) for j in img.search('E9 ?? ?? ?? ??', f, f + 0x200)), 'health panel event: unexpected code')
    # level panel: its update function starts with the player number it is set to (-1 = the player being watched)
    sym['vt_level'] = img.vtable('CCitadelPlayerLevelPanel')
    f = u64(mem, sym['vt_level'] + 0x1C8) - img.base
    need(mem[f:f + 3] == b'\x33\xd2\xe9', 'level panel update: unexpected code')
    level = img.one('level panel update', '8B 89 ?? ?? ?? ?? 83 F9 FF 74', img.target(f + 3), img.target(f + 3) + 0x30)
    # "development only" check on console variables and commands; jne -> jmp makes spec_track usable
    site['unhide'] = [m + 4 for m in img.search('82 42 08 13 75 0D 48 B8 02 00 00 00 01 00 00 00') + img.search('82 42 08 13 75 0D 48 B9 02 00 00 00 01 00 00 00')]
    need(len(site['unhide']) == 2, f"console check: found {len(site['unhide'])}")
    # Whether the mouse pointer is shown: hud_free_cursor, which the key for it switches, but never with the free camera that a spectator
    # starts with. jne -> jmp: with that camera too, so that the window can be used there
    f = img.one('mouse pointer', '40 53 48 83 EC 20 33 C9 E8 ?? ?? ?? ?? 48 8B D8 48 85 C0 74 25 48 8B 00 48 8B CB FF 90 ?? ?? ?? ?? 84 C0 74 15 48 8B CB E8 ?? ?? ?? ?? '
                '83 F8 04 75 08 32 C0 48 83 C4 20 5B C3 48 8B 05 ?? ?? ?? ?? 83 78 58 00 0F 9F C0')
    need(img.target(f + 0x3D) == sym['game_hud_free_cursor'], 'mouse pointer: another console variable')
    sym['game_cursor'], site['cursor'] = f, f + 0x30
    # Stamina: how much of it has come back is worked out at the end of every player's own update, but only for the watched player: cmp rax,rdi ;
    # jne +0Ch ; lea rcx,[player.abilities] ; call refresh. Without the jne the game does it for all players
    f = img.one('stamina', 'E8 ?? ?? ?? ?? 48 3B C7 75 0C 48 8D 8F ?? ?? 00 00 E8 ?? ?? ?? ??')
    need(img.target(f + 1) == site['viewed'][0], 'stamina: does not ask for the viewed pawn')
    refresh = img.target(f + 18)
    img.one('stamina: refresh', '48 8D 8B ' + struct.pack('<I', img.field('m_ResourceStamina')).hex(' '), refresh, refresh + 0x60)
    site['stamina'] = f + 8
    sym['game_image'] = 0
    for name in ('CreateFileW', 'ReadFile', 'WriteFile', 'CloseHandle', 'GetModuleFileNameW', 'GetModuleHandleA', 'GetProcAddress'):
        sym['imp_' + name] = img.imported('KERNEL32.dll', name)
    sym['imp_Plat_FloatTime'] = img.imported('tier0.dll', 'Plat_FloatTime')
    f = img.one('top-bar card', '40 57 48 81 EC 60 01 00 00 48 8B F9 8B 89 ?? ?? ?? ?? 83 F9 FF')
    offsets = [img.field(n) for n in ('m_pGameSceneNode', 'm_vecAbsOrigin', 'm_angClientCamera', 'm_flCrouchFraction', 'm_hHeroPawn', 'm_lifeState',
                                      'm_angEyeAngles', 'm_iTeamNum')]
    offsets += [img.field('m_CCitadelAbilityComponent', 'm_angClientCamera'), img.field('m_vecAbilities'), img.field('m_nSubclassID')]
    offsets += [i32(mem, f + 14), i32(mem, level + 2)]
    need(all(0 < o < 0x8000 for o in offsets), f'field offsets look wrong: {offsets}')
    # The game's minimap asks the watched pawn for a modifier without checking that it has any. The camera of a spectator has none, and
    # for a moment during a change of player the game can take that camera for the watched pawn: it then crashes, also without this patch.
    site['minimap'] = img.one('minimap', '48 85 C0 74 ?? 48 8B 98 ' + struct.pack('<I', img.field('m_pModifierProp')).hex(' '))
    # The game keeps a list of the models it has to update. Threads that write to it at the same time take the same place in it and leave a
    # hole with an old pointer behind, which crashes the game later, also without this patch. Three pieces of code write to the list:
    # (start, bytes to move, end, bytes to move)
    add = img.one('model list: add', '40 55 41 57 48 83 EC 28 48 8B EA 48 8B D1 4C 63 55 54')
    remove = img.one('model list: remove', '4C 63 52 54 4C 8B C2')
    many = img.one('model list: add many', '4C 89 6C 24 28 4C 8D 05 ?? ?? ?? ?? 0F 1F 00 41 F7 87 84 00 00 00')
    site['list'] = [(add, 8, img.one('model list: end of add', '48 83 C4 28 41 5F 5D C3', add, add + 0x200), 8),
                    (remove, 7, img.one('model list: end of remove', '4C 89 05 ?? ?? ?? ?? C3', remove, remove + 0x100), 8),
                    (many, 5, img.one('model list: end of add many', '0F 8C ?? ?? ?? ?? 4C 8B 6C 24 28', many, many + 0x200) + 6, 5)]
    # Each piece has one way in and one way out; a second way out would leave the list locked for good. So the code must be exactly the code
    # that was checked for this, apart from the addresses in it
    for (first, _, last, n), addresses, known in zip(site['list'], ((130, 160, 237), (13, 147, 173, 184, 190, 201), (8, 137, 167, 238, 272)),
                                                     ('775dee4f5a250565', 'bbff169841e31348', '236c1d5acc55a9b0')):
        code = bytearray(mem[first:last + n])
        for i in addresses:
            code[i:i + 4] = bytes(4)
        need(hashlib.sha1(code).hexdigest()[:16] == known, 'the code of the model list has changed')
    # where the game makes the view of a monitor: create_view(.., "Game Monitor Panel View", .., world (r15), .., visibility data (r12 = 0), ..)
    f = img.one('monitor view', '4C 8D 05 ?? ?? ?? ?? 4C 89 64 24 40 48 8D 4C 24 60 48 89 4C 24 38 48 8D 15 ?? ?? ?? ?? 48 8B 0D ?? ?? ?? ?? '
                '4C 89 7C 24 30 48 89 44 24 28 48 8D 85 20 03 00 00 48 89 44 24 20 FF D3')
    need(img.target(f + 3) == img.string('Game Monitor Panel View'), 'monitor view: another name')
    for text in ('48 8B F9', 'E8 ?? ?? ?? ?? 4C 8B F8', '45 33 E4', '0F 28 47 20 48 8D 8D 20 03 00 00'):    # rdi = monitor, r15 = world, r12 = 0, camera at rdi + 20h
        img.one(f'monitor view: {text}', text, f - 0x400, f)
    site['view'] = f + 7
    # Split screen, the main picture's place: the set-up of the main view asks a function for x, y, width and height. lea r9,[view.width] ;
    # lea r8,[view.y] ; mov [rsp+20h],r14 (view.height) ; lea rdx,[view.x] ; mov [rsp+..],ecx ; call
    f = img.one('main view', '4C 8D 8D ?? ?? ?? ?? 4C 8D 85 ?? ?? ?? ?? 4C 89 74 24 20 48 8D 95 ?? ?? ?? ?? 89 8C 24 ?? ?? ?? ?? E8 ?? ?? ?? ??')
    x = i32(mem, f + 22)
    need((i32(mem, f + 10), i32(mem, f + 3)) == (x + 8, x + 16), 'main view: unexpected order of the fields')
    site['viewport'], sym['game_viewport'] = f + 33, img.target(f + 34)
    # its last step: movss [view.aspect],xmm0 ; mulss xmm0,[0.75] ; movaps xmm1,xmm0 ; movss xmm0,[view.fov] ; call widen ; [view.fov] = result
    f = img.one("main view's field of view", 'F3 0F 11 85 ?? ?? ?? ?? F3 0F 59 05 ?? ?? ?? ?? 0F 28 C8 F3 0F 10 85 ?? ?? ?? ?? E8 ?? ?? ?? ??', f, f + 0x200)
    need((i32(mem, f + 4), i32(mem, f + 23)) == (x + 0xB0, x + 0x74), 'main view: unexpected place of the field of view')
    site['widen'], sym['game_widen'] = f + 27, img.target(f + 28)
    for name, field in (('scaled width', x + 12), ('scaled height', x + 20)):      # mov [view.scaled_..],eax between the two calls; mw_widen changes them
        img.one(f'main view: {name}', '89 85 ' + struct.pack('<i', field).hex(' '), site['viewport'], site['widen'])
    # and the matrices "point of the world -> place on the screen" of the main view: three of them side by side (world -> view, view ->
    # projection, world -> projection) and a fourth on the stack; everything in the HUD that follows something in the world uses the third
    f = img.one('main view matrices', '4C 8D 0D ?? ?? ?? ?? 48 89 44 24 28 4C 8D 05 ?? ?? ?? ?? 48 8D 05 ?? ?? ?? ?? 49 8D 56 10 48 89 44 24 20 E8 ?? ?? ?? ??')
    x = img.target(f + 15)
    need((img.target(f + 3), img.target(f + 22)) == (x + 64, x + 128), 'main view matrices: unexpected order')
    site['matrices'], sym['game_matrices'] = f + 35, img.target(f + 36)
    # and what stands behind something else: mov edx,"size of the small depth picture" ; .. ; width * factor, height * factor ; .. ; call (values, name, size)
    f = img.one('main view, what is hidden', 'BA 82 56 0D 43 0F 10 4D ?? 0F 5B C0 0F 5B D2 F3 0F 59 C6 F3 0F 59 D6 F3 0F 10 C8 0F C6 C9 E1 F3 0F 10 CA 0F C6 C9 E1 '
                '0F 11 4D ?? 66 0F 7F 4D ?? E8 ?? ?? ?? ??')
    site['lookup'], sym['game_lookup'] = f + 48, img.target(f + 49)
    for name in 'viewport', 'widen', 'matrices', 'lookup':
        need(img.code[0] <= sym['game_' + name] < img.code[1], f'main view: the call for the {name} leads out of the code')
    return sym, offsets, site


class Coff:
    """the parts of a COFF object file that a tiny linker needs"""

    def __init__(self, b):
        machine, nsec, _, symtab, nsym, _, _ = struct.unpack_from('<HHIIIHH', b)
        need(machine == 0x8664, 'object file is not x64')
        strings = symtab + nsym * 18
        text = lambda at: b[at:b.index(b'\0', at)].decode()
        self.sections, self.symbols = [None], []
        for i in range(nsec):
            raw, _, _, size, ptr, relptr, _, nrel, _, flags = struct.unpack_from('<8sIIIIIIHHI', b, 20 + i * 40)
            name = raw.rstrip(b'\0').decode()
            if name[0] == '/':
                name = text(strings + int(name[1:]))
            rel = [struct.unpack_from('<IIH', b, relptr + k * 10) for k in range(nrel)]
            self.sections.append(dict(name=name, size=size, rel=rel, align=1 << max((flags >> 20 & 15) - 1, 0),
                                      data=bytes(size) if flags & 0x80 else b[ptr:ptr + size]))
        i = 0
        while i < nsym:
            raw, value, sec, _, _, aux = struct.unpack_from('<8sIhHBB', b, symtab + i * 18)
            name = text(strings + u32(raw, 4)) if raw[:4] == bytes(4) else raw.rstrip(b'\0').decode()
            self.symbols += [(name, value, sec)] + [None] * aux
            i += 1 + aux


def patch(data, obj=None):
    """returns the patched DLL"""
    img = Image(data)
    sym, offsets, site = locate(img)
    obj = Coff(obj or OBJ.read_bytes())
    out, falign, salign = bytearray(data), img.file_align, img.section_align
    table = img.table + 40 * len(img.sections)
    need(table + 3 * 40 <= min(s[4] for s in img.sections if s[3]) and not any(data[table:table + 120]), 'no room for new sections')
    signature, size = img.dirs[4]
    if signature and signature + size == len(out):
        del out[signature:]                                                     # it no longer fits a changed file
    # sort the object's sections into three new DLL sections: code + constants, data, function table (.pdata)
    groups = {'code': [], 'data': [], 'pdata': []}
    for s in obj.sections[1:]:
        n = s['name'].split('$')[0]
        if n in ('.text', '.rdata', '.xdata'): groups['code'].append(s)
        elif n in ('.data', '.bss'): groups['data'].append(s)
        elif n == '.pdata': groups['pdata'].append(s)
        else: need(n in ('.drectve', '.chks64', '.debug', '.voltbl'), f'unexpected section {n} in object file')
    at = align(len(img.mem), salign)
    start = {}
    room = 64 * (len(site['viewed']) + 2 + 2 * len(site['list'])) + 16 * len(site['picture'])      # hooks written below, in front of the compiled code
    for key, extra in (('code', room), ('data', 64)):                           # data: the lock of the model list
        start[key] = at
        at += extra
        for s in groups[key]:
            at = s['at'] = align(at, s['align'])
            at += s['size']
        end = at
        start[key + '_size'], at = end - start[key], align(end, salign)
    # hooks for the two viewed-pawn functions:  if (mw_override_thread == this thread) return mw_override_pawn; else run the original
    stub = [start['code'] + 64 * i for i in range(len(site['viewed']))]
    sym['game_viewed_pawn'] = stub[0] + 24
    sym['game_entry'] = u32(data, img.opt + 16)
    where = {}
    for s in obj.symbols:
        if s and s[2] > 0 and 'at' in obj.sections[s[2]]:
            where[s[0]] = obj.sections[s[2]]['at'] + s[1]

    def address(index):
        name, value, sec = obj.symbols[index]
        if sec > 0:
            need('at' in obj.sections[sec], f'{name} is in a skipped section')
            return obj.sections[sec]['at'] + value
        need(name in sym, f'object file needs unknown symbol {name}')
        return sym[name]

    def linked(s, at):
        b = bytearray(s['data'])
        for off, index, kind in s['rel']:
            need(kind in (3, 4, 5, 6, 7, 8, 9), f"relocation type {kind} in {s['name']}")
            rva = address(index)
            struct.pack_into('<i', b, off, i32(b, off) + (rva if kind == 3 else rva - (at + off + 4 + kind - 4)))
        return bytes(b)

    blob = {}
    for key in ('code', 'data'):
        blob[key] = bytearray(start[key + '_size'])
        for s in groups[key]:
            blob[key][s['at'] - start[key]:s['at'] - start[key] + s['size']] = linked(s, s['at'])
    struct.pack_into(f'<{len(offsets)}i', blob['data'], where['mw_offsets'] - start['data'], *offsets)
    for entry, here in zip(site['viewed'], stub):
        first = img.mem[entry:entry + 5]
        code = bytes.fromhex('658B042548000000') + b'\x3b\x05' + struct.pack('<i', where['mw_override_thread'] - (here + 14))   # mov eax,gs:[48h] ; cmp eax,[thread]
        code += b'\x75\x08' + b'\x48\x8b\x05' + struct.pack('<i', where['mw_override_pawn'] - (here + 23)) + b'\xc3'            # jne +8 ; mov rax,[pawn] ; ret
        need(len(code) == 24, 'hook size')
        code += first + b'\xe9' + struct.pack('<i', entry + 5 - (here + 34))                                                    # original start ; jmp back
        blob['code'][here - start['code']:here - start['code'] + len(code)] = code
    # the minimap's missing check:  if (pawn && (modifiers = pawn->m_pModifierProp)) go on; else as without a pawn
    entry, here = site['minimap'], start['code'] + 64 * len(site['viewed'])
    none = entry + 5 + struct.unpack_from('<b', img.mem, entry + 4)[0]
    code = img.mem[entry:entry + 3] + b'\x0f\x84' + struct.pack('<i', none - (here + 9)) + img.mem[entry + 5:entry + 12]       # test rax,rax ; je none ; mov rbx,[rax+..]
    code += b'\x48\x85\xdb\x0f\x84' + struct.pack('<i', none - (here + 25)) + b'\xe9' + struct.pack('<i', entry + 12 - (here + 30))   # test rbx,rbx ; je none ; jmp back
    need(len(code) == 30, 'minimap check size')
    blob['code'][here - start['code']:here - start['code'] + len(code)] = code
    # the callbacks for every picture:  mw_picture(panel, .., .., callback)
    pictures = []
    for i, (place, callback) in enumerate(site['picture']):
        front = start['code'] + room - 64 - 16 * (i + 1)                          # the last 64 bytes are those of "view"
        code = b'\x4c\x8d\x0d' + struct.pack('<i', callback - (front + 7)) + b'\xe9' + struct.pack('<i', where['mw_picture'] - (front + 12))    # lea r9,[callback] ; jmp
        blob['code'][front - start['code']:front - start['code'] + len(code)] = code
        pictures.append((place, front))
    # the model list: one thread at a time. [lock] is 1 while a thread is at work there, [lock + 4] counts how often another one had to wait.
    # (No unwind data for these hooks: they call nothing, and nothing in them can fail.)
    lock, locks = start['data'], []
    for i, (first, n, last, k) in enumerate(site['list']):
        a = start['code'] + 64 * (len(site['viewed']) + 1 + 2 * i)
        b = a + 64
        to = lambda rva, end: struct.pack('<i', rva - end)
        code = b'\xb8\1\0\0\0\x87\x05' + to(lock, a + 11) + b'\x85\xc0\x74\x14'                           # again: mov eax,1 ; xchg eax,[lock] ; test eax,eax ; je free
        code += b'\xf0\xff\x05' + to(lock + 4, a + 22)                                                    # lock inc [lock + 4]
        code += b'\xf3\x90\x83\x3d' + to(lock, a + 31) + b'\0\x75\xf5\xeb\xdd'                            # wait: pause ; cmp [lock],0 ; jne wait ; jmp again
        code += img.mem[first:first + n] + b'\xe9' + to(first + n, a + 40 + n)                            # free: original start ; jmp back
        moved, done = img.mem[last:last + k], b''
        if moved[:3] == b'\x4c\x89\x05':                                                                 # mov [rip+..],r8 ; ret
            done, moved = moved[:3] + to(img.target(last + 3), b + 7), moved[7:]
        done += b'\xc7\x05' + to(lock, b + len(done) + 10) + bytes(4) + moved                            # mov [lock],0 ; original end
        if moved[-1] != 0xc3:
            done += b'\xe9' + to(last + k, b + len(done) + 5)
        for place, made in ((a, code), (b, done)):
            need(len(made) <= 64, 'model list hook size')
            blob['code'][place - start['code']:place - start['code'] + len(made)] = made
        locks += [(first, n, a), (last, k, b)]
    # the second view's visibility data:  mov [rsp+40h],r12  ->  call hook:  [rsp+40h] = mw_visible(monitor + 20h, world), rax, r8 and r9 stay as they are
    view = start['code'] + room - 64
    code = bytes.fromhex('50 4150 4151 4883EC20 488D4F20 498BD7 E8') + struct.pack('<i', where['mw_visible'] - (view + 21))
    code += bytes.fromhex('4889842480000000 4883C420 4159 4158 58 C3 CC')                                      # the end in the form Windows knows
    need(len(code) == 40, 'monitor view hook size')
    code += bytes.fromhex('01090400 0932 0590 0380 0100')                                                      # its unwind data: 20h bytes, r9, r8, rax
    blob['code'][view - start['code']:view - start['code'] + len(code)] = code
    # function table: a full copy of the game's plus our entries (our code lies behind the game's, so it stays sorted)
    old, size = img.dirs[3]
    entries = [linked(s, 0)[i:i + 12] for s in groups['pdata'] for i in range(0, s['size'], 12)]
    entries.append(struct.pack('<III', view, view + 39, view + 40))
    entries.sort(key=lambda e: u32(e, 0))
    pdata = bytearray(img.mem[old:old + size])
    need(size % 12 == 0 and u32(pdata, len(pdata) - 12) < u32(entries[0], 0), 'function table is not as expected')
    start['pdata'], blob['pdata'] = at, pdata + b''.join(entries)
    # patches in existing sections
    def write(rva, new):
        off = img.file_pos(rva)
        out[off:off + len(new)] = new
    jump = lambda src, dst: struct.pack('<i', dst - (src + 5))
    write(site['hud_call'] + 1, jump(site['hud_call'], where['mw_frame']))
    write(site['tick'], b'\xe9' + jump(site['tick'], where['mw_tick']))
    for place, front in pictures:
        write(place, struct.pack('<i', front - (place + 4)))
    write(entry, b'\xe9' + jump(entry, here) + b'\x90' * 7)
    for old_code, n, new_code in locks:
        write(old_code, b'\xe9' + jump(old_code, new_code) + b'\x90' * (n - 5))
    for entry, here in zip(site['viewed'], stub):
        write(entry, b'\xe9' + jump(entry, here))
    write(site['view'], b'\xe8' + jump(site['view'], view))
    for key in ('viewport', 'widen', 'matrices', 'lookup'):
        write(site[key], b'\xe8' + jump(site[key], where['mw_' + key]))
    for at in site['hits']:
        write(at, b'\xe8' + jump(at, where['mw_hits']))
    for key in ('health_clear', 'souls_target'):
        write(site['game_' + key] + 3, struct.pack('<i', where['mw_' + key] - (site['game_' + key] + 7)))
    for i, a in enumerate(site['message']):
        write(a + 3, struct.pack('<i', where[f'mw_message{i}'] - (a + 7)))
    write(site['bought'] + 3, struct.pack('<i', where['mw_bought'] - (site['bought'] + 7)))
    write(site['toast'], b'\xe8' + jump(site['toast'], where['mw_toast']))
    for key in ('event', 'camera', 'place', 'listener'):
        write(site[key], struct.pack('<Q', img.base + where['mw_' + key]))
    for a in site['unhide'] + [site['cursor']]:
        write(a, b'\xeb')
    write(site['stamina'], b'\x90\x90')
    # new sections
    for i, (key, name, flags) in enumerate((('code', b'.mwtext', 0x60000020), ('data', b'.mwdata', 0xC0000040), ('pdata', b'.mwpdata', 0x40000040))):
        out += bytes(align(len(out), falign) - len(out))
        raw = align(len(blob[key]), falign)
        struct.pack_into('<8sIIIIIIHHI', out, table + 40 * i, name, len(blob[key]), start[key], raw, len(out), 0, 0, 0, 0, flags)
        out += blob[key] + bytes(raw - len(blob[key]))
    struct.pack_into('<H', out, img.head + 2, len(img.sections) + 3)
    struct.pack_into('<I', out, img.opt + 16, where['mw_entry'])                                                  # entry point
    struct.pack_into('<I', out, img.opt + 56, align(start['pdata'] + len(blob['pdata']), salign))                 # SizeOfImage
    struct.pack_into('<I', out, img.opt + 64, 0)                                                                  # CheckSum
    struct.pack_into('<II', out, img.opt + 112 + 8 * 3, start['pdata'], len(blob['pdata']))
    struct.pack_into('<II', out, img.opt + 112 + 8 * 4, 0, 0)
    return bytes(out)


def patch_server(data):
    """returns server.dll with two hidden settings switched on. The computer that hosts a match uses this file, nobody else. Without
    citadel_always_transmit_abilities the match tells a spectator only about the abilities of the player in the main view, and without
    citadel_match_intro_force_enabled its clock starts at the moment the first person joins instead of after a countdown."""
    img = Image(data)
    out = bytearray(data)
    for setting in ('citadel_always_transmit_abilities', 'citadel_match_intro_force_enabled'):
        name = img.mem.find(b'\0%s\0' % setting.encode()) + 1
        uses = [m for m in img.search('48 8D 15') if name and img.target(m + 3) == name]                # lea rdx, name
        need(len(uses) == 1, f'server.dll: {setting} not found')
        need(img.mem[uses[0] - 5:uses[0]] == bytes.fromhex('C644243700'), f'server.dll: {setting} is registered differently')
        out[img.file_pos(uses[0] - 1)] = 1                                               # its value at the start
    return bytes(out)


def check_scenesystem(data):
    """returns scenesystem.dll as it is, after a look at where a scene keeps the visibility data of its map (mw_visible reads it there)"""
    img = Image(data)
    img.one('scenesystem.dll: visibility data of a scene', '48 89 51 30 48 85 D2 75 0B 48 8D 05 ?? ?? ?? ?? 48 89 41 30')
    return data


def patch_engine(data):
    """returns engine2.dll without Steam Cloud for the user's settings. The game keeps them in local files and also in two files that Steam
    shares between all copies of the game, so without this a setting changed in the second game would reach the normal one. A dedicated
    server skips the shared files; the four places that ask "is this a dedicated server?" now always take that way."""
    img = Image(data)
    cloud = [img.mem.find(b'Tried to %s clouded file, but we don\'t have Steam' % w) for w in (b'read', b'write')]
    steam = img.imported('steam_api64.dll', 'SteamInternal_ContextInit')
    need(min(cloud) > 0 and steam, 'engine2.dll: the code for Steam Cloud not found')
    places = []
    for at in img.search('E8 ?? ?? ?? ?? 84 C0 0F 85 ?? ?? ?? ?? 48 8D 0D ?? ?? ?? ?? FF 15'):          # if (dedicated()) goto local; if (!SteamRemoteStorage()) ...
        if img.target(at + 22) == steam:
            places += [(cloud.index(img.target(m + 3)), img.target(at + 1), at + 7) for m in img.search('4C 8D 05', at, at + 0x70) if img.target(m + 3) in cloud][:1]
    need(sorted(p[0] for p in places) == [0, 1, 1, 1] and len({p[1] for p in places}) == 1, 'engine2.dll: the code for Steam Cloud has changed')
    # the second view asks the map what can be seen from a place (mw_visible); these are the two functions for it
    for number, code in ((8, '488BC44889581855 4881EC70020000 F30F1002 488BEA'), (16, '488B4110 4C8BC9 498D4808 4885C0 7423')):
        at, code = u64(img.mem, img.vtable('CPVS') + 8 * number) - img.base, bytes.fromhex(code)
        need(img.mem[at:at + len(code)] == code, 'engine2.dll: the visibility data of maps has changed')
    out = bytearray(data)
    for _, _, at in places:
        out[img.file_pos(at):img.file_pos(at) + 2] = b'\x90\xE9'                          # jne -> nop, jmp
    return bytes(out)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    stock = Path(sys.argv[1]).read_bytes()
    text = lambda v: f'{v:x}' if isinstance(v, int) else ' '.join(map(text, v))
    try:
        s, o, w = locate(Image(stock))
        for k, v in {**s, **w}.items():
            print(f'{k:22}', text(v))
        print('field offsets         ', text(o))
        if len(sys.argv) > 2:
            new = patch(stock)
            with open(sys.argv[2], 'xb') as f:                                  # never over a file, least of all the original
                f.write(new)
            print('written', sys.argv[2])
    except PatchError as e:
        raise SystemExit(f'cannot patch this client.dll: {e}')
    except FileExistsError:
        raise SystemExit(f'{sys.argv[2]} is already there, so nothing was written')
