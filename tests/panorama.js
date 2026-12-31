// panorama.js: just enough of the game's UI system to run ui/multiwatch.js without the game: panels with ids, classes, attributes, events and
// children, a clock, and the answers of the patched client. No layout and no drawing: what really shows up is seen in the game only.
const world = { now: 0, queue: [], keys: {}, commands: [], messages: [], activated: [], mouse: [0, 0], tooltip: '', scale: 4 / 3 };
class Panel {
    constructor(type, parent, id = '', options = {}) {
        Object.assign(this, { type, parent, id, children: [], classes: new Set(), attributes: {}, events: {}, visible: true, text: '', valid: true, hover: false, size: [100, 30], at: { x: 0, y: 0 } });
        this.style = new Proxy({}, { set: (all, name, value) => {
            const part = /^(margin|padding|border)(Left|Top|Right|Bottom)|^uiScale[XYZ]$|^(horizontal|vertical)Align$|^[xyz]$/.test(name);     // the game: "we don't support unset of alias alone"
            if (value === '' || value === undefined || value === null && part || /NaN|undefined|Infinity/.test(String(value))) throw new Error('style ' + name + ' = ' + value);
            if (name === 'visibility' && value === null) throw new Error('visibility = null: the game leaves it as it was, use visible');
            all[name] = value; return true;
        } });
        for (const [name, value] of Object.entries(options)) if (name === 'class') this.AddClass(value); else this[name] = value;
        if (parent) parent.children.push(this);
        if (type === 'Citadel_AbilityHUDPanels') for (const part of ['unit_target_container', 'lock_on_container', 'button_hints_container', 'gun', 'dash', 'progress', 'progress']) new Panel('Panel', this, part);
        if (type === 'CitadelHudSoulAPContainer') for (const part of ['hudGoldContainer', 'PlayerLevelContainer']) new Panel('Panel', this, part);
    }
    get actualuiscale_x() { return world.scale; }
    get actualuiscale_y() { return world.scale; }
    get actuallayoutwidth() { return this.size[0]; }
    get actuallayoutheight() { return this.size[1]; }
    all() { return this.children.flatMap((c) => [c, ...c.all()]); }
    IsValid() { return this.valid; }
    GetParent() { return this.parent; }
    GetChild(i) { return this.children[i] || null; }
    GetChildCount() { return this.children.length; }
    Children() { if (!this.valid) throw new Error('this panel is gone'); return [...this.children]; }
    FindChildTraverse(id) { return this.all().find((p) => p.id === id) || null; }
    FindChildrenWithClassTraverse(name) { return this.all().filter((p) => p.classes.has(name)); }
    AddClass(names) { for (const name of names.split(' ')) if (name) this.classes.add(name); }
    RemoveClass(name) { this.classes.delete(name); }
    SetHasClass(name, on) { if (typeof on !== 'boolean') throw new Error('class ' + name + ': ' + on); if (on) this.classes.add(name); else this.classes.delete(name); }
    BHasClass(name) { return this.classes.has(name); }
    get paneltype() { return this.type; }
    SetDialogVariable(name, value) { (this.variables ||= {})[name] = value; }
    SetAttributeInt(name, value) { if (!Number.isInteger(value)) throw new Error('attribute ' + name + ': ' + value); this.attributes[name] = value; }
    GetAttributeInt(name, other) { return name in this.attributes ? this.attributes[name] : other; }
    SetAttributeString(name, value) {
        this.attributes[name] = String(value);
        if (name === 'mw_goto') $.Schedule(0.05, () => { this.attributes.mw_eye = value; });        // the camera of this view goes there
    }
    GetAttributeString(name, other) { return name in this.attributes ? this.attributes[name] : other; }
    SetPanelEvent(name, fn) { if (typeof fn !== 'function') throw new Error('event ' + name); this.events[name] = fn; }
    ClearPanelEvent(name) { delete this.events[name]; }
    DeleteAsync() { this.valid = false; this.all().forEach((p) => { p.valid = false; }); if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
    GetPositionWithinWindow() { return this.at; }
    SetParent(p) { this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = p; p.children.push(this); }
    MoveChildBefore(child, other) { this.children = this.children.filter((c) => c !== child); this.children.splice(this.children.indexOf(other), 0, child); }
    MoveChildAfter(child, other) { this.children = this.children.filter((c) => c !== child); this.children.splice(this.children.indexOf(other) + 1, 0, child); }
    BHasHoverStyle() { return this.hover; }
    BHasKeyFocus() { return false; }
    SetValueNoEvents(value) { this.value = value; }
}
const hud = new Panel('CitadelHud', null, 'Hud'), core = new Panel('Panel', hud, '', { class: 'HudCore' });
for (const id of ['CitadelHudDamageReport', 'PingIndicator', 'gameplay_hud_alive', 'minimap_persp', 'cursor_mode', 'ToastManager', 'TopBar', 'HudEventIndicatorsPanel', 'CitadelHudGameAnnouncements', 'stunned_screen_effect', 'LowHealthWarning']) new Panel('Panel', core, id).hittest = true;
new Panel('Panel', new Panel('Panel', new Panel('Panel', core, 'spectate_bar'), 'SpectateTopBar'), 'spectate_target');
const ground = new Panel('Panel', hud, 'MwBack'), watchBox = new Panel('Panel', hud, 'MwBox'), root = new Panel('Panel', hud, 'MwRoot'), front = new Panel('Panel', hud, 'MwFront');
hud.size = root.size = [2560, 1440];
for (let k = 0; k < 6; k++) { const view = new Panel('Panel', new Panel('Panel', root, 'MwWindow' + k, { class: 'MwWindow' }), 'MwView'); if (k) new Panel('Panel', view, 'MwMonitor'); }
const menu = new Panel('Panel', new Panel('Panel', hud, 'EscapeMenu'), 'SubOptions');
new Panel('Panel', menu, '', { class: 'SettingsRow' });
['TeamFriendly', 'TeamEnemy'].forEach((team, t) => {        // players 1 to 6 and 7 to 12, left to right
    const list = new Panel('Panel', new Panel('Panel', hud.FindChildTraverse('TopBar'), team), 'PlayersContainer');
    for (let i = 0; i < 6; i++) {
        const n = t * 6 + i + 1, card = new Panel('Panel', list, '');
        card.SetAttributeInt('mw_slot', n);
        card.size = [130, 165]; card.at = { x: 346 + (n - 1) * 150, y: 11 };
        for (const [name, text] of [['HeroName', 'Hero ' + n], ['PlayerName', 'Name ' + n], ['SoulsValue', n + 'k'], ['RespawnTimer', '0:0' + n % 10]]) new Panel('Label', card, name, { class: name }).text = text;
        new Panel('CitadelHeroBadge', card, 'HeroBadge').heroid = n;
    }
});
[['TeamScoreFriendly', 1080], ['TeamScoreEnemy', 1287]].forEach(([id, x]) => { const bar = new Panel('Panel', hud.FindChildTraverse('TopBar'), id); bar.size = [193, 44]; bar.at = { x, y: 71 }; const box = new Panel('Panel', bar, '', { class: 'ScoreContainer' }); new Panel('Label', box, '', { class: 'ScoreLabel' }); new Panel('Panel', box, '', { class: 'TeamIcon' }); });      // the souls of the teams
['RejuvenatorFriendly', 'RejuvenatorEnemy'].forEach((id) => new Panel('Panel', hud.FindChildTraverse('TopBar'), id));
const own = new Panel('CitadelHudAbilities', hud.FindChildTraverse('gameplay_hud_alive'), 'hud_signature');      // of the game's own picture
own.size = [560, 130]; own.at = { x: 1000, y: 1250 };
hud.AddClass('joined_team replay_playback');
Object.assign(root.attributes, { mw_blocked: 0, mw_main: 1, mw_players: 0xfff, mw_time: 10000, mw_saved: '-' });

globalThis.$ = {
    GetContextPanel: () => hud,
    CreatePanel: (type, parent, id, options) => new Panel(type, parent, id, options),
    Schedule: (seconds, fn) => { world.queue.push({ at: world.now + Math.max(seconds, 0.02), fn }); },      // 0: at the next frame
    Msg: (text) => { world.messages.push(text); },
    Localize: (name) => 'Text of ' + name,
    HTMLEscape: (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'),
    MousePosition: () => world.mouse,
    RegisterKeyBind: (panel, key, fn) => { world.keys[key.slice(4)] = fn; },
    DispatchEvent: (name, a, b) => {
        if (name === 'UIShowTextTooltip') world.tooltip = b;
        if (name === 'Activated') world.activated.push(a.id);
        if (name !== 'CitadelConCommand') return;
        world.commands.push(a);
        const [command, n] = a.split(' ');
        if (command === 'spec_player') {            // no dead players in the main view: the game shows nobody for a moment and then somebody else
            const gone = hud.all().some((p) => p.attributes.mw_slot === Number(n) && p.BHasClass('Dead'));
            $.Schedule(0.05, () => { root.attributes.mw_main = gone ? 0 : Number(n); });
            if (gone) $.Schedule(1.3, () => { root.attributes.mw_main = 6; });
        }
        if (a === 'spec_mode 4') $.Schedule(0.05, () => { root.attributes.mw_main = 0; });       // the game's free camera
        if (command === 'spec_goto') $.Schedule(0.05, () => { root.children[0].attributes.mw_eye = a.slice(10); });
        if (command === 'hud_free_cursor') root.attributes.mw_cursor = Number(n);
    },
};

// for the tests
function wait(seconds) {                        // the clock runs, and with it the loops of the script
    const end = world.now + seconds;
    for (;;) {
        const next = world.queue.reduce((a, b) => (a && a.at <= b.at ? a : b), null);
        if (!next || next.at > end) break;
        world.queue.splice(world.queue.indexOf(next), 1);
        world.now = next.at;
        next.fn();
    }
    world.now = end;
    if (world.messages.length) throw new Error(world.messages.join('\n'));
}
const find = (id, k) => (k === undefined ? hud : root.children[k]).FindChildTraverse(id);
function fire(panel, event = 'onactivate') {
    while (panel && !panel.events[event]) panel = panel.GetParent();              // a parent gets what its child has no use for
    if (!panel) throw new Error('nothing to do for ' + event);
    if (panel.type === 'ToggleButton') panel.checked = !panel.checked;
    panel.events[event](); wait(0.3);
}
const press = (id, k, event) => fire(find(id, k), event);
const pick = (n, event) => fire(front.FindChildrenWithClassTraverse('MwPick')[n - 1], event);      // the button below the portrait of player n
const key = (name) => { world.keys[name](); wait(0.3); };
const game = (n) => { root.attributes.mw_request = n; wait(0.3); };             // a console command, see multiwatch.js
function pull(panel, dx, dy) {                  // hold the mouse on a panel, move, let go; in units of a screen 1080 high
    panel.hover = true; world.mouse = [1000, 1000];
    panel.events.onmousedown(); wait(0.1);
    world.mouse = [1000 + dx * world.scale, 1000 + dy * world.scale]; panel.hover = false; wait(0.1);
    panel.events.onmouseup(); wait(0.1);
}
const px = (text) => text.split(' ').map(parseFloat);
const views = () => root.children.map((w, k) => ({ k, w })).filter(({ w }) => w.BHasClass('MwOn')).map(({ k, w }) => ({ k, player: w.GetAttributeInt('mw_want', 0),
    place: [...px(w.style.position).slice(0, 2), ...px(w.style.width), ...px(w.style.height)].map((n) => Math.round(n * 100) / 100), active: w.BHasClass('MwActive') }));
const players = () => views().map((v) => v.player);
const wanted = () => root.children.map((w) => w.GetAttributeInt('mw_want', 0));
const notice = () => front.BHasClass('MwTelling') ? find('MwNotice').GetChild(0).text : '';
