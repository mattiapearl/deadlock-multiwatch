// multiwatch.js: more views for the spectator HUD, as windows or as a split screen, and their options panel. build.py puts the settings in
// place of MW_SETTINGS (last line), panels of the game's own HUD in place of MW_STOCK and options.js in front.
//
// View 0 is the game's own main picture, views 1 to 5 are pictures of their own. View n has the panel #MwWindow<n> in #MwRoot; view 0 needs one
// for the title bar and the small HUD that the main picture gets in a split screen. The script talks to the patched client.dll
// (native/multiwatch.c) through attributes, on #MwRoot:
//   mw_request   set by the game for "spec_track -N" (console or key), set back to 0 here:
//                2 open/close all, 3 next player, 4 previous player, 5 swap with the main view, 6 small HUDs on/off, 7 next size, 8 close all,
//                9 options, 10 split screen or windows, 11 one more view, 12 the next view becomes the active one, 13 and 14 next and previous
//                setup, 15 save a setup, 16 free camera, 17 sound of this view, 18 clean picture, 19 messages on/off, 100+n show player n,
//                200+n use setup n
//   mw_blocked   1 while the local player is on a playing team; everything stays hidden then
//   mw_main      player in the main view
//   mw_players   bit n-1 is set when player n has a hero
//   mw_pane      written here: how much of the screen the main picture gets, from the top left corner: width * 256 + height in 1/240; 0 = all
//   mw_time      how long a frame takes, in microseconds
//   mw_cursor    1 while the game shows the mouse pointer for its key J (hud_free_cursor)
//   mw_ctrl      1 while Ctrl is held down
//   mw_save, mw_saved   one line of text the game keeps in cfg/multiwatch_window.txt
//   mw_sound     written here: number of the view whose place the sound is heard from; 0 = the main view, as the game does it
//   mw_docked    not 0 while dock.py runs: its port, + 65536 when it can be reached from other computers
//   mw_order, mw_order_n        an order of the dock and its number; mw_order_done, written here, is the last one that was carried out
//   mw_state, mw_states         written here: what the dock shows, as JSON, and a number that grows with every change of it
// on every #MwWindow<n>:
//   mw_want      written here: number of the player it shows, 0 = none
//   mw_part      written here: the size of its part of a split screen, as in mw_pane; 0 = a window of its own
//   mw_dead      1 while this player is dead
//   mw_team      the player's team
//   mw_free      written here: 0 the camera follows the player, 1 it stands still, 2 it is steered with keys and mouse, 3 the same while the
//                mouse pointer is shown: the mouse turns it only with the right button held down
//   mw_goto      written here: where that camera goes, "x y z pitch yaw"; the game empties it
//   mw_eye       where the camera of this view is now, the same way; also on #MwWindow0, for the main view
// and mw_slot, the player number, on every card of the top bar.
(function (options, stock) {
    'use strict';
    const generation = globalThis.mwGeneration = (globalThis.mwGeneration || 0) + 1;        // running the file again retires the run before
    const hud = $.GetContextPanel(), root = hud.FindChildTraverse('MwRoot'), front = hud.FindChildTraverse('MwFront'), watchBox = hud.FindChildTraverse('MwBox');      // the views; what is on top of them; below them our own box with the watched player
    const { rules, about, chosen, keyName } = options, state = chosen.window;          // state: number, place, size and look of the views
    const BOSS = ['team_friendly_container', 'team_enemy_container', 'team_neutral_container'];
    const BAR = 30, RATIO = 9 / 16, MIN = rules.window.width.min, MAX = rules.window.width.max, SIZES = [480, 640, 800, 960], CANVAS = 1280;
    const TOP = 186, BOTTOM = 60, MAP = 320, MAP_W = 248;   // in a split screen: down to here there are the portraits with our buttons; height of the replay bar, height and width of the map
    const LOW = 40;                             // so few frames a second are worth a warning
    const OPTIONS_W = 480, OPTIONS_H = 644;     // size of the options panel, as in multiwatch.css
    const MINI = { x: 170, y: 46, w: 288, bar: 21 };    // the window in the preview: place and width of its picture, height of its bar
    const ICONS = 's2r://panorama/images/';
    let opened, active;                         // the views besides the main one, in the order of their places; the one that keys and portrait buttons are for
    let top = null, middle = null;              // the game's top bar, and its display of the mid boss or of the objectives of a Street Brawl between the portraits
    let cards = [], picks = [], drag = null, loaded = false, saved = '', ticks = 0;     // ticks: tenths of a second

    const said = {};
    function guard(fn) {                        // an error must never stop the loops or the game's own HUD
        return function () {
            try { return fn.apply(null, arguments); } catch (e) {
                const text = String(e && e.stack || e);
                if (!said[text]) { said[text] = true; $.Msg('[multiwatch] ' + text + '\n'); }
            }
        };
    }
    function every(seconds, fn) {
        (function run() {
            if (globalThis.mwGeneration !== generation || !root.IsValid()) return;
            fn();
            $.Schedule(seconds, run);
        })();
    }
    const read = (name) => root.GetAttributeInt(name, 0);
    const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
    const command = (text) => $.DispatchEvent('CitadelConCommand', text);

    // ---- panels -------------------------------------------------------------------------------------------------------------------
    for (const place of [root, front, watchBox]) for (const old of place.FindChildrenWithClassTraverse('MwMade')) old.DeleteAsync(0);
    function make(type, parent, id, options) {
        options = Object.assign({}, options);
        options.class = 'MwMade ' + (options.class || '');
        return $.CreatePanel(type, parent, id, options);
    }
    const keyed = (text, action) => () => chosen.keys[action] ? text + '  [' + keyName(chosen.keys[action]) + ']' : text;
    function tip(panel, text) {
        panel.SetPanelEvent('onmouseover', () => $.DispatchEvent('UIShowTextTooltip', panel, typeof text === 'function' ? text() : text));
        panel.SetPanelEvent('onmouseout', () => $.DispatchEvent('UIHideTextTooltip', panel));
    }
    function image(parent, cls, file, scaling = 'stretch-to-fit-preserve-aspect') {
        return make('Image', parent, '', { class: cls, src: ICONS + file, scaling, hittest: 'false' });
    }
    function button(parent, id, icon, text, action) {
        const b = make('Button', parent, id, { class: 'MwButton' });
        if (icon) image(b, 'MwIcon', icon);
        b.SetPanelEvent('onactivate', guard(action));
        tip(b, text);
        return b;
    }
    function glyph(parent, sign = 'MwGlyphInner') {         // a screen with a small screen in its corner, or one that is cut in two
        const g = make('Panel', parent, '', { class: 'MwGlyph', hittest: 'false' });
        make('Panel', g, '', { class: sign, hittest: 'false' });
    }
    const costly = (text, action) => () => keyed(text, action)() + '. Every view lowers the frame rate' + (fps() ? ' (now ' + fps() + ' fps)' : '');

    function lens(parent) {                     // a small photo camera, which the game has no picture of
        make('Panel', make('Panel', parent, '', { class: 'MwLens', hittest: 'false' }), '', { class: 'MwLensRing', hittest: 'false' });
    }
    function names(parent, id, hittest) {       // hero and player name
        const p = make('Panel', parent, id, { class: 'MwNames', hittest });
        make('Label', p, '', { class: 'MwHeroName', hittest: 'false' });
        make('Label', p, '', { class: 'MwPlayerName', hittest: 'false' });
        return p;
    }
    const KEYS = { next: 'Next player', previous: 'Previous player', swap: 'Make main view', select: 'Next active view', camera: 'Free camera', sound: 'Sound from here', hud: 'HUD of players', size: 'Next size',
        add: 'One more view', split: 'Split screen', options: 'Options', toggle: 'Open or close' };
    function tools(v, bar) {                    // the buttons of view v; between the first two its name, in the title bar
        const { k } = v, tool = (id, icon, text, action) => button(bar, id, icon, text, () => { choose(v); action(); });
        tool('MwPrev', 'icons/arrow_west.vsvg', keyed('Previous player', 'previous'), () => step(-1, v));
        if (bar === v.bar) v.title = names(bar, 'MwTitle', 'true');
        tool('MwNext', 'icons/arrow_east.vsvg', keyed('Next player', 'next'), () => step(1, v));
        if (k) tool('MwSwap', 'hud/zipline/icon_swap_request.vsvg', keyed('Make this the main view', 'swap'), () => swap(v));
        lens(tool('MwCamera', '', () => keyed(freeOf(v) === 2 ? 'Back to the player' : 'Free camera', 'camera')(), () => toggleFree(v)));
        tool('MwSound', 'icons/icon_sound_on.vsvg', () => keyed(source() === v && v.k ? 'Sound of the main view again' : 'Hear this view', 'sound')(), () => hear(v));
        tool('MwHudButton', 'icons/icon_eye.vsvg', keyed('Show or hide the HUD of the players', 'hud'), toggleHud);
        tool('MwSize', 'icons/arrow_diagonal.vsvg', keyed('Next size', 'size'), () => nextSize(v));
        label(tool('MwMore', '', costly('One more view', 'add'), () => add()), '', '+');
        glyph(tool('MwSplitButton', '', () => (split() ? keyed('Back to windows', 'split') : costly('Split screen', 'split'))(), toggleSplit), 'MwGlyphHalf');
        tool('MwGear', 'icons/icon_gear.vsvg', keyed('Options', 'options'), toggleOptions);
        if (k) button(bar, 'MwClose', 'control_icons/24px/x_close.vsvg', () => opened.length > 1 ? 'Close this view' : keyed('Close', 'toggle')(), () => close(v));
    }
    function keyLine(parent, id, text, act) {   // a key and what it does; a click does the same
        const line = make('Panel', parent, id, { class: 'MwLine', hittest: 'true' });
        line.SetPanelEvent('onactivate', guard(act));
        label(line, '', '').AddClass('MwKeyName');
        label(line, '', text).AddClass('MwKeyText');
        return line;
    }
    function gameKey(parent, action, text) {    // a key of the game itself; the game puts in the one the user has chosen
        const line = make('Panel', parent, action, { class: 'MwLine', hittest: 'false' });
        make('Label', line, '', { class: 'MwGameKey', html: 'true', text: "{g:citadel_binding:'Spectator." + action + "'}", hittest: 'false' });
        label(line, '', text).AddClass('MwKeyText');
    }
    function makeInside(v) {                    // the same once more over the picture, without a background: name, and buttons or a list of the keys
        const all = v.inside = make('Panel', v.win, 'MwInside', { hittest: 'false', hittestchildren: v.view ? 'true' : 'false' });
        v.called = names(all, 'MwCalled', 'false');
        tools(v, make('Panel', all, 'MwTools', { hittest: 'false' }));
        v.list = make('Panel', all, 'MwList', { hittest: 'false' });
        for (const action in KEYS) keyLine(v.list, action, KEYS[action], () => { choose(v); ACTIONS[action](); });
    }

    function makeView(k) {
        const win = root.FindChildTraverse('MwWindow' + k), view = win.FindChildTraverse('MwView');
        const v = { k, win, view, player: 0, free: 0, how: 0, bound: 0, placed: '', dressed: '', flash: 0 };     // bound: the player its HUD was made for
        const picture = make('Panel', view, 'MwPicture', { hittest: 'true' });  // takes the mouse for the picture
        v.small = make('Panel', view, 'MwHud', { class: 'spec_mode player_selected viewing_as_player view_is_in_eye ShowGoldAndAPOnHud', hittest: 'false' });
        v.note = make('Label', view, 'MwNote', { hittest: 'false' });
        make('Panel', view, 'MwMark', { hittest: 'false' });                    // a frame that says for a moment: this is the active view now
        const bar = v.bar = make('Panel', win, 'MwBar', { hittest: 'true' });
        tools(v, bar);
        makeInside(v);
        grab(v, v.title, moveWindow);
        grab(v, picture, moveWindow);
        win.SetPanelEvent('onmousedown', guard(() => choose(v)));               // also on its abilities and items
        win.SetPanelEvent('oncontextmenu', guard(() => { drop(); toggleOptions(); }));
        if (k) for (const [sx, sy, id] of [[-1, -1, 'MwCornerTL'], [1, -1, 'MwCornerTR'], [-1, 1, 'MwCornerBL'], [1, 1, 'MwCornerBR']])
            grab(v, make('Panel', win, id, { class: 'MwCorner', hittest: 'true' }), resizeWindow(sx, sy));
        v.pictures = [view, view.FindChildTraverse('MwMonitor')].filter(Boolean);
        return v;
    }
    const views = Array.from({ length: rules.window.views.max + 1 }, (_, k) => makeView(k));
    opened = [active = views[1]];
    const launcher = button(front, 'MwOpen', '', keyed('Watch a second player', 'toggle'), () => { state.split = false; open(); });
    glyph(launcher);
    const splitter = button(front, 'MwOpenSplit', '', costly('Split screen', 'split'), toggleSplit);
    glyph(splitter, 'MwGlyphHalf');
    const gear = button(front, 'MwEdgeGear', 'icons/icon_gear.vsvg', keyed('Options of the other views', 'options'), toggleOptions);     // while there is no bar

    // The game's own HUD parts once more, for the player in a view: the patched client points everything below #MwWindow<n> at that
    // player. Ids and classes are the stock ones, so the stock styles apply; ui/multiwatch.css only gives them new places.
    function copy(parent, [type, id, attributes, children]) {   // a part of the game's HUD with this version's places for items, see copied() in build.py
        const panel = make(type, parent, id, attributes);
        children.forEach((child) => copy(panel, child));
        return panel;
    }
    function buildAbilities(v) {
        const { small } = v, old = small.FindChildTraverse('AbilitiesContainer');
        if (old) old.DeleteAsync(0);
        const abilities = make('Panel', small, 'AbilitiesContainer', { class: 'abilitiesContainer', hittest: 'false' });
        for (const part of [stock.hud_passive_items, stock.hud_signature, stock.ActiveAbilitiesMenu]) copy(abilities, part);
        v.margins = null;                       // new panels, see makeRoom()
    }
    const BUFFS = ['StatusEffects', 'status_bars', 'hud_aura_modifiers'];       // round pictures and bars in the middle, and what comes from other players at the left
    const MIDDLE = [['Citadel_AbilityHUDPanels', 'MwSight'], ['CitadelModifierMessage', 'MwEffectText']];       // crosshair, stamina and cast bars; "Petrified" and the like
    function buildHud(v) {
        const { small } = v;
        names(small, 'MwName', 'false');
        make('CitadelHudHealthContainer', small, 'health_and_abilities_container');
        buildAbilities(v);
        const stats = make('Panel', small, 'StatsAndModsContainer', { class: 'clamp_width', hittest: 'false' });
        const left = make('Panel', stats, 'LowerLeft', { hittest: 'false' });
        const souls = make('CitadelHudSoulAPContainer', left, 'gold_and_ap_container', { class: 'ShowGoldAndAPOnHud' });
        v.spare = souls.FindChildTraverse('hudGoldContainer');      // unspent souls
        v.level = souls.FindChildTraverse('PlayerLevelContainer');
        const total = make('Panel', left, 'MwWorth', { hittest: 'false' });      // net worth, in its place in a live match, see update()
        make('Panel', total, 'MwWorthIcon');
        v.worth = make('Label', total, 'MwWorthValue');
        make('Label', total, 'MwWorthName').text = 'NET WORTH';
        copy(left, stock.ModsContainer);
        for (const part of BUFFS) Object.assign(copy(small, stock[part]), { hittest: false, hittestchildren: false });      // clicks are for the picture behind them
        for (const [type, id] of MIDDLE) Object.assign(make(type, small, id), { hittest: false, hittestchildren: false });
        placeMiddle(v);
    }
    const sightOf = (v) => v.sight && v.sight.IsValid() ? v.sight : v.sight = v.small.FindChildTraverse('MwSight');

    // ---- players ------------------------------------------------------------------------------------------------------------------
    function text(panel, cls) {
        const found = panel.FindChildrenWithClassTraverse(cls);
        return found.length ? found[0].text || '' : '';
    }
    function soulsOf(card) { const label = card.FindChildTraverse('SoulsValue'); return label && label.text || ''; }
    function put(label, value) { if (label.text !== value) label.text = value; }
    function findCards() {                      // the cards of the top bar, left to right
        const found = [];
        top = hud.FindChildTraverse('TopBar');
        middle = hud.FindChildTraverse('objectives_health_friendly');
        for (const team of ['TeamFriendly', 'TeamEnemy']) {
            const side = top && top.FindChildTraverse(team), list = side && side.FindChildTraverse('PlayersContainer');
            for (const card of list ? list.Children() : []) {
                const n = card.GetAttributeInt('mw_slot', 0);
                if (n > 0) found.push({ n, team, card, x: card.GetPositionWithinWindow().x });
            }
        }
        cards = found.sort((a, b) => a.x - b.x);
        placePickers();
    }
    function placePickers() {                   // a small button below every portrait: show this player in the active view
        cards.forEach((c, i) => {               // they are ours, not the cards' children: our stylesheet does not reach into the cards
            if (!picks[i]) {
                const pick = picks[i] = make('Button', front, '', { class: 'MwButton MwPick' });
                front.MoveChildBefore(pick, launcher);
                glyph(pick);
                pick.SetPanelEvent('onactivate', guard(() => { if (cards[i]) show(cards[i].n); }));
                pick.SetPanelEvent('oncontextmenu', guard(() => { if (cards[i]) add(cards[i].n); }));
                tip(pick, () => keyed('Show in the ' + (state.open && several() ? 'active' : 'second') + ' view', 'player_' + (i + 1))() + '. Right click: in one more view');
            }
            const at = c.card.GetPositionWithinWindow(), scale = root.actualuiscale_x;
            if (!(at.x < 1e5)) return;          // no layout yet
            picks[i].style.position = Math.round((at.x + c.card.actuallayoutwidth / 2) / scale - 15) + 'px ' + Math.round(at.y / scale + 152) + 'px 0px';
        });
        showButtons();
    }
    function showButtons() {                    // the ones below the portraits and the two that open the other views
        const on = ready() && !state.clean && (state.buttons === 'always' || state.buttons === 'pointer' && cursor() || state.buttons === 'ctrl' && holding);
        launcher.visible = splitter.visible = on && !state.open;
        picks.forEach((pick, i) => {
            const c = cards[i], v = c && state.open && viewOf(c.n);
            pick.visible = on && !!c && c.card.IsValid() && c.card.actuallayoutheight > 0;
            pick.SetHasClass('MwChosen', !!v);
            pick.SetHasClass('MwActive', !!v && v === active && several());
        });
    }
    const present = (n) => n > 0 && (read('mw_players') >> (n - 1) & 1) === 1;
    const ready = () => root.GetAttributeInt('mw_blocked', 1) === 0 && hud.BHasClass('joined_team') && read('mw_players') !== 0;   // joined_team: also set for spectators and in replays, not while the team choice is open
    function order() {                          // player numbers in top bar order; plain number order while there is no top bar
        const list = cards.filter((c) => c.card.IsValid()).map((c) => c.n);
        for (let n = 1; n <= 30; n++) if (!list.includes(n)) list.push(n);
        return list.filter(present);
    }

    // ---- actions ------------------------------------------------------------------------------------------------------------------
    const split = () => state.open && state.split;
    const inUse = () => state.open ? [views[0], ...opened] : [views[0]];        // the views in the order of their numbers, 0 is the main one
    const several = () => split() || opened.length > 1 || !active.k;            // then it shows which one is the active one
    const selected = () => state.open ? active : views[0];
    const source = () => state.sound_follows ? selected() : inUse()[state.sound] || views[0];       // the view that is heard
    function fit() {                            // as many views as chosen, and one of them active
        state.views = clamp(Math.round(state.views), 1, rules.window.views.max);
        opened = opened.slice(0, state.views);
        for (const v of views) if (v.k && opened.length < state.views && !opened.includes(v)) { v.player = v.free = 0; opened.push(v); }
        if (!state.open || !inUse().includes(active)) active = opened[0];
        if (state.sound >= inUse().length) state.sound = 0;
    }
    const playerOf = (v) => !v.k ? read('mw_main') : v.free ? 0 : v.player;      // 0: a free camera
    const viewOf = (n) => inUse().find((v) => playerOf(v) === n);
    let asked = 0, askedAt = 0;                 // the player last asked for in the main view (-1: its free camera), and when: the game takes a few pictures to change it
    let awaited = 0;                            // a dead player chosen for the main view, where the game would show somebody else instead: it changes when the player is back
    const dead = (n) => cards.some((c) => c.n === n && c.card.IsValid() && c.card.BHasClass('Dead'));
    function watch(n) {
        awaited = dead(n) && n !== read('mw_main') ? n : 0;
        if (awaited) return tell(waitText());
        asked = n;
        askedAt = ticks;
        command('spec_player ' + n);
    }
    const waitText = () => nameOf(awaited) + ' is dead: the main view changes after the respawn';
    function halt(v) { for (const o of opened) if (o !== v && o.free === 2) o.free = 1; }           // keys and mouse steer no other camera than this view's
    function choose(v) {                        // the keys and the portrait buttons are for this view from now on
        halt(v);
        const other = v !== active;
        active = v;
        if (other || several()) v.flash = ticks + 8;
        refresh();
    }
    function show(n, v = active) {              // player n in this view; if another view has that player already, that one becomes the active one
        if (v.k) state.open = true;
        fit();
        const there = viewOf(n);
        if (there) return choose(there);
        v.free = 0;
        if (v.k) v.player = n; else watch(n);
        refresh();
    }
    function step(direction, v = active) {      // next or previous player, leaving out those on the screen as long as there are others
        const list = order(), main = read('mw_main'), there = inUse().map(playerOf);
        const fit = v.k ? list : list.filter((n) => !dead(n)), others = fit.filter((n) => !there.includes(n)), free = others.length ? others : fit.filter((n) => n !== main);
        let at = list.indexOf(playerOf(v) || v.player);
        if (at < 0) at = direction > 0 ? -1 : list.length;
        for (let i = 0; i < list.length; i++) {
            at = (at + direction + list.length) % list.length;
            if (free.includes(list[at]) || list.length === 1) return show(list[at], v);
        }
    }
    function swap(v = active) {                 // this view becomes the main one: they trade places, with their players or free cameras
        if (!v.k) v = opened[0];
        const main = read('mw_main'), other = playerOf(v), here = eye(v), there = eye(views[0]);
        if (!state.open || !(v.free ? here : present(other))) return;
        if (!v.free && dead(other)) return refuse(nameOf(other) + ' is dead and cannot be in the main view before the respawn');
        if (v.free) film(views[0], 2, here); else watch(other);
        if (!main && !there) return step(1, v); // nothing to trade with, so the view moves on
        if (main) v.player = main;
        film(v, main ? 0 : 1, there);
        refresh();
    }

    // The main view has the game's own free camera (observer mode 4); the other views have one of ours, which can also stand still.
    const eye = (v) => v.win.GetAttributeString('mw_eye', '');                  // where the camera is: "x y z pitch yaw"
    const freeOf = (v) => v.k ? v.free : read('mw_main') ? 0 : 2;
    function film(v, how, at) {                 // 0: the camera follows the player, 1: it stands still, 2: keys and mouse steer it; at: where it goes first
        if (v.k) {
            v.free = how;
            if (how && at) v.win.SetAttributeString('mw_goto', at);
        } else if (how) {
            awaited = 0;
            asked = -1;                                                         // its player may be in another view from now on
            askedAt = ticks;
            command('spec_mode 4');
            if (at) command('spec_goto ' + at);
        } else watch(present(v.player) ? v.player : order()[0]);
    }
    function toggleFree(v = selected()) {
        const how = freeOf(v) === 2 ? 0 : 2;
        if (v !== selected()) choose(v);
        if (v.k && how && freeOf(views[0])) film(views[0], 0);                  // the keys would steer both
        film(v, how);
        if (how) tell('Free camera: W A S D, Shift up, Ctrl down, Space next player, mouse' + (v.k ? ', wheel for the speed' : '')
            + (chosen.keys.camera ? '. ' + keyName(chosen.keys.camera) + ': back to the player' : ''));
        refresh();
    }
    function steer() {                          // every frame
        for (const v of views) if (v.k) {       // also those just closed: they give the keys back
            const how = !opened.includes(v) ? 0 : v.free < 2 ? v.free : !state.open || !usable() || optionsOpen ? 1 : cursor() ? 3 : 2;
            if (how !== v.how) v.win.SetAttributeInt('mw_free', v.how = how);
        }
    }
    function hear(v = selected()) {             // the sound of this view, or of the main view again
        const on = source() === v;
        state.sound_follows = false;
        state.sound = on ? 0 : inUse().indexOf(v);
        const now = source();
        tell('Sound: ' + (now.k ? nameOf(playerOf(now)) || 'free camera' : 'main view'));
        refresh();
    }
    function open() { state.open = true; refresh(); }
    function close(v) {                         // this view, or all of them
        if (v && !opened.includes(v)) return;
        if (v && opened.length > 1) {
            const last = opened.length, spots = opened.map((o, i) => kept(i + 1)), [own] = spots.splice(number(v) - 1, 1);
            if (!state.split && own && spots.every(Boolean)) [...spots, own].forEach((at, i) => keep(i + 1, at));       // the others take their places along, its own is free for the next one
            const n = number(v);
            if (n <= state.sound) state.sound = n === state.sound ? 0 : state.sound - 1;            // the sound stays with its view
            opened = opened.filter((o) => o !== v);
            state.views = last - 1;
        } else {
            halt();
            state.open = false;
        }
        refresh();
    }
    function add(n) {                           // one more view, for player n or for the next one who is not on the screen
        if (!state.open) return n ? show(n) : open();
        const there = n && viewOf(n);
        if (there) return choose(there);
        if (opened.length === rules.window.views.max) return refuse('More than ' + opened.length + ' other views are not possible.');
        state.views = opened.length + 1;
        fit();
        const v = opened[opened.length - 1];
        v.player = n || 0;                      // 0: refresh() finds somebody
        choose(v);
    }
    function toggleSplit() {
        const now = split();
        state.open = true;
        state.split = !now;
        refresh();
    }
    function select() {                         // the next view becomes the active one
        const list = inUse();
        if (state.open) choose(list[(list.indexOf(active) + 1) % list.length]);
    }
    function toggleHud() { state.hud = !state.hud; refresh(); }
    function toggleClean() {                    // nothing but the pictures
        const how = chosen.keys.clean ? keyName(chosen.keys.clean) + ' brings' : 'the options (Esc, MORE VIEWS) bring';
        if (!state.clean) tell('Clean picture: ' + how + ' names and buttons back');
        state.clean = !state.clean;
        refresh();
    }
    let loud = 'all';                           // the messages there were before "none"
    function toggleMessages() {
        if (state.messages === 'none') state.messages = loud; else { loud = state.messages; state.messages = 'none'; }
        tell('Messages are on');
    }
    function nextSize(v = active) {
        if (split()) { state.tiles = state.tiles === 'main' ? 'equal' : 'main'; return refresh(); }
        if (!v.k) v = opened[0];
        const { x, y, w } = spot(v), next = SIZES.find((s) => s > w + 1) || SIZES[0];
        place(v, { x: x + w - next, y, w: next });      // the upper right corner stays, so the button stays under the mouse
    }
    const toggle = () => state.open ? close() : open();
    const has = (cls) => { for (let p = hud; p; p = p.GetParent()) if (p.BHasClass(cls)) return true; return false; };
    const hidden = () => ['MwCovered', 'HudHidden', 'ShowEscapeMenu', 'HudTakeoverEnabled'].some(has);      // the game shows something else, and the stylesheet takes the views away
    function usable() {                         // the hotkeys leave the shop, the scoreboard, the menu and a chat message alone
        const chat = hud.FindChildTraverse('ChatInput');
        return ready() && !hidden() && !(chat && chat.BHasKeyFocus());
    }

    // ---- setups -------------------------------------------------------------------------------------------------------------------
    // A setup says how many views there are, where, and what they show: the player at a place in the top bar, a standing camera, or whoever is there.
    let used = 0;                               // the setup last chosen
    const seat = (n) => cards.findIndex((c) => c.n === n) + 1;                  // the player's place in the top bar, from the left; 0: none
    const placeOf = (v) => { const { x, y, w } = spot(v); return [x, y, w].join(' '); };
    function matches(setup) {                   // whether the screen looks like that
        const list = inUse(), there = setup.views;
        if (list.length !== there.length || list.length > 1 && (state.split !== setup.split || state.split && state.tiles !== setup.tiles)) return false;
        return there.every((w, i) => (w.camera ? freeOf(list[i]) : !w.player || !cards[w.player - 1] || [playerOf(list[i]), i ? 0 : awaited].includes(cards[w.player - 1].n))
            && (!i || state.split || !w.place || placeOf(list[i]) === w.place));
    }
    let waiting = 0, began = 0;                 // a setup put off because the portraits of its players are not there yet; when the match appeared
    const current = () => waiting || [used, ...chosen.setups.map((_, i) => i + 1)].find((n) => n && chosen.setups[n - 1] && matches(chosen.setups[n - 1])) || 0;
    function useSetup(n) {
        const setup = chosen.setups[n - 1];
        if (!setup) return;
        used = n;
        waiting = awaited = 0;
        findCards();
        if (ticks - began < 50 && setup.views.some((w) => w.player && !cards[w.player - 1]) && order().some((p) => !cardOf(p))) {
            waiting = n;                        // a second later once more
            return tell(setup.name + ', as soon as the portraits are there');
        }
        const there = setup.views, wanted = there.map((w) => w.player && cards[w.player - 1] ? cards[w.player - 1].n : 0).map((p) => present(p) ? p : 0);
        halt();
        state.open = there.length > 1;
        if (state.open) Object.assign(state, { views: there.length - 1, split: setup.split }, setup.split ? { tiles: setup.tiles } : {});
        state.hud = setup.hud;
        state.sound = setup.sound;
        fit();
        if (state.open && state.sound_follows) active = inUse()[state.sound];   // that is the view it follows
        const list = inUse(), main = read('mw_main'), seen = list.map((v, i) => wanted[i] || (!v.k ? main : v.free || wanted.includes(v.player) ? 0 : v.player));
        const later = seen[0] !== main && dead(seen[0]) ? seen[0] : 0;
        if (later) seen[0] = main;
        if (main && (later || !wanted[0]) && seen.lastIndexOf(main) > 0) seen[0] = order().find((p) => !seen.includes(p) && !dead(p)) || main;      // another view takes over the player of the main view
        there.forEach((w, i) => {
            const v = list[i];
            if (i && !setup.split && w.place) { const [x, y, width] = w.place.split(' ').map(Number); keep(i, { x, y, w: width }); }
            if (w.camera) film(v, i ? 1 : 2, w.camera);
            else if (wanted[i] && i) { v.player = wanted[i]; v.free = 0; }
            else if (i && !v.free) v.player = seen[i];                          // 0: refresh() finds somebody
            else if (!i && seen[0] !== main) watch(seen[0]);
        });
        if (later) awaited = later;
        tell(setup.name + (later ? '. ' + waitText() : ''));
        refresh();
    }
    function stepSetup(direction) {
        const n = chosen.setups.length, at = used || current() || (direction > 0 ? 0 : 1);
        if (n) useSetup((at - 1 + direction + n) % n + 1);
    }
    function saveSetup(n = 0, players = false) {                                // what is on the screen, as a new setup or in place of setup n
        const old = chosen.setups[n - 1], fixed = old ? old.views.some((w) => w.player) : players;
        if (n && !old) return;
        const setup = { name: old ? old.name : '', key: old ? old.key : '', split: split(), tiles: state.tiles, hud: state.hud, sound: inUse().indexOf(source()), views: inUse().map((v) => ({
            player: fixed && seat(playerOf(v)) <= 12 ? seat(playerOf(v)) : 0, place: v.k && !state.split ? placeOf(v) : '', camera: freeOf(v) ? eye(v) : '' })) };
        if (old) chosen.setups[n - 1] = options.make(setup) || old; else n = options.add(setup);
        if (!n) return refuse('There are ' + chosen.setups.length + ' setups already, more are not possible.');
        used = n;
        tell((old ? 'Saved again: ' : 'Saved: ') + chosen.setups[n - 1].name);
        refresh();
    }

    const ACTIONS = { toggle, split: toggleSplit, add, select, next: () => step(1), previous: () => step(-1), swap, camera: () => toggleFree(), sound: () => hear(), hud: toggleHud,
        size: nextSize, options: toggleOptions, setup_next: () => stepSetup(1), setup_previous: () => stepSetup(-1), clean: toggleClean };
    for (let i = 1; i <= 12; i++) ACTIONS['player_' + i] = () => { if (cards[i - 1]) show(cards[i - 1].n); };
    const known = {};
    function listen(key) {                      // from now on the game tells us about this key, unless it uses the key itself; there is no way back
        if (!key || known[key]) return;
        known[key] = true;
        guard(() => $.RegisterKeyBind('', 'key_' + key, guard(() => { if (globalThis.mwGeneration === generation && (asking || usable())) pressed(key); })))();
    }
    function pressed(key) {
        if (asking) return setKey(asking, key);
        if (nameFields.some((name) => name.BHasKeyFocus())) return;                  // somebody types there
        const n = chosen.setups.findIndex((setup) => setup.key === key) + 1, action = Object.keys(ACTIONS).find((name) => chosen.keys[name] === key);
        if (n) useSetup(n); else if (action) ACTIONS[action]();
    }
    function request() {
        const n = read('mw_request');
        if (!n) return;
        root.SetAttributeInt('mw_request', 0);
        if (n > 200) return useSetup(n - 200);
        if (n > 100) return show(n - 100);
        const action = { 2: toggle, 3: ACTIONS.next, 4: ACTIONS.previous, 5: swap, 6: toggleHud, 7: nextSize, 8: close, 9: toggleOptions, 10: toggleSplit, 11: add, 12: select,
            13: ACTIONS.setup_next, 14: ACTIONS.setup_previous, 15: saveSetup, 16: ACTIONS.camera, 17: ACTIONS.sound, 18: toggleClean, 19: toggleMessages }[n];
        if (action) action();
    }

    // ---- the dock -----------------------------------------------------------------------------------------------------------------
    // dock.py shows a page with all of this for a browser, OBS or a Stream Deck. Its orders come in as text, and it gets to know what is on the screen.
    let done = read('mw_order_n'), sent = '';
    function obey(text) {                       // for example "player 3 1"; says whether it could be done
        const [what, a = '', b = '', more] = text.split(' '), n = (word) => /^\d\d?$/.test(word) ? Number(word) : 0;
        const view = (word) => word === '' ? selected() : /^\d$/.test(word) ? inUse()[word] : undefined, v = view(a), other = v && v.k, setup = (word) => chosen.setups[n(word) - 1];
        const look = what === 'set' ? options.looks[a] : undefined, value = look && options.meant(a, b);
        const orders = {                        // whether it makes sense, and what it does
            'setup next': [!b, () => stepSetup(1)], 'setup previous': [!b, () => stepSetup(-1)],
            'setup save': [!b || b === 'players', () => saveSetup(0, !!b)], 'setup update': [setup(b), () => saveSetup(n(b))], setup: [setup(a) && !b, () => useSetup(n(a))],
            windows: [!a, toggle], split: [!a, toggleSplit], tiles: [!a, () => { state.tiles = state.tiles === 'main' ? 'equal' : 'main'; refresh(); }], add: [!a, () => add()],
            next: [!a, () => step(1, selected())], previous: [!a, () => step(-1, selected())], hud: [!a, toggleHud], clean: [!a, toggleClean], messages: [!a, toggleMessages],
            player: [cards[n(a) - 1] && view(b), () => show(cards[n(a) - 1].n, view(b))], close: [other && !b, () => close(v)], main: [other && !b, () => swap(v)],
            select: [v && !b, () => choose(v)], sound: [v && !b, () => hear(v)], free: [v && !b, () => toggleFree(v)],
            set: [value !== undefined, () => set(...look, value)],
            style: [options.styleOf(a) !== undefined && !b, () => useStyle(options.styleOf(a))],
        };
        const known = (name) => Object.prototype.hasOwnProperty.call(orders, name), [sense, act] = known(what + ' ' + a) ? orders[what + ' ' + a] : known(what) ? orders[what] : [];
        if (!ready() || !sense || more !== undefined) return false;
        refused = false;
        act();
        return !refused;
    }
    function orders() {                         // every frame
        const n = read('mw_order_n');
        if (n === done) return;
        done = n;
        if (!guard(obey)(root.GetAttributeString('mw_order', ''))) root.SetAttributeInt('mw_order_refused', n);
        publish();                              // the reason goes with the answer
        root.SetAttributeInt('mw_order_done', n);
    }
    const share = (x, y, w, h) => { const s = screen(); return [240 * x / s.w, 240 * y / s.h, 240 * w / s.w, 240 * h / s.h].map(Math.round); };     // in 1/240 of the screen
    function drawing({ split, tiles, views: there }) {                          // where the views of a setup are, the same way
        if (split) return mwTiles(there.length, tiles === 'main');
        return there.map((w, i) => {
            const at = i && (w.place ? w.place.split(' ').map(Number) : Object.values(kept(i) || {}));
            return !i ? [0, 0, 240, 240] : at.length ? share(at[0], at[1], at[2], at[2] * RATIO) : [178, 42 + 36 * (i - 1), 58, 34];
        });
    }
    function publish() {
        if (!read('mw_docked')) return;
        const seen = {}, list = inUse(), on = ready(), look = { split: split(), tiles: state.tiles, views: list.map((v) => ({ place: v.k && !state.split ? placeOf(v) : '' })) };
        for (const name in options.looks) seen[name] = chosen[options.looks[name][0]][options.looks[name][1]];
        const now = JSON.stringify({ blocked: !on, selected: list.indexOf(selected()), sound: list.indexOf(source()), windows: state.open, split: state.split, larger: state.tiles === 'main',
            hud: state.hud, clean: state.clean, messages: state.messages !== 'none', options: seen, said: spoken, max: rules.window.views.max + 1, setup: on ? current() : 0,
            players: !on ? [] : cards.slice(0, 12).filter((c) => c.card.IsValid()).map((c) => ({ n: seat(c.n), hero: nameOf(c.n), name: text(c.card, 'PlayerName'),
                team: c.team === 'TeamEnemy' ? 1 : 0, dead: c.card.BHasClass('Dead') })),
            views: !on ? [] : drawing(look).map(([x, y, w, h], k) => ({ k, player: seat(playerOf(list[k])), free: freeOf(list[k]), x, y, w, h })),
            setups: chosen.setups.map((setup) => ({ name: setup.name, key: keyName(setup.key), views: drawing(setup) })),
            styles: options.styles.map((style) => style.name), style: options.style(), own: options.hasOwn() });
        if (now === sent) return;
        root.SetAttributeString('mw_state', sent = now);
        root.SetAttributeInt('mw_states', read('mw_states') + 1);
    }

    // ---- frame rate ---------------------------------------------------------------------------------------------------------------
    // Every view is a whole picture more for the game to draw, so what it costs is said when there are more of them than ever since the start,
    // and once more when the game stays slow.
    let told = 0, drawn = 1, most = 2, slow = 0, slowest = 1;   // number of the last notice; pictures now; the most so far; seconds below LOW; pictures when that was said
    const fps = () => { const t = read('mw_time'); return t > 0 ? Math.round(1e6 / t) : 0; };
    const pictures = () => ready() && state.open ? opened.length + 1 : 1;
    let spoken = '', refused = false;           // the words of the last notice, for the dock; the last order could not be done
    function tell(text, warning = false) {
        if (warning && !warnings()) return;
        const n = ++told, quiet = state.clean || state.messages === 'none';
        spoken = text;                          // the dock gets them also when the picture stays free of them
        if (!quiet) put(notice.GetChild(0), text);
        front.SetHasClass('MwWarning', warning);
        front.SetHasClass('MwTelling', !quiet);
        $.Schedule(warning ? 10 : 5, guard(() => {
            if (n !== told) return;
            spoken = '';
            front.RemoveClass('MwTelling');
        }));
    }
    function refuse(text) {
        refused = true;
        tell(text);
    }
    const warnings = () => state.messages === 'all' && !state.clean;
    function hush() {                           // the button in a warning
        state.messages = 'no_warnings';
        tell('Warnings are off. They can be switched on again in the options.');
    }
    function warn() {                           // at every refresh()
        if (state.clean || state.messages === 'none' || front.BHasClass('MwWarning') && !warnings()) front.RemoveClass('MwTelling');
        const n = pictures(), before = fps(), old = drawn;
        drawn = n;
        if (n <= Math.max(most, old) || !warnings()) return;
        most = n;
        tell('The game now draws ' + n + ' pictures instead of ' + old + ', so the frame rate drops.', true);
        const mine = told;
        $.Schedule(3, guard(() => {
            const now = fps();
            if (mine === told && pictures() === n && before && now) tell(n + ' pictures: ' + now + ' frames per second, before ' + before + '.', true);
        }));
    }
    function watchRate() {                      // every second
        const n = pictures(), now = fps();
        slow = warnings() && n > slowest && !hud.BHasClass('MwCovered') && now > 0 && now < LOW ? slow + 1 : 0;
        if (slow < 8) return;
        slowest = n;
        tell('Only ' + now + ' frames per second with ' + n + ' pictures. Every view less makes the game faster.', true);
    }

    // ---- place and size -----------------------------------------------------------------------------------------------------------
    const screen = () => ({ w: hud.actuallayoutwidth / hud.actualuiscale_x, h: hud.actuallayoutheight / hud.actualuiscale_y });     // not #MwRoot: it can be hidden
    const titles = () => state.clean ? 'never' : state.bar;                     // where the title bars are
    const above = () => titles() === 'always' ? BAR : 0;                       // room for the bar; "hover" shows it on the picture
    // A place is the corner, border included, and the width of the picture. It is kept under the window's number among the open ones, so that the next time
    // finds the windows 1 to n where they were left, whichever has been closed.
    const number = (v) => opened.indexOf(v) + 1;
    function kept(n) {
        const [x, y, w] = n === 1 ? [state.x, state.y, state.width] : chosen.places['window_' + n].split(' ').map(Number);
        return w ? { x, y, w } : null;
    }
    function keep(n, { x, y, w }) { if (n === 1) Object.assign(state, { x, y, width: w }); else chosen.places['window_' + n] = [x, y, w].join(' '); }
    function inside({ x, y, w }) {              // the same place, or the nearest one on this screen
        const s = screen(), edge = 2 * state.border;
        w = Math.round(clamp(w, MIN, Math.min(MAX, s.w - edge, (s.h - edge - above()) / RATIO)));
        return { w, x: Math.round(clamp(x, 0, s.w - w - edge)), y: Math.round(clamp(y, 0, s.h - Math.round(w * RATIO) - edge - above())) };
    }
    const spot = (v) => inside(kept(number(v)) || gap(v));                      // where window v is; a smaller screen changes nothing about what is kept
    function gap(v) {                           // a place for a new window: at the edges, where it covers no other window
        const s = screen(), w = SIZES[0], edge = 2 * state.border, width = w + edge, height = w * RATIO + edge + above(), space = 22;
        const others = opened.filter((o) => o !== v && kept(number(o))).map(spot);
        const free = (x, y) => others.every((o) => x + width <= o.x || o.x + o.w + edge <= x || y + height <= o.y || o.y + o.w * RATIO + edge + above() <= y);
        for (const x of [space, s.w - width - space, 2 * space + width, s.w - 2 * (width + space)])
            for (let y = TOP; y + height <= s.h - BOTTOM; y += height + 8) if (free(x, y)) return { x, y, w };
        return { x: space * number(v), y: TOP + space * number(v), w };
    }
    function place(v, at) {                     // window v; at: a new place for it, which is kept
        const s = screen(), edge = 2 * state.border;
        if (!(s.w > 0 && s.h > 0)) return;                                      // no layout yet
        if (at || !kept(number(v))) keep(number(v), at ? inside(at) : spot(v));
        const { x, y, w } = spot(v), h = Math.round(w * RATIO);
        lay(v, { x, y, width: w + edge, height: h + edge + above(), h, scale: w / CANVAS, sheet: [CANVAS, CANVAS * RATIO], top: 0, map: 0 });
    }
    function lay(v, at) {                       // h: height of the picture; scale and sheet: of the small HUD; top, map: how much of the view the game's top bar and map cover
        const now = JSON.stringify([at, titles()]);
        if (now === v.placed) return;
        v.placed = now;
        v.at = at;
        v.win.style.position = at.x + 'px ' + at.y + 'px 0px';
        v.win.style.width = at.width + 'px';
        v.win.style.height = at.height + 'px';
        v.view.style.height = at.h + 'px';
        v.small.style.uiScale = 100 * at.scale + '%';
        v.small.style.width = at.sheet[0] + 'px';
        v.small.style.height = at.sheet[1] + 'px';
        v.win.SetAttributeInt('mw_part', at.part || 0);                         // the same field of view for all parts of a split screen
        v.win.SetHasClass('MwNarrow', at.width < 470);
        const below = (n) => at.top ? at.top + n + 'px 0px 0px 0px' : null;     // the portraits. The game refuses to give one side alone (marginTop) back to the stylesheet
        v.bar.style.margin = below(0);
        v.note.style.margin = below(titles() === 'inside' ? 74 : 40);
        makeRoom(v);
        placeMiddle(v);
        placeOptions();
    }
    function placeMiddle(v) {                   // crosshair in the middle of the picture, buffs below it, as far from it as the hero is in this field of view
        const { small, at } = v, effects = small.FindChildTraverse('StatusEffects'), sight = sightOf(v);
        if (!at || !effects || !sight) return;
        const tall = at.h / at.scale, far = Math.pow(tall / CANVAS / RATIO, .75);
        effects.style.marginTop = Math.round(tall - at.sheet[1] + 154 * far) + 'px';                    // from the middle of the small HUD, where a margin counts half
        small.FindChildTraverse('status_bars').style.marginTop = Math.round(tall / 2 + 120 * far) + 'px';
        sight.style.marginTop = Math.round(tall - at.sheet[1]) + 'px';
        sight.style.uiScale = Math.round(60 * far) + '%';
    }
    function makeRoom(v) {                      // in the small HUD: the name below the game's portraits, the active items above its map, the abilities between all items, the health bar beside the hero
        const { small, at } = v, [name, items, abilities, passives, actives, health] = ['MwName', 'ModsContainer', 'hud_signature', 'hud_passive_items', 'ActiveAbilitiesMenu', 'health_and_abilities_container'].map((id) => small.FindChildTraverse(id));
        if (!at || !items) return;
        // Matches differ in their places for items: a Street Brawl has twenty in one block. Blocks that a match does not use keep their width, but have no icons.
        const left = (panel) => panel.GetPositionWithinWindow().x, blocks = items.Children().filter((b) => b.actuallayoutwidth > 0 && b.FindChildTraverse('ModIcon0'));
        const wide = Math.max(0, ...blocks.map((b) => (left(b) + b.actuallayoutwidth - left(items)) / items.actualuiscale_x));      // at full size
        const end = at.map ? (at.width - MAP_W) / at.scale : actives.actuallayoutwidth > 0 ? (left(actives) - left(small)) / small.actualuiscale_x : Infinity;
        const free = end - abilities.actuallayoutwidth / small.actualuiscale_x - 4;
        const x = Math.round(Math.min(Math.max(510, 12 + wide + 4), Math.max(150, free))), fits = Math.floor(100 * (x - 4 - 12) / wide);
        const aside = Math.round(230 * Math.max(0, Math.sqrt(at.sheet[1] / CANVAS / RATIO) - 1));       // in a high picture the hero stands further left, where the health bar is
        const now = [14 + at.top / at.scale, 20 + at.map / at.scale, x, fits < 97 ? fits : 100, aside];
        if (!(x > 0) || v.margins && now.every((n, i) => Math.abs(n - v.margins[i]) < 5)) return;       // no layout yet, or nothing new but the rounding to whole pixels
        v.margins = now;
        name.style.marginTop = now[0] + 'px';
        actives.style.marginBottom = now[1] + 'px';
        abilities.style.marginLeft = x + 'px';
        passives.style.marginLeft = x - 60 + 'px';
        items.style.uiScale = now[3] + '%';
        health.style.margin = '0px 0px ' + Math.min(80, Math.round(1.2 * aside)) + 'px ' + (195 - aside) + 'px';      // to the edge, and up from the souls that are there
    }
    function placeInside(v) {                   // name and controls over the picture: their corner and the keys
        const { x, width, top } = v.at || { x: 0, width: state.width, top: 0 }, s = screen();
        const right = state.inside_corner === 'right' || state.inside_corner === 'outer' && v !== sample && split() && x + width / 2 > s.w / 2 + 1;
        const beside = right ? x + width > s.w - 1 : x < 1, room = 8 + (!beside ? top : right && top ? 24 : 0) + 'px';   // the corners of the screen are beside the portraits; the right one has the game's number of spectators and frame rate
        v.win.SetHasClass('MwRight', right);
        v.win.SetHasClass('MwListed', v === active || v === sample);            // the keys work on the active view
        if (room !== v.room) v.inside.style.marginTop = v.room = room;
        for (const line of v.list.Children()) {
            const key = chosen.keys[line.id];
            line.visible = !!key && (line.id !== 'select' || several()) && !(width < 470 && ['size', 'add', 'split', 'toggle'].includes(line.id));
            put(line.GetChild(0), keyName(key || ''));
        }
    }
    const tiles = () => mwTiles(opened.length + 1, state.tiles === 'main');
    let lowest = TOP, little = false;
    function arrange() {                        // all views, as windows or as parts of the screen
        const s = screen(), edge = 2;           // edge: a dark line around every part, which also hides that the parts are not whole pixels
        if (!(s.w > 0 && s.h > 0)) return;
        const parts = state.split ? tiles() : [], withMap = state.tiles === 'main' ? 0 : parts.length - 1;
        // the lowest place for the title bar of a view below the middle of the game's top bar, so that its crosshair stays free
        const room = parts.map(([x, y, w, h]) => y || Math.abs((x + w / 2) / 240 - 0.5) * s.w >= 460 ? 0 : Math.floor((h * s.h / 240 - edge) / 2) - BAR - 22);
        // there hangs the game's display of the mid boss and of attacked objectives: smaller above a view of half the height
        const shown = middle && middle.IsValid() ? BOSS.map((id) => middle.FindChildTraverse(id)).filter(Boolean) : [], small = room.some((n) => n && n < 240);
        if (small !== little && shown.length) shown.forEach((part) => { part.style.uiScale = (little = small) ? '75%' : null; });
        if (!state.split) return opened.forEach((v) => { if (!drag || drag.v !== v) place(v); });
        const ends = shown.filter((part) => part.actuallayoutheight > 0).map((part) => (part.GetPositionWithinWindow().y + part.actuallayoutheight) / root.actualuiscale_y);
        const lower = Math.max(TOP, ...ends.filter((end) => end < 400).map((end) => Math.round(end) + 4));      // no layout yet: a huge number or NaN
        if (lower !== lowest) notice.style.margin = (lowest = lower) + 54 + 'px 0px 0px 0px';       // below the title bars
        parts.forEach((part, i) => {
            const [x, y, width, height] = part.map((n, side) => n * (side % 2 ? s.h : s.w) / 240), w = width - edge, h = height - edge, scale = Math.min(w, h / RATIO) / CANVAS;
            const low = y + height > s.h - 1 ? BOTTOM : 0;                      // room for the replay bar
            lay(i ? opened[i - 1] : views[0], { x, y, width, height, h, part: part[2] * 256 + part[3], scale, sheet: [w / scale, (h - low) / scale], top: y > 0 ? 0 : room[i] ? Math.max(TOP, Math.min(lower, room[i])) : TOP, map: i === withMap ? MAP - low : 0 });
        });
    }
    function dress(o, enemy, part) {            // border, corners and shadow of a view, or of the window in the preview; part: of a split screen
        const paint = (color) => color === 'team' ? (enemy ? '#BDCBFF' : '#FBDCA0') : color;
        const border = part ? '1px solid #10130D' : state.border + 'px solid ' + paint(state.border_color), corners = part ? 0 : state.corners;
        const corner = Math.max(0, corners - state.border) + 'px', strength = part ? 0 : Math.round(state.shadow_strength * 2.55);
        const shadow = paint(state.shadow_color) + strength.toString(16).padStart(2, '0') + ' 0px 0px ' + state.shadow + 'px 0px';
        const now = [border, corners, shadow, above()].join(' ');
        if (now === o.dressed) return;
        o.dressed = now;
        o.win.style.border = border;
        o.win.style.borderRadius = corners + 'px';
        o.win.style.boxShadow = shadow;
        o.bar.style.borderRadius = corner + ' ' + corner + ' 0px 0px';
        for (const p of o.pictures) p.style.borderRadius = above() && !part ? '0px 0px ' + corner + ' ' + corner : corner;
        if (o !== sample) return;
        const room = above() && MINI.bar;       // the picture in the preview stays where it is
        mini.style.position = MINI.x - state.border + 'px ' + (MINI.y - state.border - room) + 'px 0px';
        mini.style.width = MINI.w + 2 * state.border + 'px';
        mini.style.height = MINI.w * RATIO + 2 * state.border + room + 'px';
    }
    let clipped = null;
    let took = null;                            // whether that panel took the mouse before
    function cover() {                          // every frame: the main picture gets smaller only while the other parts of the split screen are there
        const covered = !!top && top.IsValid() && (top.BHasClass('gShopOpen') || top.BHasClass('gScoreboardOpen'));
        hud.SetHasClass('MwCovered', covered);
        const there = loaded && split() && ready() && !hidden();
        const [, , w, h] = there ? tiles()[0] : [0, 0, 0, 0], clip = there ? 'rect( 0%, ' + w / 2.4 + '%, ' + h / 2.4 + '%, 0% )' : '';
        root.SetAttributeInt('mw_pane', w * 256 + h);
        const shape = clip + (there ? screen().w : '');
        if (shape === clipped) return;
        clipped = shape;
        for (const id of ['gameplay_hud_alive', 'PingIndicator']) {             // the game's marks for players and places belong on the main picture
            const marks = hud.FindChildTraverse(id);
            if (marks) marks.style.clip = clip || null;
        }
        const large = hud.FindChildTraverse('HudEventIndicatorsPanel');         // this panel of the game lies in front of the pictures and would take the clicks
        if (large) {
            if (took === null) took = large.hittest;
            large.hittest = !there && took;
        }
        const news = hud.FindChildTraverse('CitadelHudGameAnnouncements');      // messages for the main picture's player, in the middle of it
        if (news) news.style.width = there ? w / 2.4 + '%' : null;
        for (const id of ['silenced', 'stunned', 'whiteout', 'scope', 'low_health']) {              // over the whole picture of the main player
            const effect = hud.FindChildTraverse(id + '_screen_effect');
            if (!effect) continue;
            effect.style.width = there ? w / 2.4 + '%' : null;
            effect.style.height = there ? h / 2.4 + '%' : null;
        }
        for (const [id, down] of [['damage_indicator_radar', 0], ['LowHealthWarning', 260], ['MidHealthWarning', 260]]) {        // in its middle; down: the game's own margin
            const mark = hud.FindChildTraverse(id);
            if (mark) mark.style.margin = there ? down * h / 240 + 'px ' + (240 - w) * screen().w / 240 + 'px ' + (240 - h) * 4.5 + 'px 0px' : null;
        }
        const map = hud.FindChildTraverse('minimap_persp'), inMain = there && state.tiles === 'main';
        if (!map) return;
        map.style.uiScale = there ? '60%' : null;                               // of the last picture, or of the main one if that is larger
        map.style.margin = inMain ? '0px ' + (240 - w) * screen().w / 240 + 'px ' + (240 - h) * 4.5 + 'px 0px' : null;
    }
    function mouse() {                          // in layout units, like the window's position
        const m = $.MousePosition();
        return { x: (m.x === undefined ? m[0] : m.x) / root.actualuiscale_x, y: (m.y === undefined ? m[1] : m.y) / root.actualuiscale_y };
    }
    function grab(v, panel, move) {             // move(v, start, dx, dy) while the button is held down on the panel
        panel.SetPanelEvent('onmousedown', guard(() => {
            choose(v);
            if (!split()) drag = { v, panel, move, from: mouse(), start: spot(v) };
        }));
        panel.SetPanelEvent('onactivate', guard(drop));     // a plain panel only gets the mouse button once it can be activated
    }
    function pull() {                           // every frame while something is held
        if (!state.open || state.split || !opened.includes(drag.v)) return drop();              // the window is gone
        const m = mouse(), dx = m.x - drag.from.x, dy = m.y - drag.from.y;
        if (!drag.moved) {
            if (Math.abs(dx) + Math.abs(dy) < 4 && drag.panel.BHasHoverStyle()) return;         // may still be a click
            drag.moved = true;
            drag.panel.SetPanelEvent('onmouseup', guard(drop));     // not earlier: a panel with it gets no clicks, right clicks included
            drag.v.win.AddClass('MwHeld');
            hud.AddClass('MwDragging');
        }
        drag.move(drag.v, drag.start, dx, dy);
    }
    function drop() {
        const held = drag && drag.moved ? drag.panel : null;
        if (held) $.Schedule(0, guard(() => { if (held.IsValid()) held.ClearPanelEvent('onmouseup'); }));
        if (drag) drag.v.win.RemoveClass('MwHeld');
        drag = null;
        hud.RemoveClass('MwDragging');
    }
    function moveWindow(v, s, dx, dy) { place(v, { x: s.x + dx, y: s.y + dy, w: s.w }); }
    function resizeWindow(sx, sy) {             // by the corner on that side; the opposite corner stays
        return (v, s, dx, dy) => {
            const all = screen(), edge = 2 * state.border;
            const roomX = sx > 0 ? all.w - s.x - edge : s.x + s.w, roomY = sy > 0 ? all.h - s.y - edge - above() : s.y + s.w * RATIO;
            const w = clamp(s.w + Math.max(sx * dx, sy * dy / RATIO), MIN, Math.min(MAX, roomX, roomY / RATIO));
            place(v, { x: sx > 0 ? s.x : s.x + s.w - w, y: sy > 0 ? s.y : s.y + (s.w - w) * RATIO, w });
        };
    }

    // ---- options panel ------------------------------------------------------------------------------------------------------------
    const box = make('Panel', front, 'MwOptions', { hittest: 'true' }), head = make('Panel', box, 'MwOptionsHead', { hittest: 'false' });
    make('Label', head, 'MwOptionsTitle', { hittest: 'false' }).text = 'More views';
    const startTab = button(head, 'MwStartTab', 'icons/icon_info.vsvg', 'Start here', () => {});
    button(head, '', 'control_icons/24px/x_close.vsvg', keyed('Close', 'options'), toggleOptions);
    const tabs = make('Panel', box, 'MwTabs', { hittest: 'false' }), scene = make('Panel', box, 'MwScene', { hittest: 'false' });
    const pages = [], controls = [];            // controls: functions that bring what is shown up to date
    const nameFields = [];                      // of the setups
    let optionsOpen = false, page = null, asking = '', beside = '';     // asking: the action, or number of the setup, that gets the next key; beside: where the panel is
    for (const e of ['onactivate', 'oncontextmenu']) box.SetPanelEvent(e, guard(() => { asking = ''; }));      // and no click gets through to the game

    // The preview: a still picture of the game with a second view on it, because the options can also be open where there is nobody to show.
    // Its window gets border, corners and shadow from dress(); bar, HUD and buttons follow the classes that refresh() gives to the HUD.
    image(scene, 'MwStill', 'buttons/temp_preview_panel_reticle_png.vtex', 'stretch-to-cover-preserve-aspect');
    const faces = make('Panel', scene, 'MwFaces', { hittest: 'false' });
    for (const hero of ['kelvin', 'haze', 'lash']) {
        const face = make('Panel', faces, '', { class: 'MwFace', hittest: 'false' });
        image(face, 'MwFacePicture', 'heroes/' + hero + '_sm_psd.vtex');
        glyph(make('Panel', face, '', { class: hero === 'haze' ? 'MwPick MwChosen' : 'MwPick', hittest: 'false' }));
    }
    const mini = make('Panel', scene, 'MwMini', { hittest: 'true' }), miniView = make('Panel', mini, 'MwMiniView', { hittest: 'false' });
    const miniStill = image(miniView, 'MwStill', 'buttons/temp_preview_panel_subtitles_png.vtex', 'stretch-to-cover-preserve-aspect');
    const miniHud = make('Panel', miniView, 'MwMiniHud', { hittest: 'false' }), miniBar = make('Panel', mini, 'MwMiniBar', { hittest: 'false' });
    const shown = { hud: miniHud };             // the parts of the small HUD, by the names of their options
    function part(name, pictures = []) {        // pictures: class of the square and file
        const p = shown[name] = make('Panel', miniHud, '', { class: 'MwPart MwPart_' + name, hittest: 'false' });
        for (const [cls, file] of pictures) image(make('Panel', p, '', { class: cls, hittest: 'false' }), 'MwPartPicture', file);
        return p;
    }
    function label(parent, id, text) {
        const l = make('Label', parent, id, { hittest: 'false' });
        l.text = text;
        return l;
    }
    const item = (kind, name) => ['MwItem MwItem_' + kind, 'upgrades/mods_' + kind + '/' + name + '_psd.vtex'];
    const ability = (name) => ['MwAbility', 'hud/abilities/haze/haze_' + name + '_psd.vtex'];
    make('Panel', part('health'), 'MwHealthBar', { hittest: 'false' });
    label(shown.health, 'MwHealthValue', '1240');
    label(part('level'), '', '18');
    label(part('souls', [['MwSoul', 'hud/icons/icon_soul.vsvg']]), '', '850');
    part('abilities', ['sleep_dagger', 'smoke_bomb', 'fixation', 'bullet_flurry'].map(ability));
    part('active_items', [item('armor', 'phantom_strike'), item('tech', 'rapid_recharge')]);
    part('passive_items', [item('armor', 'healing_booster'), item('tech', 'extra_charge')]);
    part('items', [item('weapon', 'base_weaponry'), item('weapon', 'glass_cannon'), item('armor', 'advanced_armor'), item('armor', 'healing_booster'),
        item('armor', 'phantom_strike'), item('tech', 'advanced_tech'), item('tech', 'extra_charge'), item('tech', 'rapid_recharge')]);
    part('buffs', [['MwBuff', 'hud/icons/rejuvenator.vsvg'], ['MwBuff', 'hud/icons/powerup_gun.vsvg']]);
    label(part('crosshair'), '', '+');
    const charges = part('stamina'), cast = part('casts');
    for (let i = 0; i < 3; i++) make('Panel', charges, '', { class: 'MwCharge' });
    label(cast, '', 'PETRIFIED');
    make('Panel', cast, '', { class: 'MwCast' });
    shown.status = label(miniView, 'MwMiniDead', 'DEAD  24');
    label(miniView, 'MwMiniHint', 'Point here to see the title bar');
    const sample = { k: 1, win: mini, bar: miniBar, pictures: [miniView, miniStill], dressed: '' };        // for dress()
    makeInside(sample);
    const miniIcon = (file) => image(miniBar, 'MwMiniIcon', file + '.vsvg');
    miniIcon('icons/arrow_west');
    for (const both of [names(part('name'), '', 'false'), names(miniBar, '', 'false'), sample.called]) {
        both.GetChild(0).text = 'HAZE';
        both.GetChild(1).text = 'Player';
    }
    ['icons/arrow_east', 'hud/zipline/icon_swap_request', 'icons/icon_eye', 'icons/arrow_diagonal', 'icons/icon_gear', 'control_icons/24px/x_close'].forEach(miniIcon);
    label(scene, 'MwSceneCtrl', 'CTRL');
    image(scene, 'MwScenePointer', 'icons/icon_cursor.vsvg');

    function change(edit) {                     // the picture stays where it is when the bar or the border comes or goes
        const border = state.border, bar = above();
        edit();
        const dx = border - state.border, dy = dx + bar - above();
        if (dx || dy) for (let n = 1; n <= rules.window.views.max; n++) {
            const at = kept(n);
            if (at) keep(n, { x: clamp(at.x + dx, 0, rules.window.x.max), y: clamp(at.y + dy, 0, rules.window.y.max), w: at.w });
        }
        asking = '';
        refresh();
        placePickers();
        sync();
    }
    const set = (group, name, value) => change(() => options.set(group, name, value));
    const setKey = (what, key) => change(() => options.setKey(what, key));      // what: an action, or the number of a setup
    function word(parent, cls, text, action) {  // a button with a word on it
        const b = make('Button', parent, '', { class: cls });
        make('Label', b, '', { hittest: 'false' }).text = text;
        b.SetPanelEvent('onactivate', guard(action));
        return b;
    }
    const useStyle = (n) => change(() => options.useStyle(n));
    function newPage(text, tab) {               // tab: its button, if that is not a word in the row
        const p = { names: [], body: make('Panel', box, '', { class: 'MwPage', hittest: 'false' }) };
        tab = tab || word(tabs, 'MwTab', text, () => {});
        tab.SetPanelEvent('onactivate', guard(() => { page = p; asking = ''; sync(); }));
        controls.push(() => { p.body.visible = p === page; tab.SetHasClass('MwOn', p === page); });
        pages.push(p);
        return p;
    }
    function row(p, text, group, name, parent = p.body) {       // one line of a page: what it is, then what it can be
        p.names.push([group, name]);
        const r = make('Panel', parent, '', { class: 'MwRow', hittest: 'false' });
        if (text) make('Label', r, '', { class: 'MwRowName', hittest: 'false' }).text = text;
        return r;
    }
    function heading(p, text) { make('Label', p.body, '', { class: 'MwHeading', hittest: 'false' }).text = text; }
    function words(p, text, name, list) {       // list: value, word and perhaps more about it
        const r = row(p, text, 'window', name);
        for (const [value, called, more] of list) {
            const b = word(r, 'MwWord', called, () => set('window', name, value));
            if (more) tip(b, more);
            controls.push(() => b.SetHasClass('MwOn', state[name] === value));
        }
        return r;
    }
    function colors(p, text, name, list) {
        const r = row(p, text, 'window', name);
        for (const value of list) {
            const b = word(r, 'MwColor', '', () => set('window', name, value)), dot = make('Panel', b, '', { class: 'MwDot', hittest: 'false' });
            if (value !== 'team') dot.style.backgroundColor = value;
            else { dot.AddClass('MwTeam'); tip(b, 'Colour of the team'); }
            controls.push(() => b.SetHasClass('MwOn', state[name].toUpperCase() === value.toUpperCase()));
        }
    }
    function slider(p, text, name, unit) {
        const r = row(p, text, 'window', name), s = make('Slider', r, '', { class: 'HorizontalSlider', direction: 'horizontal' });
        const label = make('Label', r, '', { class: 'MwValue', hittest: 'false' }), now = () => Math.round(s.value);
        Object.assign(s, { min: rules.window[name].min, max: rules.window[name].max, increment: 1 });
        s.SetPanelEvent('onvaluechanged', guard(() => { if (now() !== state[name]) set('window', name, now()); }));
        controls.push(() => { if (now() !== state[name]) s.SetValueNoEvents(state[name]); put(label, state[name] + unit); });
    }
    function check(p, text, group, name, parent = p.body) {
        p.names.push([group, name]);
        const t = make('ToggleButton', parent, '', { class: 'MwCheck', text });
        t.SetPanelEvent('onactivate', guard(() => set(group, name, t.checked)));
        controls.push(() => { if (t.checked !== chosen[group][name]) t.checked = chosen[group][name]; });
        const where = shown[name];              // the preview shows which part it is
        if (!where) return t;
        t.SetHasClass('MwOfHud', group === 'show' && name !== 'name' && name !== 'status');
        t.SetPanelEvent('onmouseover', () => where.AddClass('MwLit'));
        t.SetPanelEvent('onmouseout', () => where.RemoveClass('MwLit'));
        return t;
    }
    function keyField(parent, what, key) {      // a click on it, and the next key is the one for this; key(): the present one
        const field = word(parent, 'MwKey', '', () => {
            asking = asking === what ? '' : what;
            rules.keys.toggle.values.forEach(listen);
            sync();
        });
        button(parent, '', 'control_icons/24px/x_close.vsvg', 'No key', () => setKey(what, ''));
        controls.push(() => {
            field.SetHasClass('MwOn', asking === what);
            put(field.GetChild(0), asking === what ? 'Press a key' : keyName(key()) || 'None');
        });
    }
    function hotkey(p, text, name, parent) {
        const r = row(p, text, 'keys', name, parent);
        keyField(r, name, () => chosen.keys[name]);
        return r.GetChild(0);
    }
    function twice(b, action, about) {          // what cannot be taken back needs a second click within four seconds, and about the same thing; nothing: one click will do
        let at = -99, what;
        const sure = () => !!about() && about() === what && ticks - at < 40;
        b.SetPanelEvent('onactivate', guard(() => { if (about() && !sure()) { at = ticks; what = about(); } else { at = -99; action(); } sync(); }));
        controls.push(() => b.SetHasClass('MwSure', sure()));
        return sure;
    }

    const setups = newPage('Setups'), amount = newPage('Views'), look = newPage('Look'), parts = newPage('Player'), portraits = newPage('Portraits'), sign = newPage('Box'), keys = newPage('Keys');
    const start = newPage('', startTab);
    const COLORS = ['#FFEFD7', '#000000', '#69E799', '#FBDCA0', '#BDCBFF', '#D73232'];
    function sketch(parent, n, w, h) {          // a small drawing of the screen as setup n has it, inside w x h; a click uses the setup
        const picture = make('Button', parent, '', { class: 'MwDrawing' }), fields = views.map(() => make('Panel', picture, '', { class: 'MwArea', hittest: 'false' }));
        let drawn = '';
        picture.SetPanelEvent('onactivate', guard(() => useSetup(n)));
        return (setup) => {
            const at = drawing(setup), now = at.join(' ');
            if (now === drawn) return picture;
            drawn = now;
            fields.forEach((f, k) => {
                f.visible = k < at.length;
                if (!f.visible) return;
                const [x, y, width, height] = at[k].map((v, side) => Math.round(v * (side % 2 ? h : w) / 240));
                f.style.position = x + 'px ' + y + 'px 0px';
                f.style.width = width + 'px';
                f.style.height = height + 'px';
            });
            return picture;
        };
    }
    // The page to start with: ready-made arrangements and looks, one click each, and the few keys that are enough. It opens by itself, once.
    const nobody = make('Label', start.body, 'MwNobody', { hittest: 'false' });
    nobody.text = 'Watch a replay or a live match: the second view opens by itself.';
    controls.push(() => { nobody.visible = !ready(); });
    const choices = make('Panel', start.body, 'MwChoices', { hittest: 'false' });
    for (let n = 1; n <= 6; n++) {
        const choice = make('Panel', choices, '', { class: 'MwChoice', hittest: 'false' }), draw = sketch(choice, n, 64, 36), words = make('Panel', choice, '', { class: 'MwAbout', hittest: 'true' });
        const called = make('Label', words, '', { hittest: 'false' }), key = make('Label', words, '', { class: 'MwCap', hittest: 'false' });
        words.SetPanelEvent('onactivate', guard(() => useSetup(n)));
        tip(draw({ split: false, tiles: 'equal', views: [{}] }), () => chosen.setups[n - 1].name);
        controls.push(() => {
            const setup = chosen.setups[n - 1];
            choice.visible = !!setup;
            if (!setup || page !== start) return;
            choice.SetHasClass('MwOn', ready() && current() === n);
            draw(setup);
            put(called, setup.name);
            key.visible = !!setup.key;
            put(key, keyName(setup.key));
        });
    }
    const dresses = make('Panel', start.body, '', { class: 'MwRow', hittest: 'false' });
    [...options.styles.map((style) => style.name), 'Yours'].forEach((name, i, all) => {
        const n = (i + 1) % all.length, b = word(dresses, 'MwWord', name, () => useStyle(n));          // 0, the last one: the look made by hand
        controls.push(() => { b.visible = n > 0 || options.hasOwn(); b.SetHasClass('MwOn', options.style() === n); });
    });
    const firstKeys = make('Panel', start.body, 'MwFirstKeys', { class: 'MwKeyList', hittest: 'false' });
    for (const [action, text] of [['toggle', 'Show or hide the views'], ['next', 'Next player'], ['options', 'These options']]) {
        const line = keyLine(firstKeys, '', text, () => ACTIONS[action]());
        line.GetChild(0).AddClass('MwCap');
        controls.push(() => { line.visible = !!chosen.keys[action]; put(line.GetChild(0), keyName(chosen.keys[action])); });
    }
    gameKey(firstKeys, 'SpectatorToggleFreeCursor', 'Mouse pointer');
    check(start, 'Open this page at the next start', 'window', 'guide');
    // The page of the setups needs no preview: every one has a small drawing of the screen.
    setups.body.AddClass('MwTall');
    controls.push(() => { scene.visible = page !== setups; });
    for (let i = 0; i < about.most; i++) {
        const n = i + 1, r = make('Panel', setups.body, '', { class: 'MwRow MwSetup', hittest: 'false' }), draw = sketch(r, n, 48, 27), name = make('TextEntry', r, '', { class: 'MwName', maxchars: '24' });
        nameFields.push(name);
        const rename = guard(() => { if (chosen.setups[i] && name.text !== chosen.setups[i].name) options.rename(n, name.text); });
        tip(draw({ split: false, tiles: 'equal', views: [{}] }), () => 'Use this setup' + (chosen.setups[i].key ? '  [' + keyName(chosen.setups[i].key) + ']' : ''));
        name.SetPanelEvent('oninputsubmit', () => { rename(); $.DispatchEvent('DropInputFocus', name); });
        name.SetPanelEvent('onblur', rename);
        keyField(r, n, () => chosen.setups[i] ? chosen.setups[i].key : '');
        const again = button(r, 'MwSaveAgain', 'control_icons/24px/refresh.vsvg', 'Click twice: what is on the screen now takes the place of this setup');
        twice(again, () => saveSetup(n), () => chosen.setups[i]);
        twice(button(r, 'MwDelete', 'icons/icon_trash.vsvg', 'Click twice: delete this setup'), () => { chosen.setups.splice(i, 1); used = 0; asking = ''; }, () => chosen.setups[i]);
        controls.push(() => {
            const setup = chosen.setups[i];
            r.visible = !!setup;
            if (!setup || page !== setups) return;
            r.SetHasClass('MwOn', ready() && current() === n);
            again.enabled = ready();
            if (name.text !== setup.name && !name.BHasKeyFocus()) name.text = setup.name;
            draw(setup);
        });
    }
    const keepers = make('Panel', setups.body, '', { class: 'MwRow', hittest: 'false' });
    tip(word(keepers, 'MwWord', 'Save this screen', () => saveSetup()), 'How many views, where they are, their sound and free cameras. The players stay whoever is there.');
    tip(word(keepers, 'MwWord', 'Save it with these players', () => saveSetup(0, true)), 'The players too, by their place in the top bar from left to right.');
    controls.push(() => { keepers.visible = ready() && chosen.setups.length < about.most; });
    const dock = make('Label', setups.body, 'MwDock', { hittest: 'false' });
    controls.push(() => {
        const n = read('mw_docked');
        put(dock, !n ? 'The page for a browser, OBS or a Stream Deck is not running.'
            : 'For a browser, OBS or a Stream Deck: http://' + (n > 65535 ? '(address of this computer)' : '127.0.0.1') + ':' + n % 65536);
    });

    check(amount, 'Show the other views', 'window', 'open');
    words(amount, 'Show them as', 'split', [[false, 'Windows'], [true, 'Split screen', 'The main view is always in the upper left corner']]);
    words(amount, 'Other views', 'views', Array.from({ length: rules.window.views.max }, (_, i) => [i + 1, String(i + 1)]));
    words(amount, 'Split screen', 'tiles', [['equal', 'Equal parts'], ['main', 'Main view larger']]);
    const hearing = row(amount, 'Sound from', 'window', 'sound');
    amount.names.push(['window', 'sound_follows']);
    [...views.keys(), -1].forEach((n) => {      // -1: always the active one
        const b = word(hearing, 'MwWord MwNarrow', n < 0 ? 'Active view' : n ? String(n + 1) : 'Main', () => change(() => { state.sound_follows = n < 0; if (n >= 0) state.sound = n; }));
        controls.push(() => {
            b.visible = n < inUse().length;
            b.SetHasClass('MwOn', n < 0 ? state.sound_follows : !state.sound_follows && state.sound === n);
        });
    });
    words(amount, 'Messages', 'messages', [['all', 'All'], ['no_warnings', 'No warnings', 'Nothing about the frame rate'], ['none', 'None']]);
    check(amount, 'Clean picture, without names and buttons', 'window', 'clean');
    const cost = make('Label', amount.body, 'MwCost', { hittest: 'false' });
    controls.push(() => put(cost, 'Each view is one more whole picture to draw, so the frame rate drops with every one.'
        + (fps() ? ' Now: ' + fps() + ' frames per second with ' + (pictures() > 1 ? pictures() + ' pictures.' : 'one picture.') : '')));
    amount.names.push(...['x', 'y', 'width'].map((name) => ['window', name]), ...Object.keys(chosen.places).map((name) => ['places', name]));
    // The preview of this page is a map of the screen: where the views are and who is in them.
    const map = make('Panel', scene, 'MwMap', { hittest: 'false' }), fields = views.map(() => ({ panel: make('Label', map, '', { class: 'MwField', hittest: 'false' }), placed: '' }));
    controls.push(() => {
        const s = screen(), k = Math.min(478 / s.w, 228 / s.h);
        scene.SetHasClass('MwAsMap', page === amount);
        if (page !== amount || !(k < 1e3)) return;
        map.style.width = s.w * k + 'px';
        map.style.height = s.h * k + 'px';
        views.forEach((v, i) => {
            const at = i || state.split ? v.at : { x: 0, y: 0, width: s.w, height: s.h }, field = fields[i];
            field.panel.visible = !!at && (!i || opened.includes(v));
            if (!field.panel.visible) return;
            put(field.panel, (inUse().indexOf(v) + 1 || 1) + '  ' + (nameOf(playerOf(v)) || (freeOf(v) && ready() ? 'Free camera' : i ? '' : 'Main view')));
            const now = [at.x, at.y, at.width, at.height].map((n) => Math.round(n * k) + 'px');
            if (now.join(' ') === field.placed) return;
            field.placed = now.join(' ');
            field.panel.style.position = now[0] + ' ' + now[1] + ' 0px';
            field.panel.style.width = now[2];
            field.panel.style.height = now[3];
        });
    });
    look.body.AddClass('MwDense');
    words(look, 'Title bar', 'bar', [['always', 'Always'], ['hover', 'On hover'], ['inside', 'Inside', 'Name and controls over the picture, without a background'], ['never', 'Never']]);
    for (const r of [words(look, 'Inside', 'inside', [['both', 'Both', 'Name and controls'], ['name', 'Name'], ['controls', 'Controls']]),
        words(look, 'Controls inside', 'inside_controls', [['buttons', 'Buttons'], ['keys', 'Keys', 'A list of your keys, in the active view']]),
        words(look, 'Corner', 'inside_corner', [['outer', 'Outer', 'At the edge of the screen in a split screen, otherwise top left'], ['left', 'Top left'], ['right', 'Top right']])])
        controls.push(() => r.SetHasClass('MwIdle', state.bar !== 'inside'));
    slider(look, 'Border', 'border', ' px');
    colors(look, 'Border colour', 'border_color', ['team', '#FFEFD740', ...COLORS]);
    slider(look, 'Rounded corners', 'corners', ' px');
    slider(look, 'Shadow', 'shadow', ' px');
    slider(look, 'Shadow strength', 'shadow_strength', ' %');
    colors(look, 'Shadow colour', 'shadow_color', ['team', ...COLORS]);
    check(parts, 'HUD of the player', 'window', 'hud');
    const shows = halves(parts);
    [['name', 'Name'], ['health', 'Health'], ['level', 'Level'], ['souls', 'Souls (live: net worth)'],
        ['abilities', 'Abilities'], ['active_items', 'Active items'], ['passive_items', 'Cooldowns of passive items'], ['items', 'All items'],
        ['buffs', 'Buffs and debuffs'], ['crosshair', 'Crosshair and ammunition'], ['stamina', 'Stamina'], ['casts', 'Cast bars and effect texts'], ['status', 'Respawn time when dead']]
        .forEach(([name, text], i) => check(parts, text, 'show', name, shows[i < 7 ? 0 : 1]));
    controls.push(() => { shown.status.visible = page === parts && chosen.show.status; });
    words(sign, 'Spectator box', 'box', [['game', "The game's", 'Player and keys at the top right, as the game shows them'],
        ['own', 'Ours', 'Also with the setups and the keys of the other views. In a split screen every view has its own name and controls instead'], ['hidden', 'None']]);
    const boxRows = [words(sign, 'Its corner', 'box_corner', [['left', 'Top left'], ['right', 'Top right']]), ...[['name', 'The watched player'], ['state', 'Setup in use, and the view that is heard'],
        ['setups', 'Setups and their keys'], ['keys', 'Keys for the other views'], ['game_keys', "The game's keys"]].map(([part, text]) => check(sign, text, 'window', 'box_' + part))];
    controls.push(() => boxRows.forEach((r) => r.SetHasClass('MwIdle', state.box !== 'own')));
    heading(portraits, 'Buttons below the portraits');
    words(portraits, '', 'buttons', [['always', 'Always'], ['pointer', 'With pointer', 'Only while the mouse pointer is shown'],
        ['ctrl', 'Hold Ctrl', 'Only while Ctrl is held down, which also shows the mouse pointer'], ['never', 'Never']]);
    heading(portraits, 'Keys for the players, portraits from left to right');
    function halves(p) {                        // two columns
        const both = make('Panel', p.body, '', { class: 'MwHalves', hittest: 'false' });
        return [0, 1].map(() => make('Panel', both, '', { class: 'MwHalf', hittest: 'false' }));
    }
    const columns = halves(portraits);
    for (let i = 0; i < 12; i++) {
        const who = hotkey(portraits, String(i + 1), 'player_' + (i + 1), columns[i < 6 ? 0 : 1]);
        controls.push(() => {
            if (page === portraits) put(who, i + 1 + '   ' + (cards[i] && cards[i].card.IsValid() ? text(cards[i].card, 'HeroName') : ''));
        });
    }
    const actions = halves(keys);
    const MORE = { setup_next: 'Next setup', setup_previous: 'Previous setup', clean: 'Clean picture' };
    ['toggle', 'split', 'add', 'select', 'swap', 'next', 'previous', 'camera', 'sound', 'hud', 'size', 'clean', 'setup_next', 'setup_previous', 'options']
        .forEach((name, i) => hotkey(keys, KEYS[name] || MORE[name], name, actions[i < 8 ? 0 : 1]));
    const hint = make('Label', keys.body, 'MwHint', { hittest: 'false' });     // over the Esc menu every key arrives, in a match the game keeps its own
    controls.push(() => put(hint, 'Click a field, then press a key. ' + (ready() ? 'Keys that the game itself uses cannot be chosen.'
        : 'Some keys belong to the game while you watch and will not work. In a replay, only keys that work can be chosen.')));
    const back = word(box, 'MwReset', '', () => {});
    const sure = twice(back, () => change(() => { if (page === setups) { options.resetSetups(); used = 0; } else options.reset(page.names); }), () => page === setups);
    controls.push(() => { back.visible = page !== start; });
    controls.push(() => put(back.GetChild(0), page !== setups ? 'Reset this page' : sure() ? 'Click again: your own setups will be gone' : 'Back to the original setups'));
    page = start;

    function showOptions(on) {
        if (on === optionsOpen) return;
        optionsOpen = on;
        asking = '';
        pointer();
    }
    function greet() {                          // the page to start with, once: as soon as there is somebody to show
        if (!state.guide || !loaded || optionsOpen || state.clean || !state.open || !usable() || !present(opened[0].player)) return;
        state.guide = false;
        page = start;
        showOptions(true);
    }
    function toggleOptions() { showOptions(!optionsOpen); refresh(); sync(); }
    function placeOptions() {                   // beside the picture, which stays where it is while border and bar change; or on it when there is no room
        const s = screen(), here = (active.k || state.split ? active : opened[0]).at;
        if (!(s.w > 0 && s.h > 0) || !here) return;
        const x = here.x + state.border, right = x + here.width + 13 - 2 * state.border, left = x - 13 - OPTIONS_W;
        const free = state.split ? here.x > 0 ? 22 : s.w - OPTIONS_W - 22 : right + OPTIONS_W <= s.w ? right : left >= 0 ? left : s.w - OPTIONS_W;
        const at = ready() ? [free, clamp(state.split ? TOP : here.y + state.border + above() - BAR - 1, 0, s.h - OPTIONS_H)]
            : [(s.w - OPTIONS_W) / 2, (s.h - OPTIONS_H) / 2];                   // nobody to show: in the middle, on top of the Esc menu
        const now = at.map(Math.round).join('px ') + 'px 0px';
        if (now !== beside) box.style.position = beside = now;
    }
    function sync() {
        const menu = hud.BHasClass('ShowEscapeMenu');
        if (optionsOpen && menu === ready()) showOptions(false);                // beside the picture until the Esc menu opens, on top of that menu until it closes
        if (later && !menu) { later = false; showOptions(true); }
        if (!optionsOpen || hud.BHasClass('MwCovered')) asking = '';
        hud.SetHasClass('MwOverMenu', optionsOpen && menu);
        box.visible = optionsOpen;
        if (!optionsOpen) return;
        placeOptions();
        const enemy = active.win.BHasClass('MwEnemy');
        mini.SetHasClass('MwEnemy', enemy);
        dress(sample, enemy);
        placeInside(sample);
        controls.forEach((show) => show());
    }

    // ---- mouse pointer ------------------------------------------------------------------------------------------------------------
    let holding = false, wanted = false, ours = false;  // Ctrl shows the buttons; the pointer is needed here; it was not there before
    function cursor() { return read('mw_cursor') === 1; }
    function pointer() {                        // there while the options are open or Ctrl shows the buttons, afterwards as it was before
        const want = optionsOpen && ready() || holding;
        if (want === wanted) return;
        wanted = want;
        if (want) ours = !cursor();
        if (ours) command('hud_free_cursor ' + (want ? 1 : 0));                 // the same as the game's own key for it
    }
    function hold() {
        const warned = front.BHasClass('MwTelling') && front.BHasClass('MwWarning'), steering = freeOf(selected()) === 2;       // there it is a key of the free camera
        if (warned) put(never, cursor() && !holding || steering ? "DON'T SHOW AGAIN" : "CTRL + CLICK: DON'T SHOW AGAIN");
        const now = (state.buttons === 'ctrl' || warned) && read('mw_ctrl') === 1 && usable() && !steering;
        if (now === holding) return;
        holding = now;
        pointer();
        showButtons();
    }

    // ---- line in the Esc menu -----------------------------------------------------------------------------------------------------
    let entry = null, later = false;            // later: the options open as soon as the Esc menu is gone
    function menuEntry() {                      // below "Settings"; not our panel tree, so the stock classes give the look
        if (entry && entry.IsValid()) return;
        const menu = hud.FindChildTraverse('EscapeMenu'), rows = menu && menu.FindChildTraverse('SubOptions');
        const after = rows && rows.FindChildrenWithClassTraverse('SettingsRow')[0];
        if (!after) return;
        const old = rows.FindChildTraverse('MwMenuEntry');                      // of a run before
        if (old) old.DeleteAsync(0);
        entry = $.CreatePanel('Panel', rows, 'MwMenuEntry', { class: 'SettingsRow' });
        rows.MoveChildAfter(entry, after);
        const b = $.CreatePanel('Button', entry, '', { class: 'nav_menu_item minor' });
        $.CreatePanel('Label', b, '', { class: 'menuButtonLabel' }).text = 'MORE VIEWS';
        b.SetPanelEvent('onactivate', guard(() => {
            if (!ready()) return toggleOptions();                               // nobody to show: on top of the menu, which also has the mouse pointer
            $.DispatchEvent('CitadelResumePlaying', entry);
            later = true;
        }));
    }

    let help = null;
    function showHelp() {                       // the game leaves its line "Enable Cursor" (J) out in Fly Cam, where the key works only with our patch
        if (!help || !help.IsValid()) help = hud.FindChildTraverse('cursor_mode');
        if (help && ready()) help.visible = true;
    }

    // ---- the box with the watched player and the keys, at the top right: the game's, this one or none -------------------------------
    label(watchBox, 'MwBoxTitle', $.Localize('#hud_spectating'));
    const watched = names(watchBox, 'MwBoxName', 'false'), situation = label(watchBox, 'MwBoxState', ''), lists = make('Panel', watchBox, 'MwBoxKeys', { hittest: 'false' });
    const [setupKeys, ourKeys, gameKeys] = ['MwBoxSetups', 'MwBoxOurs', 'MwBoxGames'].map((id) => make('Panel', lists, id, { class: 'MwKeyList', hittest: 'false' }));
    for (let i = 1; i <= about.most; i++) keyLine(setupKeys, String(i), '', () => useSetup(i));
    for (const action of ['toggle', 'split', 'add', 'select', 'camera', 'hud', 'options']) keyLine(ourKeys, action, action === 'toggle' ? 'Other views' : KEYS[action], () => ACTIONS[action]());
    for (const [action, text] of [['SpectatorNextTarget', 'Next player'], ['SpectatorPrevTarget', 'Previous player'], ['ToggleSpectatorCamera', 'Change camera'], ['SpectatorInEye', 'Zoom in'],
        ['SpectatorChase', 'Zoom out'], ['ToggleSpectatorTeam', 'Change team'], ['SpectatorToggleFreeCursor', 'Mouse pointer']]) {
        gameKey(gameKeys, action, text);
    }
    let theirBox = null, report = null, lowered = false;
    function fillBox(on) {
        const kind = !on ? 'game' : state.clean ? 'hidden' : state.box, own = kind === 'own' && !split();       // every part of a split screen has its own name and controls
        if (!theirBox || !theirBox.IsValid()) theirBox = hud.FindChildTraverse('spectate_target');
        if (theirBox) theirBox.GetParent().visible = kind === 'game';               // without the choice for the map, at the bottom
        watchBox.visible = own;
        const end = own && state.box_corner === 'right' ? Math.round(watchBox.actuallayoutheight / root.actualuiscale_y + 56) : 0, low = end > 250;
        if (!report || !report.IsValid()) report = hud.FindChildTraverse('CitadelHudDamageReport');       // what is at the right edge stands below our box: the game's damage report (at 250) and our buttons
        if (report && (low || lowered)) report.style.marginTop = (low ? end : 250) + 'px';
        lowered = low;
        [launcher, splitter, gear].forEach((b, i) => { b.style.margin = low ? end + 90 + i % 2 * 40 + 'px 22px 0px 0px' : null; });
        if (!own) return;
        const n = playerOf(views[0]), c = cardOf(n), inuse = current(), heard = source();
        watchBox.SetHasClass('MwLeft', state.box_corner === 'left');
        for (const [panel, part] of [[watched, 'name'], [situation, 'state'], [setupKeys, 'setups'], [ourKeys, 'keys'], [gameKeys, 'game_keys']]) panel.visible = state['box_' + part];
        watchBox.SetHasClass('MwEnemy', !!c && c.team === 'TeamEnemy');
        put(watched.GetChild(0), nameOf(n) || 'Free camera');
        put(watched.GetChild(1), c ? text(c.card, 'PlayerName') : '');
        put(situation, [inuse && chosen.setups[inuse - 1].name, heard !== views[0] && 'Sound: ' + (nameOf(playerOf(heard)) || 'free camera')].filter(Boolean).join('   '));
        setupKeys.Children().forEach((line, i) => {
            const setup = chosen.setups[i];
            line.visible = !!setup;
            if (!setup) return;
            put(line.GetChild(0), keyName(setup.key));
            put(line.GetChild(1), setup.name);
            line.SetHasClass('MwOn', inuse === i + 1);
        });
        for (const line of ourKeys.Children()) {
            const key = chosen.keys[line.id];
            line.visible = !!key && (line.id !== 'select' || several()) && (line.id !== 'add' || state.open);
            put(line.GetChild(0), keyName(key || ''));
        }
    }

    const whole = make('Panel', front, 'MwWhole', { hittest: 'false' });        // the frame of the main view while the others are windows
    const notice = make('Panel', front, 'MwNotice', { hittest: 'false' });
    make('Label', notice, '', { hittest: 'false' });
    const never = label(button(notice, 'MwHush', '', () => 'No more warnings about the frame rate. The options switch them on again', hush), '', '');
    const shield = make('Panel', front, 'MwGrab', { hittest: 'true' });         // on top of all: takes the mouse while a window is moved or resized
    for (const e of ['onmouseup', 'onmousedown', 'onactivate']) shield.SetPanelEvent(e, guard(drop));

    // ---- loops --------------------------------------------------------------------------------------------------------------------
    function load() {                           // the choices of the last session
        const line = root.GetAttributeString('mw_save', '') || root.GetAttributeString('mw_saved', '');       // mw_save: after a reload of this script
        if (!line) return;
        loaded = true;
        if (line !== '-') options.load(line);                                   // -: nothing kept yet
    }
    let previous = 0;                           // the main view's player at the last refresh
    function refresh() {
        const on = ready() && loaded, main = read('mw_main');
        if (loaded) { fit(); arrange(); }
        hud.SetHasClass('MwSplit', on && split());
        hud.SetHasClass('MwHudOff', !state.hud);
        hud.SetHasClass('MwClean', state.clean);
        hud.SetHasClass('MwLive', !hud.BHasClass('replay_playback'));
        for (const mode of rules.window.bar.values) hud.SetHasClass('MwBar_' + mode, titles() === mode);
        for (const mode of rules.window.inside.values) hud.SetHasClass('MwInside_' + mode, state.inside === mode);
        for (const mode of rules.window.inside_controls.values) hud.SetHasClass('MwInside_' + mode, state.inside_controls === mode);
        for (const mode of rules.window.buttons.values) hud.SetHasClass('MwButtons_' + mode, state.buttons === mode);
        for (const part in chosen.show) hud.SetHasClass('MwNo_' + part, !chosen.show[part]);
        const other = state.inside_controls === 'keys' && !chosen.keys.options || state.inside === 'name';     // no way to the options inside the picture
        gear.visible = on && state.open && !state.clean && (state.bar === 'never' || state.bar === 'inside' && other) && cursor();
        showButtons();
        fillBox(on);
        const list = !on || !state.open ? [] : split() ? inUse() : opened;      // the ones with a panel of their own
        whole.SetHasClass('MwMarked', on && state.open && !state.split && views[0].flash > ticks);
        for (const v of views) {
            v.win.SetHasClass('MwOn', list.includes(v));
            if (!list.includes(v)) v.win.SetAttributeInt('mw_want', 0);
        }
        const loudest = on ? source().k : 0;
        if (loudest !== read('mw_sound')) root.SetAttributeInt('mw_sound', loudest);
        if (!on) {
            waiting = awaited = 0;              // nothing is left over for the next match
            began = ticks;
            return;
        }
        [...Object.values(chosen.keys), ...chosen.setups.map((setup) => setup.key)].forEach(listen);                             // only now: a player on a team keeps all keys
        if (split() && main !== previous && present(previous)) {                // the game itself changed the main view, to somebody who has a view already: they change places
            const twin = opened.find((v) => !v.free && v.player === main);
            if (twin && !opened.some((v) => v.player === previous)) twin.player = previous;
        }
        if (awaited && (!present(awaited) || main && main !== previous && main !== asked)) awaited = 0;                          // or somebody chose another one in the game itself
        if (awaited && !dead(awaited)) watch(awaited);
        previous = main;
        if (main) views[0].player = main;                                       // where its free camera goes back to
        if (ticks - askedAt > 10) asked = 0;
        const taken = [asked || main];
        for (const v of list) if (v.k) {
            const gone = !present(v.player);                                    // nobody chosen yet, or the player left
            if (gone || split() && !v.free && taken.includes(v.player)) {
                const players = order(), there = [...taken, ...opened.map(playerOf)];
                v.player = players.find((n) => !there.includes(n)) || (gone ? players.find((n) => n !== main) || players[0] || 0 : v.player);
            }
            if (!v.free) taken.push(v.player);
        }
        list.forEach(update);
        warn();
    }
    const cardOf = (n) => cards.find((c) => c.n === n && c.card.IsValid());
    function nameOf(n) { const c = cardOf(n); return c ? text(c.card, 'HeroName') : n ? 'Player ' + n : ''; }
    function update(v) {                        // what a view shows
        const { win, small } = v, n = playerOf(v), c = cardOf(n), live = hud.BHasClass('MwLive');
        win.SetAttributeInt('mw_want', v.k ? v.player : n);                     // a free camera also needs somebody
        // A live server sends the abilities of a player only while somebody watches that player, and abilities that never came leave the last
        // player's on the screen. New panels for every player prevent that.
        if (!small.GetChildCount()) buildHud(v);
        else if (live && n && v.bound !== n) buildAbilities(v);
        if (n) v.bound = n;
        makeRoom(v);
        if (v.spare && v.spare.IsValid()) v.spare.visible = !live && chosen.show.souls;     // the server sends the unspent souls of the main view's player only
        if (v.level && v.level.IsValid()) v.level.visible = chosen.show.level;
        const { crosshair, stamina, casts } = chosen.show, seen = { gun: crosshair, button_hints_container: crosshair, dash: stamina, progress: casts };
        for (const part of sightOf(v) ? v.sight.Children() : []) part.style.opacity = seen[part.id] ? null : '0';     // made anew by the game now and then; marks on other heroes would stand where the main view sees them
        const team = win.GetAttributeInt('mw_team', 0), enemy = !!c && c.team === 'TeamEnemy';
        small.SetHasClass('team1', team === 2);
        small.SetHasClass('team2', team === 3);
        win.SetHasClass('MwEnemy', enemy);
        win.SetHasClass('MwNobody', !n);
        win.SetHasClass('MwActive', v === active && several());
        win.SetHasClass('MwMarked', v.flash > ticks);
        win.SetHasClass('MwHeard', v === source());
        win.SetHasClass('MwFlying', freeOf(v) > 0);
        for (const p of [v.title, v.called, small.FindChildTraverse('MwName')]) {
            put(p.GetChild(0), nameOf(n) || 'Free camera');
            put(p.GetChild(1), c ? text(c.card, 'PlayerName') : v.free === 2 ? 'W A S D, Shift, Ctrl, mouse' : '');
        }
        put(v.worth, c ? soulsOf(c.card) : '');
        dress(v, enemy, split());
        if (titles() === 'inside') placeInside(v);
        const dead = n > 0 && win.GetAttributeInt('mw_dead', 0) === 1, wait = dead && c ? text(c.card, 'RespawnTimer') : '';
        const remark = dead && chosen.show.status ? 'DEAD' + (wait ? '  ' + wait : '') : v.k && n && read('mw_main') === n && !state.clean ? 'Also in the main view' : '';
        put(v.note, remark);
        v.note.SetHasClass('MwVisible', remark !== '');
    }
    function save() {
        if (!loaded) return;
        const line = options.line();
        if (line !== saved && !drag) root.SetAttributeString('mw_save', saved = line);
    }
    every(0, guard(() => {
        request();
        hold();
        if (drag) pull();
        cover();
        steer();
        orders();
    }));
    every(0.1, guard(() => { ticks++; if (!loaded) load(); refresh(); sync(); publish(); }));
    every(1, guard(() => { findCards(); if (waiting) useSetup(waiting); menuEntry(); showHelp(); watchRate(); greet(); save(); }));
})(mwOptions(MW_SETTINGS), MW_STOCK);
