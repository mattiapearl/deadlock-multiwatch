// multiwatch.js: more views for the spectator HUD, as windows or as a split screen, and their options panel. build.py puts the settings in
// place of MW_SETTINGS (last line), panels of the game's own HUD in place of MW_STOCK and options.js in front.
//
// View 0 is the game's own main picture, views 1 to 5 are pictures of their own; the user reads 1 to 6. View n has the panel #MwWindow<n> in
// #MwRoot; view 0 needs one for its name, its buttons and the small HUD that the main picture gets in a split screen. A "setup" here is a
// scene for the user. The script talks to the patched client.dll (native/multiwatch.c) through attributes, on #MwRoot:
//   mw_request   set by the game for "spec_track -N" (console or key), set back to 0 here:
//                2 open/close all, 3 next player, 4 previous player, 5 swap with the main view, 6 small HUDs on/off, 8 close all, 9 options,
//                10 split screen or windows, 11 one more view, 12 the next view becomes the active one, 13 and 14 next and previous scene,
//                15 save a scene, 16 free camera, 17 sound of this view, 18 clean picture, 19 messages on/off, 20 the teams change sides,
//                21 and 22 next and previous saved camera, 23 save a camera, 100+n show player n, 200+n use scene n, 300+n go to camera n
//   mw_blocked   1 unless the local player is a spectator; everything stays hidden then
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
    const hud = $.GetContextPanel(), root = hud.FindChildTraverse('MwRoot'), front = hud.FindChildTraverse('MwFront'), watchBox = hud.FindChildTraverse('MwBox'), ground = hud.FindChildTraverse('MwBack');      // the views; what is on top of them; below them our own box with the watched player and what belongs to the game's own picture
    const { rules, about, chosen, keyName } = options, state = chosen.window;          // state: number, place, size and look of the views
    const BOSS = ['team_friendly_container', 'team_enemy_container', 'team_neutral_container'];
    const RATIO = 9 / 16, MIN = rules.window.width.min, MAX = rules.window.width.max, NEW = 480, CANVAS = 1280;     // NEW: width of a window that had no place yet
    const TOP = 186, BOTTOM = 60, MAP = 320, MAP_W = 248;   // in a split screen: down to here there are the portraits with our buttons; height of the replay bar, height and width of the map
    const LOW = 40;                             // so few frames a second are worth a warning
    const OPTIONS_W = 480, OPTIONS_H = 644;     // size of the options panel, as in multiwatch.css
    const MINI = { x: 170, y: 46, w: 288 };     // the window in the preview
    const ICONS = 's2r://panorama/images/', SAVE = 'icons/icon_download.vsvg', TRASH = 'icons/icon_trash.vsvg', PLUS = 'control_icons/plus_png.vtex', CLOSE = 'control_icons/24px/x_close.vsvg';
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
    for (const place of [root, front, watchBox, ground]) for (const old of place.FindChildrenWithClassTraverse('MwMade')) old.DeleteAsync(0);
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
    function tools(v, row) {                    // the buttons of view v: there with the mouse pointer only, see refresh()
        const { k } = v, tool = (id, icon, text, action) => { const b = button(row, id, icon, text, () => { closeStrip(b); choose(v); action(b); }); return b; };
        tool('MwSource', 'icons/icon_eye.vsvg', 'Player or camera', (b) => openStrip('source', v, b));
        glyph(tool('MwLayout', '', 'Layout', (b) => openStrip('layout', v, b)), 'MwGlyphHalf');
        if (k) tool('MwSwap', 'hud/zipline/icon_swap_request.vsvg', keyed('Make this the main view', 'swap'), () => swap(v));
        tool('MwSound', 'icons/icon_sound_on.vsvg', () => keyed(source() === v && k ? 'Sound of the main view again' : 'Hear this view', 'sound')(), () => hear(v));
        tool('MwLook', 'icons/icon_gear.vsvg', 'Look of this view', () => showLook(v));
        if (k) button(row, 'MwClose', CLOSE, () => opened.length > 1 ? 'Close this view' : keyed('Close', 'toggle')(), () => close(v));
        return row;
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

    function makeView(k) {
        const win = root.FindChildTraverse('MwWindow' + k), view = win.FindChildTraverse('MwView');
        const v = { k, win, view, player: 0, provisional: false, free: 0, how: 0, bound: 0, placed: '', dressed: '', flash: 0,      // bound: the player its HUD was made for
            stands: '', stood: '', from: 0, went: 0, fixed: false };            // stands: where its camera was sent, "#3" or a place, until it is steered away; stood: where that turned out to be; from: the saved camera it came from; went: when. fixed: the scene names its player
        const picture = make('Panel', view, 'MwPicture', { hittest: 'true' });  // takes the mouse for the picture
        v.small = make('Panel', view, 'MwHud', { class: 'spec_mode player_selected viewing_as_player view_is_in_eye ShowGoldAndAPOnHud', hittest: 'false' });
        v.bought = make('Panel', view, 'MwBought', { hittest: 'false' });       // the game's notices of purchases, see showPurchases()
        v.note = make('Label', view, 'MwNote', { hittest: 'false' });
        make('Panel', view, 'MwMark', { hittest: 'false' });                    // a frame that says for a moment: this is the active view now
        v.inside = make('Panel', win, 'MwInside', { hittest: 'false' });        // name and team, over the picture and without a background
        v.called = names(v.inside, 'MwCalled', 'true');
        v.club = badge(v.inside, 'MwCalledTeam', 'MwOfTeam');
        v.tools = tools(v, make('Panel', win, 'MwTools', { hittest: 'false' }));
        grab(v, picture, moveWindow);
        grab(v, v.called, moveWindow, () => openStrip('source', v, v.called));
        win.SetPanelEvent('onmousedown', guard(() => choose(v)));               // also on its abilities and items
        win.SetPanelEvent('oncontextmenu', guard(() => { drop(); toggleOptions(); }));
        if (k) for (const [sx, sy, id] of [[-1, -1, 'MwCornerTL'], [1, -1, 'MwCornerTR'], [-1, 1, 'MwCornerBL'], [1, 1, 'MwCornerBR']])
            grab(v, make('Panel', win, id, { class: 'MwCorner', hittest: 'true' }), resizeWindow(sx, sy));
        return v;
    }
    const views = Array.from({ length: rules.window.views.max + 1 }, (_, k) => makeView(k));
    opened = [active = views[1]];
    const mainTools = make('Panel', front, 'MwMainTools', { hittest: 'false' });        // the buttons of the main view while the others are windows
    const launcher = button(mainTools, 'MwOpen', '', keyed('Watch a second player', 'toggle'), () => { state.split = false; open(); });
    glyph(launcher);
    tools(views[0], mainTools);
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
        v.above = badge(small, 'MwAbove', 'MwAbove', true);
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
        placeTeams();
    }

    // ---- teams --------------------------------------------------------------------------------------------------------------------
    // Side 1 is amber, The Hidden King, side 2 sapphire, The Archmother. The teams on them can have names and logos of their own.
    const LOGOS = options.about.logos || [], sideOf = (c) => c.team === 'TeamEnemy' ? 2 : 1;       // [number, name] of the pictures in the folder logos
    const theirName = (side) => $.Localize('#Citadel_Team' + side + '_Name'), ownName = (side) => chosen.teams.names === 'off' ? '' : chosen.teams['name_' + side];
    const logoOf = (side) => chosen.teams.logos && LOGOS.some(([id]) => id === chosen.teams['logo_' + side]) ? chosen.teams['logo_' + side] : '';
    const pictureOf = (logo) => 'url("' + ICONS + 'multiwatch/' + logo + '_png.vtex")';
    function badge(parent, id, cls, player) {   // a line with the logo and the name of a team, and maybe a player of it before them
        const panel = make('Panel', parent, id, { class: cls, hittest: 'false' }), line = make('Panel', panel, '', { class: 'MwBadge', hittest: 'false' }), b = { panel, shown: '' };
        for (const part of player ? ['player', 'logo', 'team'] : ['logo', 'team']) b[part] = make(part === 'logo' ? 'Panel' : 'Label', line, '', { class: 'MwTag_' + part, hittest: 'false' });
        return b;
    }
    function fill(b, side, player = '') {       // side 0: nobody. Beside a player's name the game's own name stands in for a team without one
        const logo = side ? logoOf(side) : '', name = !side ? '' : ownName(side) || (b.player ? theirName(side) : '');
        if (b.player) put(b.player, player);
        put(b.team, name);
        if (logo !== b.shown) b.logo.style.backgroundImage = (b.shown = logo) ? pictureOf(logo) : 'none';
        b.logo.visible = !!logo;
        b.panel.SetHasClass('MwEnemy', side === 2);
        b.panel.SetHasClass('MwEmpty', !name && !logo);
    }
    const plates = [1, 2].map((side) => make('Label', make('Panel', front, '', { class: 'MwUnderBar', hittest: 'false' }), '', { class: 'MwPlate MwPlate' + side, hittest: 'false' }));       // the names of the teams under their souls
    const tagBox = make('Panel', ground, 'MwAboveMain', { hittest: 'false' });                       // for the game's own picture. Left of the abilities: the game writes its messages above them
    const tag = Object.assign({ player: make('Label', tagBox, '', { class: 'MwTag_player', hittest: 'false' }) }, badge(tagBox, '', 'MwTeamLine'));
    const patrons = new Map(), signs = ['', ''], pushed = ['', ''];             // patrons: the pictures with their names in the game, and our lines there
    let bars = [], signature = null;
    const seen = (p) => { for (let up = p; up && up !== hud; up = up.GetParent()) if (!up.IsValid() || !up.visible) return false; return !!p && p.actuallayoutheight > 0; };
    function placeTeams() {                     // every second
        const scale = root.actualuiscale_x;
        bars = ['TeamScoreFriendly', 'TeamScoreEnemy'].map((id) => top && top.FindChildTraverse(id));
        bars.forEach((bar, i) => {
            const at = bar && bar.GetPositionWithinWindow();
            if (at && at.x < 1e5) plates[i].GetParent().style.position = Math.round(at.x / scale + (i ? -3 : 38)) + 'px ' + Math.round((at.y + bar.actuallayoutheight) / scale + 1) + 'px 0px';
            const symbol = bar && bar.FindChildrenWithClassTraverse('TeamIcon')[0], logo = logoOf(i + 1);        // a logo takes the place of the game's symbol
            if (symbol && (logo || signs[i])) {
                symbol.style.backgroundImage = (signs[i] = logo) ? pictureOf(logo) : null;
                const box = symbol.GetParent();     // in the amber bar the game colours symbol and souls dark together: now only the souls
                if (!i) for (const p of [box, ...box.Children()]) p.style.washColor = !logo ? null : p === box || p === symbol ? 'none' : '#201500';
            }
            const charges = top && top.FindChildTraverse(['RejuvenatorFriendly', 'RejuvenatorEnemy'][i]), name = ownName(i + 1);        // the game's own signs there make room for the name
            if (charges && (name || pushed[i])) charges.style.transform = (pushed[i] = name) ? 'translateY( 16px )' : null;
        });
        if (!signature || !signature.IsValid()) signature = hud.Children().filter((p) => ![root, front, watchBox, ground].includes(p)).map((p) => p.FindChildTraverse('hud_signature')).find((p) => p) || null;
        const at = signature && signature.GetPositionWithinWindow();
        if (at && at.x < 1e5) tagBox.style.position = Math.round(at.x / scale - 182) + 'px ' + Math.round(at.y / scale + 145) + 'px 0px';
        nameWinner();
        namePatrons();
        tellMenu();
    }
    // The page after a match belongs to the main menu, a window of its own (menu.js). It hears the names as a line for the console, which does nothing there.
    let toldMenu = '';
    function tellMenu() {
        const { names, logos, name_1, name_2 } = chosen.teams;
        const hex = (name) => encodeURIComponent(name.replace(/[\ud800-\udfff]/gu, '')).replace(/%(..)|./g, (c, code) => (code || c.charCodeAt(0).toString(16)).toLowerCase()) || '-';
        const line = `echo mw_teams ${names} ${+!!logos} ${hex(name_1)} ${hex(name_2)} ${logoOf(1) || '-'} ${logoOf(2) || '-'}`;
        if (line !== toldMenu) command(toldMenu = line);
    }
    // "Item purchased": the patched client has the game make its notice for the player of every view, and writes the number of the view + 1 on
    // it. The game keeps each notice and removes it after some seconds, so here it only moves to its view, or becomes invisible.
    const boughtMain = make('Panel', ground, 'MwBoughtMain', { hittest: 'false' });                 // the notices of the main view over the whole screen, where the game puts them
    const boughtBy = (v) => (v.k ? [v.bought] : [v.bought, boughtMain]).flatMap((p) => p.Children());
    function showPurchases() {                  // ten times a second. The game never takes back a notice that was moved, so its time is kept here
        const all = hud.FindChildTraverse('ToastManager');
        for (const notice of all ? all.Children() : []) {
            const v = notice.BHasClass('QuickbuyPurchaseToast') && views[notice.GetAttributeInt('mw_view', 0) - 1];
            if (!v) continue;
            notice.SetParent(v.k || split() ? v.bought : boughtMain);
            notice.SetAttributeInt('mw_since', ticks);
        }
        boughtMain.visible = !split() && options.seen(0, 'purchases');
        for (const v of views) for (const notice of boughtBy(v)) {
            const left = notice.GetAttributeInt('mw_since', 0) + 10 * sees(v, 'purchase_time') - ticks;
            notice.SetHasClass('MwGone', left <= 3);
            if (left <= 0) notice.DeleteAsync(0);
        }
    }
    function showTeams() {                      // ten times a second
        const on = ready();
        plates.forEach((plate, i) => {
            put(plate, ownName(i + 1));
            plate.visible = !!plate.text && on && seen(bars[i]);
        });
        const c = on && !split() && cards.find((card) => card.n === read('mw_main'));
        tagBox.visible = !!c && c.card.IsValid() && options.seen(0, 'name_above') && seen(signature);
        if (tagBox.visible) fill(tag, sideOf(c), text(c.card, 'PlayerName'));
        for (const [title, { panel }] of patrons) {
            const at = title.IsValid() && seen(title) && title.GetPositionWithinWindow(), scale = root.actualuiscale_x;
            panel.visible = on && !!at && at.x < 1e5;
            if (!panel.visible) continue;
            panel.style.position = Math.round(at.x / scale) + 'px ' + Math.round(at.y / scale) + 'px 0px';
            panel.style.width = Math.round(title.actuallayoutwidth / scale) + 'px';
            panel.style.height = Math.round(title.actuallayoutheight / scale) + 'px';
        }
    }
    function namePatrons() {                    // while a base is under attack the game shows the name of its patron, as a picture
        for (const [title, { panel }] of patrons) if (!title.IsValid()) {
            panel.DeleteAsync(0);
            patrons.delete(title);
        }
        if (middle && middle.IsValid()) [1, 2].forEach((side) => {
            const box = middle.FindChildTraverse(BOSS[side - 1]), name = ownName(side), below = chosen.teams.names === 'below';
            for (const boss of box ? box.FindChildrenWithClassTraverse('is_titan') : []) {
                const title = boss.FindChildTraverse('patron_logo');
                if (!title || !name && !patrons.has(title)) continue;
                if (!patrons.has(title)) patrons.set(title, badge(front, '', 'MwPatron'));
                const line = patrons.get(title);
                fill(line, name ? side : 0);
                line.panel.SetHasClass('MwUnder', below);
                line.panel.SetHasClass('MwSmall', title.actualuiscale_x < .9 * root.actualuiscale_x);        // beside other views
                title.style.backgroundImage = name && !below ? 'none' : null;
                title.style.backgroundSize = name && below ? 'auto 36px' : null;
                title.style.backgroundPosition = name && below ? '50% 0%' : null;
            }
        });
    }
    function nameWinner() {                     // at the end of a match the game says in large letters who won
        const line = hud.FindChildTraverse('TeamResultsTop'), side = line ? [1, 2].find((n) => ownName(n) && line.text === theirName(n)) : 0;
        if (!side) return;
        let box = line;
        while (box && box.paneltype !== 'CitadelHudMatchEnd') box = box.GetParent();
        const name = $.HTMLEscape(ownName(side));
        (box || line).SetDialogVariable('team_name', chosen.teams.names === 'below' ? theirName(side) + '<br>' + name : name);
    }
    function swapTeams() {
        change(() => options.swapTeams());
        tell('Teams: ' + [1, 2].map((side) => ownName(side) || theirName(side)).join(' - '));
    }
    function placePickers() {                   // a small button below every portrait: show this player in the active view
        cards.forEach((c, i) => {               // they are ours, not the cards' children: our stylesheet does not reach into the cards
            if (!picks[i]) {
                const pick = picks[i] = make('Button', front, '', { class: 'MwButton MwPick' });
                front.MoveChildBefore(pick, mainTools);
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
    const pointed = () => ready() && cursor() && !state.clean && !hud.BHasClass('MwBoard');         // the mouse pointer is there for our buttons
    function showButtons() {                    // the ones below the portraits
        const on = pointed() && state.buttons;
        picks.forEach((pick, i) => {
            const c = cards[i], v = c && state.open && viewOf(c.n);
            pick.visible = on && !!c && c.card.IsValid() && c.card.actuallayoutheight > 0;
            pick.SetHasClass('MwChosen', !!v);
            pick.SetHasClass('MwActive', !!v && v === active && several());
        });
    }
    const present = (n) => n > 0 && (read('mw_players') >> (n - 1) & 1) === 1;
    const seated = () => root.GetAttributeInt('mw_blocked', 1) === 0 && hud.BHasClass('joined_team');
    const ready = () => seated() && read('mw_players') !== 0;
    let tried = -20;
    function sit() {                            // this copy of the game only ever watches: it presses "Spectate" by itself and never touches the hero buttons
        if (hud.BHasClass('joined_team') || ticks - tried < 20) return;
        const buttons = hud.FindChildrenWithClassTraverse('SpectateButton').filter((b) => b.BHasClass('JoinTeamButton') && b.visible && b.actuallayoutwidth > 0);
        if (buttons.length !== 1) return;
        tried = ticks;
        $.DispatchEvent('Activated', buttons[0], 'mouse');
    }
    function order() {                          // player numbers in top bar order; plain number order while there is no top bar
        const list = cards.filter((c) => c.card.IsValid()).map((c) => c.n);
        for (let n = 1; n <= 30; n++) if (!list.includes(n)) list.push(n);
        return list.filter(present);
    }

    // ---- actions ------------------------------------------------------------------------------------------------------------------
    const split = () => state.open && state.split;
    const inUse = () => state.open ? [views[0], ...opened] : [views[0]];        // the views in the order of their numbers, 0 is the main one
    const number = (v) => opened.indexOf(v) + 1;
    const sees = (v, name) => options.seen(number(v), name);                    // a part of its look
    const several = () => split() || opened.length > 1 || !active.k;            // then it shows which one is the active one
    const selected = () => state.open ? active : views[0];
    const source = () => state.sound < 0 ? selected() : inUse()[state.sound] || views[0];           // the view that is heard
    function fit() {                            // as many views as chosen, and one of them active
        state.views = clamp(Math.round(state.views), 1, rules.window.views.max);
        opened = opened.slice(0, state.views);
        for (const v of views) if (v.k && opened.length < state.views && !opened.includes(v)) { Object.assign(v, { player: 0, free: 0, provisional: false, fixed: false }); opened.push(v); }
        if (!state.open || !inUse().includes(active)) active = opened[0];
        if (state.sound >= inUse().length) state.sound = 0;
    }
    const playerOf = (v) => !v.k ? read('mw_main') : v.free ? 0 : v.player;      // 0: a free camera
    const viewOf = (n) => inUse().find((v) => playerOf(v) === n);
    const titleOf = (v) => nameOf(playerOf(v)) || Object(options.camera(spotOf(v))).name || 'Free camera';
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
        if (v.k) { film(v, 0); v.player = n; v.provisional = false; } else watch(n);
        refresh();
    }
    function take(v, n) {                       // the same, but the view that has that player gets what this one shows
        const there = viewOf(n);
        if (!there || there === v) return show(n, v);
        exchange(v, there);
        if (v.k && there.k) choose(there);      // it has the place of the other one now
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
        const main = freeOf(views[0]) ? 0 : read('mw_main'), other = playerOf(v), here = standing(v), there = standing(views[0]);
        if (!state.open || !(v.free ? here : present(other))) return;
        if (!v.free && dead(other)) return refuse(nameOf(other) + ' is dead and cannot be in the main view before the respawn');
        if (v.free) film(views[0], 2, here); else watch(other);
        if (!main && !there) return step(1, v); // nothing to trade with, so the view moves on
        if (main) { v.player = main; v.provisional = false; }
        film(v, main ? 0 : 1, there);
        refresh();
    }
    function exchange(a, b) {                   // two views change places, with what they show and the sound
        if (!a.k || !b.k) return swap(a.k ? a : b);
        const [i, j] = [number(a), number(b)];
        [opened[i - 1], opened[j - 1]] = [b, a];
        state.sound = state.sound === i ? j : state.sound === j ? i : state.sound;
        refresh();
    }

    // The main view has the game's own free camera (observer mode 4); the other views have one of ours, which can also stand still.
    const eye = (v) => v.win.GetAttributeString('mw_eye', '');                  // where the camera is: "x y z pitch yaw"
    const freeOf = (v) => v.k ? v.free : (asked ? asked < 0 : !read('mw_main')) ? 2 : 0;
    const spotOf = (v) => freeOf(v) && v.stands[0] === '#' ? Number(v.stands.slice(1)) : 0;         // the saved camera it stands at
    const standing = (v) => freeOf(v) && v.stands || eye(v);
    function film(v, how, at = '') {            // 0: the camera follows the player, 1: it stands still, 2: keys and mouse steer it; at: where it goes first, a place or a saved camera, "#3". Every camera goes through here, so that a path could drive it some day
        const place = options.where(at);
        if (!how || at) Object.assign(v, { stands: how ? at : '', stood: '', went: ticks, from: how && at[0] === '#' ? Number(at.slice(1)) : 0 });
        if (v.k) {
            v.free = how;
            if (how && place) {
                if (!v.how) v.win.SetAttributeInt('mw_free', v.how = 1);        // first: a picture in between would put it back to the player
                v.win.SetAttributeString('mw_goto', place);
            }
        } else if (how) {
            awaited = 0;
            asked = -1;                                                         // its player may be in another view from now on
            askedAt = ticks;
            command('spec_mode 4');
            if (place) command('spec_goto ' + place);
        } else watch(present(v.player) ? v.player : order()[0]);
    }
    function moved(a, b) {                      // whether two places are not the same
        const [p, q] = [a, b].map((at) => at.split(' ').map(Number));
        return p.some((n, i) => Math.abs(n - q[i]) > (i < 3 ? 1 : .5));
    }
    function settle() {                         // ten times a second: a camera that was steered away does not stand at its place any longer
        for (const v of views) {
            if (!freeOf(v)) { v.stands = ''; v.from = 0; }
            const now = v.stands && eye(v);
            if (!now) continue;
            if (v.stood) { if (moved(v.stood, now)) v.stands = ''; }
            else if (!moved(options.where(v.stands), now) || ticks - v.went > 9) v.stood = now;         // it takes a moment to get there
        }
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
    function toCamera(n, v = selected()) {      // this view stands at saved camera n; the key for the free camera steers it from there
        const c = options.camera(n);
        if (!c) return refuse('There is no camera ' + n + '.');
        if (!ready()) return;
        if (!v.k) halt();
        film(v, v.k ? 1 : 2, '#' + n);
        tell(c.name);
        refresh();
    }
    function stepCamera(direction, v = selected()) {
        const all = chosen.cameras, at = all.findIndex((c) => c.number === (spotOf(v) || v.from));
        if (!all.length) return refuse('No camera is saved yet.');
        toCamera(all[(Math.max(at, direction < 0 ? 0 : -1) + direction + all.length) % all.length].number, v);
    }
    function saveCamera(v = selected(), n = 0) {            // the place where this view is now, as one more camera or as that of camera n
        const at = eye(v), old = options.camera(n);
        if (!at) return refuse('This view has no place yet.');
        if (old) old.at = at; else n = options.addCamera({ at });
        if (!n) return refuse('There are ' + chosen.cameras.length + ' cameras already, more are not possible.');
        for (const o of views) if (spotOf(o) === n) o.stands = '';              // the others stay where it was
        if (freeOf(v)) Object.assign(v, { stands: '#' + n, stood: at, from: n });
        tell(options.camera(n).name + ' saved');
        refresh();
    }
    function removeCamera(n) {                  // who stands there stays there
        for (const v of views) {
            if (v.stands === '#' + n) v.stands = options.where(v.stands);
            if (v.from === n) v.from = 0;
        }
        change(() => options.dropCamera(n));
    }

    function hear(v = selected()) {             // the sound of this view, or of the main view again
        state.sound = source() === v ? 0 : inUse().indexOf(v);
        const now = source();
        tell('Sound: ' + (now.k ? titleOf(now) : 'main view'));
        refresh();
    }
    function hearActive() {
        state.sound = -1;
        tell('Sound: always the active view');
        refresh();
    }
    function open() { state.open = true; refresh(); }
    function close(v) {                         // this view, or all of them
        if (v && !opened.includes(v)) return;
        if (v && opened.length > 1) {
            const last = opened.length, spots = opened.map((_, i) => kept(i + 1)), [own] = spots.splice(number(v) - 1, 1);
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
    function setViews(count) {                  // so many besides the main one
        if (!count) return close();
        Object.assign(state, { open: true, views: count });
        refresh();
    }
    function setLayout(how) {                   // windows, or a split screen with equal parts or a larger main view
        Object.assign(state, { open: true, split: how !== 'windows' }, how === 'windows' ? {} : { tiles: how });
        refresh();
    }
    function toggleSplit() { setLayout(split() ? 'windows' : state.tiles); }
    function select() {                         // the next view becomes the active one
        const list = inUse();
        if (state.open) choose(list[(list.indexOf(active) + 1) % list.length]);
    }
    function toggleHud() { change(() => options.set('window', 'hud', !state.hud)); }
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
    const toggle = () => state.open ? close() : open();
    const has = (cls) => { for (let p = hud; p; p = p.GetParent()) if (p.BHasClass(cls)) return true; return false; };
    const hidden = () => ['MwCovered', 'HudHidden', 'ShowEscapeMenu', 'HudTakeoverEnabled'].some(has);      // the game shows something else, and the stylesheet takes the views away
    function usable() {                         // the hotkeys leave the shop, the menu and a chat message alone
        const chat = hud.FindChildTraverse('ChatInput');
        return ready() && !hidden() && !(chat && chat.BHasKeyFocus());
    }

    // ---- scenes -------------------------------------------------------------------------------------------------------------------
    // A scene ("setup") says how many views there are, where, which one is heard, how they look and what they show: the player at a place in
    // the top bar, a saved camera, any other place, or whoever is there. The one in use stays in use when something is changed by hand.
    const seat = (n) => cards.findIndex((c) => c.n === n) + 1;                  // the player's place in the top bar, from the left; 0: none
    const placeOf = (v) => { const { x, y, w } = spot(v); return [x, y, w].join(' '); };
    const asPlace = (text) => { const [x, y, w] = text.split(' ').map(Number); return { x, y, w }; };
    const cameraOf = (w, i) => w.camera;
    const soundOf = (setup) => setup.sound < setup.views.length ? setup.sound : 0;
    const meantBy = (w) => { const c = cards[w.player - 1]; return c && present(c.n) ? c.n : 0; };         // the player it names; 0: whoever is there
    let waiting = 0, began = 0;                 // a scene put off because the portraits of its players are not there yet; when the match appeared
    function laidOut(setup) {                   // whether the views are where the scene has them, and the sound
        const list = inUse(), there = setup.views;
        if (list.length !== there.length || state.sound !== soundOf(setup)) return false;
        if (!state.open || state.split) return !state.open || setup.split && state.tiles === setup.tiles;
        return !setup.split && there.every((w, i) => !i || !w.place || JSON.stringify(spot(list[i])) === JSON.stringify(inside(asPlace(w.place), list[i])));
    }
    function showing(setup) {                   // whether they show what the scene says
        return inUse().every((v, i) => {
            const w = setup.views[i], at = cameraOf(w, i), n = meantBy(w);
            return at ? freeOf(v) && v.stands === at : !freeOf(v) && (!n || (i ? [playerOf(v)] : [asked || playerOf(v), awaited]).includes(n));
        });
    }
    function changed() {                        // whether saving the scene in use would change it
        const setup = options.scene(), worn = ({ look }, name) => look[name] === undefined ? options.valueAt('all', name) : look[name];
        if (!setup || waiting) return false;
        return !laidOut(setup) || ready() && !showing(setup)
            || setup.views.some(({ look }, i) => Object.keys(about.look).some((name) => options.seen(i, name) !== (look[name] === undefined ? worn(setup, name) : look[name])));
    }
    function useSetup(n) {
        const setup = chosen.setups[n - 1];
        if (!setup) return;
        state.scene = n;
        options.wear();
        waiting = awaited = 0;
        findCards();
        if (ticks - began < 50 && setup.views.some((w) => w.player && !cards[w.player - 1]) && order().some((p) => !cardOf(p))) {
            waiting = n;                        // a second later once more
            return tell(setup.name + ', as soon as the portraits are there');
        }
        const there = setup.views, wanted = there.map(meantBy);
        halt();
        state.open = there.length > 1;
        if (state.open) Object.assign(state, { views: there.length - 1, split: setup.split }, setup.split ? { tiles: setup.tiles } : {});
        state.sound = soundOf(setup);
        fit();
        there.forEach((w, i) => { if (i && w.place && !setup.split) keep(i, asPlace(w.place)); });
        let later = 0;
        if (ready()) {
            const list = inUse(), main = freeOf(views[0]) ? 0 : read('mw_main'), at = there.map(cameraOf);
            const seen = list.map((v, i) => at[i] ? 0 : wanted[i] || (!i ? main : wanted.includes(v.player) ? 0 : v.player));
            if (seen[0] !== main && dead(seen[0])) { later = seen[0]; seen[0] = main; }
            if (!at[0] && (later || !wanted[0]) && (!main || seen.lastIndexOf(main) > 0))           // nobody there yet, or another view takes over the player of the main view
                seen[0] = [views[0].player, ...order()].find((p) => present(p) && !seen.includes(p) && !dead(p)) || main;
            list.forEach((v, i) => {
                v.fixed = false;
                if (at[i]) film(v, i ? 1 : 2, at[i]);
                else if (!i) { if (seen[0] && seen[0] !== main) watch(seen[0]); }
                else { film(v, 0); v.player = seen[i]; if (wanted[i]) v.provisional = false; }      // 0: refresh() finds somebody
            });
            awaited = later;
        }
        tell(setup.name + (later ? '. ' + waitText() : ''));
        refresh();
    }
    function stepSetup(direction) {
        const n = chosen.setups.length, at = state.scene || (direction > 0 ? 0 : 1);
        if (n) useSetup((at - 1 + direction + n) % n + 1);
    }
    function saveSetup(n = 0) {                 // what is on the screen, as one more scene or in place of scene n
        const old = chosen.setups[n - 1], list = inUse(), on = ready(), { look, views: own } = options.worn(list.length);
        if (n && !old) return;
        for (const v of list) if (on && freeOf(v) && !v.stands) v.stands = v.stood = eye(v);
        const setup = { name: old ? old.name : '', key: old ? old.key : '', split: split(), tiles: state.tiles, sound: state.sound, look, views: list.map((v, i) => {
            const known = old && old.views[i], fixed = known ? known.player > 0 : !!old && v.fixed, was = Object(known);         // a player who was chosen stays chosen; without a match nobody is there to be seen
            return { player: !on ? was.player : freeOf(v) || !fixed ? 0 : seat(!i && awaited || playerOf(v)) || was.player, camera: !on ? was.camera : freeOf(v) ? v.stands : '',
                place: i && !state.split ? placeOf(v) : '', look: own[i] };
        }) };
        if (old) chosen.setups[n - 1] = options.make(setup) || old; else n = options.add(setup);
        if (!n) return refuse('There are ' + chosen.setups.length + ' scenes already, more are not possible.');
        state.scene = n;
        change(options.wear);
        tell((old ? 'Saved again: ' : 'Saved: ') + options.scene().name);
    }
    const removeSetup = (n) => change(() => options.drop(n));           // the screen stays as it is
    function decideSource(i, player, camera = 0) {          // what view i of the scene in use shows, kept and shown at once; neither player nor camera: whoever is there
        const there = Object(options.scene()).views || [], w = there[i], v = inUse()[i];
        for (const other of there) if (player && other.player === player) other.player = 0;
        if (w) Object.assign(w, { player, camera: camera ? '#' + camera : '' });
        if (v && ready()) {
            if (camera) toCamera(camera, v); else if (player && cards[player - 1]) take(v, cards[player - 1].n); else if (freeOf(v)) film(v, 0);
            inUse()[i].fixed = player > 0;      // another view may be at this place now
        }
        refresh();
    }

    const ACTIONS = { toggle, split: toggleSplit, add: () => add(), select, next: () => step(1), previous: () => step(-1), swap: () => swap(), camera: () => toggleFree(),
        camera_save: () => saveCamera(), camera_next: () => stepCamera(1), camera_previous: () => stepCamera(-1), sound: () => hear(), hud: toggleHud,
        options: toggleOptions, setup_next: () => stepSetup(1), setup_previous: () => stepSetup(-1), clean: toggleClean, swap_teams: swapTeams };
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
        const has = (thing) => thing.key === key, n = chosen.setups.findIndex(has) + 1, c = chosen.cameras.find(has), action = Object.keys(ACTIONS).find((name) => chosen.keys[name] === key);
        if (n) useSetup(n); else if (c) toCamera(c.number); else if (action) ACTIONS[action]();
    }
    function request() {
        const n = read('mw_request');
        if (!n) return;
        root.SetAttributeInt('mw_request', 0);
        if (n > 300) return toCamera(n - 300);
        if (n > 200) return useSetup(n - 200);
        if (n > 100) return show(n - 100);
        const action = { 2: toggle, 3: ACTIONS.next, 4: ACTIONS.previous, 5: swap, 6: toggleHud, 8: close, 9: toggleOptions, 10: toggleSplit, 11: add, 12: select,
            13: ACTIONS.setup_next, 14: ACTIONS.setup_previous, 15: saveSetup, 16: ACTIONS.camera, 17: ACTIONS.sound, 18: toggleClean, 19: toggleMessages, 20: swapTeams,
            21: ACTIONS.camera_next, 22: ACTIONS.camera_previous, 23: ACTIONS.camera_save }[n];
        if (action) action();
    }

    // ---- the dock -----------------------------------------------------------------------------------------------------------------
    // dock.py shows a page with all of this for a browser, OBS or a Stream Deck. Its orders come in as text, and it gets to know what is on the screen.
    // Views are 0 (the main one) to 5 there, players 1 to 12 from left to right, scenes and saved cameras have their numbers.
    let done = read('mw_order_n'), sent = '';
    function spelled(hex) {                     // an order has only small letters and digits, so a name comes as the bytes of its UTF-8, as hex digits
        try { return /^([0-9a-f]{2})*$/.test(hex) ? decodeURIComponent(hex.replace(/../g, '%$&')) : undefined; } catch (error) { return undefined; }
    }
    const digits = (word) => /^\d\d?$/.test(word) ? Number(word) : -1, when = (thing, act) => !!thing && act(thing);            // false: there is nothing like that
    const viewAt = (word) => word === undefined ? selected() : /^\d$/.test(word) ? inUse()[word] : undefined, otherAt = (word) => { const v = viewAt(word); return v && v.k ? v : undefined; };
    const sceneAt = (word) => word === undefined ? state.scene : chosen.setups[digits(word) - 1] ? digits(word) : 0, cameraAt = (word) => options.camera(digits(word)) ? digits(word) : 0;
    const scopeAt = (word) => word === 'all' || word === 'scene' && state.scene ? word : /^\d$/.test(word) && inUse()[word] ? Number(word) : undefined;
    const partOf = (word) => Object(options.looks[word])[1], ofLook = (word) => partOf(word) in about.look;                     // of the look of the views
    function renamed(thing, hex = '') {         // no name: the one with its number
        const name = spelled(hex);
        return !!thing && (name === '' || options.fits(about.setup.name, name)) && change(() => options.rename(thing, name));
    }
    function sourced(word, what = '') {         // "3" or "c3"
        const i = digits(word), n = digits(what), c = what[0] === 'c' ? cameraAt(what.slice(1)) : 0;
        return !!(inUse()[i] || Object(options.scene()).views && options.scene().views[i]) && (c > 0 || n >= 0 && n <= 12) && decideSource(i, Math.max(n, 0), c);
    }
    function decided(scope, word, value) {
        const at = scopeAt(scope), now = at !== undefined && ofLook(word) && !(options.whole(word) && typeof at === 'number') ? options.meant(word, value, at) : undefined;
        return now !== undefined && change(() => options.decide(at, partOf(word), now));
    }
    const ORDERS = {                            // how many words can follow, and what it does; false: that makes no sense
        'setup next': [0, () => stepSetup(1)], 'setup previous': [0, () => stepSetup(-1)], 'setup save': [0, () => saveSetup()], 'setup update': [1, (n) => when(sceneAt(n), saveSetup)],
        'setup delete': [1, (n = '') => when(sceneAt(n), removeSetup)], setup: [1, (n = '') => when(sceneAt(n), useSetup)], setupname: [2, (n = '', name) => renamed(chosen.setups[sceneAt(n) - 1], name)],
        windows: [0, toggle], split: [0, toggleSplit], tiles: [0, () => { state.tiles = state.tiles === 'main' ? 'equal' : 'main'; refresh(); }],
        layout: [1, (how) => LAYOUTS.includes(how) && setLayout(how)],
        views: [1, (n) => digits(n) >= 0 && digits(n) <= rules.window.views.max && setViews(digits(n))], add: [0, () => add()], source: [2, sourced],
        next: [0, () => step(1, selected())], previous: [0, () => step(-1, selected())], player: [2, (n, view) => !!cards[digits(n) - 1] && when(viewAt(view), (v) => show(cards[digits(n) - 1].n, v))],
        close: [1, (view) => when(otherAt(view), close)], main: [1, (view) => when(otherAt(view), swap)], select: [1, (view) => when(viewAt(view), choose)],
        'sound active': [0, hearActive], sound: [1, (view) => when(viewAt(view), hear)], free: [1, (view) => when(viewAt(view), toggleFree)],
        'camera next': [1, (view) => when(viewAt(view), (v) => stepCamera(1, v))], 'camera previous': [1, (view) => when(viewAt(view), (v) => stepCamera(-1, v))],
        'camera save': [1, (view) => when(viewAt(view), (v) => saveCamera(v))], 'camera update': [2, (n, view) => !!cameraAt(n) && when(viewAt(view), (v) => saveCamera(v, cameraAt(n)))],
        'camera delete': [1, (n) => when(cameraAt(n), removeCamera)], camera: [2, (n, view) => !!cameraAt(n) && when(viewAt(view), (v) => toCamera(cameraAt(n), v))],
        cameraname: [2, (n, name) => renamed(options.camera(cameraAt(n)), name)],
        look: [3, decided], reset: [1, (scope) => scope !== 'all' && scopeAt(scope) !== undefined && change(() => options.resetLook(scopeAt(scope)))],
        style: [2, (word, scope = state.scene ? 'scene' : 'all') => scopeAt(scope) !== undefined && when(options.styleOf(word), (n) => change(() => options.useStyle(scopeAt(scope), n)))],
        set: [2, (word, value) => { const now = options.looks[word] && options.meant(word, value); return now !== undefined && change(() => options.set(...options.looks[word], now)); }],
        hud: [0, toggleHud], clean: [0, toggleClean], messages: [0, toggleMessages], 'teams swap': [0, swapTeams],
        team: [2, (side, name = '') => /^[12]$/.test(side) && options.fits(rules.teams['name_' + side], spelled(name)) && change(() => options.set('teams', 'name_' + side, spelled(name)))],
        logo: [2, (side, id = '') => /^[12]$/.test(side) && (!id || LOGOS.some(([n]) => n === id)) && setLogo(side, id)],
    };
    function obey(text) {                       // for example "player 3 1"; says whether it could be done
        const words = text.split(' '), two = words.slice(0, 2).join(' '), there = (name) => Object.prototype.hasOwnProperty.call(ORDERS, name), name = there(two) ? two : words[0];
        const given = words.slice(name.split(' ').length);
        if (!ready() || !there(name) || given.length > ORDERS[name][0]) return false;
        refused = false;
        return ORDERS[name][1](...given) !== false && !refused;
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
    function drawing({ split, tiles, views: there }) {                          // where the views of a scene are, the same way
        if (split) return mwTiles(there.length, tiles === 'main');
        return there.map((w, i) => {
            const at = i && (w.place ? w.place.split(' ').map(Number) : Object.values(kept(i) || {}));
            return !i ? [0, 0, 240, 240] : at.length ? share(at[0], at[1], at[2], at[2] * RATIO) : [178, 42 + 36 * (i - 1), 58, 34];
        });
    }
    const onScreen = () => ({ split: split(), tiles: state.tiles, views: inUse().map((v) => ({ place: v.k && !state.split ? placeOf(v) : '' })) });
    const sourceOf = ({ player, camera }) => !camera ? player : camera[0] === '#' ? 'c' + camera.slice(1) : 'free';
    function publish() {
        if (!read('mw_docked')) return;
        const list = inUse(), on = ready(), { looks } = options, own = options.worn(list.length);
        const all = (words, value) => words.reduce((out, word) => { if (value(word) !== undefined) out[word] = value(word); return out; }, {});
        const look = (from) => all(Object.keys(looks).filter(ofLook), (word) => from(partOf(word)));
        const now = JSON.stringify({ blocked: !on, selected: list.indexOf(selected()), sound: list.indexOf(source()), sound_active: state.sound < 0, windows: state.open, split: state.split,
            larger: state.tiles === 'main', hud: state.hud, clean: state.clean, messages: state.messages !== 'none', options: all(Object.keys(looks), (word) => chosen[looks[word][0]][partOf(word)]),
            look: { all: look((name) => options.valueAt('all', name)), scene: look((name) => own.look[name]), views: own.views.map((view) => look((name) => view[name])) },
            said: spoken, max: rules.window.views.max + 1, setup: state.scene, changed: on && changed(),
            players: !on ? [] : cards.slice(0, 12).filter((c) => c.card.IsValid()).map((c) => ({ n: seat(c.n), hero: nameOf(c.n), name: text(c.card, 'PlayerName'),
                team: sideOf(c) - 1, dead: c.card.BHasClass('Dead') })),
            views: !on ? [] : drawing(onScreen()).map(([x, y, w, h], k) => ({ k, player: seat(playerOf(list[k])), free: freeOf(list[k]), camera: spotOf(list[k]), x, y, w, h,
                fps: list[k].k ? perSecond(list[k].win.GetAttributeInt('mw_time', 0)) : fps() })),
            setups: chosen.setups.map((setup) => ({ name: setup.name, key: keyName(setup.key), views: drawing(setup), sources: setup.views.map(sourceOf), fps: expected(setup) })),
            cameras: chosen.cameras.map((c) => ({ n: c.number, name: c.name, key: keyName(c.key) })),
            teams: [1, 2].map((side) => ({ name: chosen.teams['name_' + side], logo: chosen.teams['logo_' + side], game: theirName(side) })), logos: LOGOS,
            styles: options.styles.map((style) => style.name), style: { all: options.styleAt('all'), scene: options.styleAt('scene'), views: list.map((_, i) => options.styleAt(i)) } });
        if (now === sent) return;
        root.SetAttributeString('mw_state', sent = now);
        root.SetAttributeInt('mw_states', read('mw_states') + 1);
    }

    // ---- frame rate ---------------------------------------------------------------------------------------------------------------
    // Every view is a whole picture more for the game to draw, so what it costs is said when there are more of them than ever since the start,
    // and once more when the game stays slow.
    let told = 0, drawn = 1, most = 2, slow = 0, slowest = 1;   // number of the last notice; pictures now; the most so far; seconds below LOW; pictures when that was said
    const perSecond = (t) => t > 0 ? Math.round(1e6 / t) : 0, fps = () => perSecond(read('mw_time'));
    // What the scenes will run at, for the dock: as measured since the start in the same arrangement with as many views. For the others the table
    // in the README (section "Frame rate") says how arrangements compare, and the measured ones next to it how fast this computer is now.
    const RATES = { windows: [144, 114, 99, 90, 80, 62], equal: [144, 113, 88, 71, 62, 53], main: [144, 114, 94, 71, 61, 49] };
    const measured = {};                        // arrangement: { rate: from the table, time: average of one picture in microseconds, n }
    const arrangement = (at) => [at.split ? at.tiles === 'main' ? 'main' : 'equal' : 'windows', at.views.length];
    let arranged = '', settled = 0;             // the arrangement on the screen, and for how many seconds
    function measure() {                        // every second
        const at = arrangement(onScreen()), t = read('mw_time'), name = at.join();
        settled = name === arranged ? settled + 1 : 0;
        arranged = name;
        if (settled < 3 || !(t > 0) || !ready() || hud.BHasClass('MwCovered')) return;     // before that, half of it belongs to the one before
        const m = measured[name] = measured[name] || { rate: RATES[at[0]][at[1] - 1], time: 0, n: 0 };
        m.n = Math.min(m.n + 1, 30);            // slow pictures count in full: that is what the scene costs
        m.time += (t - m.time) / m.n;
    }
    function expected(setup) {                  // [frames per second, measured?]
        const at = arrangement(setup), own = measured[at.join()], rate = RATES[at[0]][at[1] - 1], all = Object.values(measured).sort((a, b) => b.rate - a.rate);
        if (own || !all.length) return [own ? perSecond(own.time) : 0, !!own];
        const light = all.filter((m) => m.rate >= rate).pop(), heavy = all.find((m) => m.rate <= rate), known = light || heavy;      // with less and with more to draw
        if (!light || !heavy) return [perSecond(known.time * known.rate / rate), false];
        const part = light.rate > heavy.rate ? (1 / rate - 1 / light.rate) / (1 / heavy.rate - 1 / light.rate) : 0;
        return [perSecond(light.time + part * (heavy.time - light.time)), false];
    }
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
    const edgeOf = (v) => 2 * sees(v, 'border');
    // A place is the corner, border included, and the width of the picture. It is kept under the window's number among the open ones, so that the next time
    // finds the windows 1 to n where they were left, whichever has been closed.
    function kept(n) {
        const [x, y, w] = n === 1 ? [state.x, state.y, state.width] : chosen.places['window_' + n].split(' ').map(Number);
        return w ? { x, y, w } : null;
    }
    function keep(n, { x, y, w }) { if (n === 1) Object.assign(state, { x, y, width: w }); else chosen.places['window_' + n] = [x, y, w].join(' '); }
    function inside({ x, y, w }, v) {           // the same place, or the nearest one on this screen
        const s = screen(), edge = edgeOf(v);
        w = Math.round(clamp(w, MIN, Math.min(MAX, s.w - edge, (s.h - edge) / RATIO)));
        return { w, x: Math.round(clamp(x, 0, s.w - w - edge)), y: Math.round(clamp(y, 0, s.h - Math.round(w * RATIO) - edge)) };
    }
    const spot = (v) => inside(kept(number(v)) || gap(v), v);                   // where window v is; a smaller screen changes nothing about what is kept
    function gap(v) {                           // a place for a new window: at the edges, where it covers no other window
        const s = screen(), w = NEW, edge = edgeOf(v), width = w + edge, height = w * RATIO + edge, space = 22;
        const others = opened.filter((o) => o !== v && kept(number(o))).map((o) => Object.assign(spot(o), { edge: edgeOf(o) }));
        const free = (x, y) => others.every((o) => x + width <= o.x || o.x + o.w + o.edge <= x || y + height <= o.y || o.y + o.w * RATIO + o.edge <= y);
        for (const x of [space, s.w - width - space, 2 * space + width, s.w - 2 * (width + space)])
            for (let y = TOP; y + height <= s.h - BOTTOM; y += height + 8) if (free(x, y)) return { x, y, w };
        return { x: space * number(v), y: TOP + space * number(v), w };
    }
    function place(v, at) {                     // window v; at: a new place for it, which is kept
        const s = screen(), edge = edgeOf(v);
        if (!(s.w > 0 && s.h > 0)) return;                                      // no layout yet
        if (at || !kept(number(v))) keep(number(v), at ? inside(at, v) : spot(v));
        const { x, y, w } = spot(v), h = Math.round(w * RATIO);
        lay(v, { x, y, width: w + edge, height: h + edge, h, scale: w / CANVAS, sheet: [CANVAS, CANVAS * RATIO], top: 0, map: 0 });
    }
    function lay(v, at) {                       // h: height of the picture; scale and sheet: of the small HUD; top, map: how much of the view the game's top bar and map cover
        const now = JSON.stringify(at);
        if (now === v.placed) return;
        v.placed = now;
        v.at = at;
        v.win.style.position = at.x + 'px ' + at.y + 'px 0px';
        v.win.style.width = at.width + 'px';
        v.win.style.height = at.height + 'px';
        v.view.style.height = at.h + 'px';
        v.small.style.uiScale = 100 * at.scale + '%';
        v.bought.style.uiScale = Math.round(100 * clamp(at.scale, .5, 1)) + '%';
        v.small.style.width = at.sheet[0] + 'px';
        v.small.style.height = at.sheet[1] + 'px';
        v.win.SetAttributeInt('mw_part', at.part || 0);                         // the same field of view for all parts of a split screen
        v.win.SetHasClass('MwRight', at.right === true);
        v.note.style.margin = at.top ? at.top + 70 + 'px 0px 0px 0px' : null;   // below the portraits. The game refuses to give one side alone (marginTop) back to the stylesheet
        placeInside(v);
        makeRoom(v);
        placeMiddle(v);
        placeOptions();
    }
    const corner = {};                          // the numbers of the game in the right corner: its frame rate and, in a live match, the ping below it
    function rates() {                          // how far they reach down: both names are below them
        return ['frame_time_label', 'net_basic_ping'].reduce((low, id) => {
            const p = corner[id] && corner[id].IsValid() ? corner[id] : corner[id] = hud.FindChildTraverse(id);
            return seen(p) ? Math.max(low, Math.round((p.GetPositionWithinWindow().y + p.actuallayoutheight) / root.actualuiscale_x) - 8) : low;
        }, 0);
    }
    function placeInside({ at: { x, width, top, right, low = 0 }, inside, tools }) {            // name and buttons: below the game's portraits, or beside them in the corners of the screen
        const from = 8;
        inside.style.marginTop = from + (x < 1 || right ? low : top) + 'px';
        tools.style.marginTop = from + (right ? low + 68 : x + width < screen().w - 1 ? top : top ? 24 : 0) + 'px';       // below the name, or the game's number of spectators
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
    function makeRoom(v) {                      // in the small HUD: the active items above the game's map, the abilities between all items, the health bar beside the hero
        const { small, at } = v, [items, abilities, passives, actives, health] = ['ModsContainer', 'hud_signature', 'hud_passive_items', 'ActiveAbilitiesMenu', 'health_and_abilities_container'].map((id) => small.FindChildTraverse(id));
        if (!at || !items) return;
        // Matches differ in their places for items: a Street Brawl has twenty in one block. Blocks that a match does not use keep their width, but have no icons.
        const left = (panel) => panel.GetPositionWithinWindow().x, blocks = items.Children().filter((b) => b.actuallayoutwidth > 0 && b.FindChildTraverse('ModIcon0'));
        const wide = Math.max(0, ...blocks.map((b) => (left(b) + b.actuallayoutwidth - left(items)) / items.actualuiscale_x));      // at full size
        const end = at.map ? (at.width - MAP_W) / at.scale : actives.actuallayoutwidth > 0 ? (left(actives) - left(small)) / small.actualuiscale_x : Infinity;
        const free = end - abilities.actuallayoutwidth / small.actualuiscale_x - 4;
        const x = Math.round(Math.min(Math.max(510, 12 + wide + 4), Math.max(150, free))), fits = Math.floor(100 * (x - 4 - 12) / wide);
        const aside = Math.round(230 * Math.max(0, Math.sqrt(at.sheet[1] / CANVAS / RATIO) - 1));       // in a high picture the hero stands further left, where the health bar is
        const high = (small.GetPositionWithinWindow().y + small.actuallayoutheight - abilities.GetPositionWithinWindow().y) / small.actualuiscale_x;       // of the abilities, from the bottom
        const now = [20 + at.map / at.scale, x, fits < 97 ? fits : 100, aside, high];
        if (!(x > 0) || v.margins && now.every((n, i) => Math.abs(n - v.margins[i]) < 5)) return;       // no layout yet, or nothing new but the rounding to whole pixels
        v.margins = now;
        actives.style.marginBottom = now[0] + 'px';
        abilities.style.marginLeft = x + 'px';
        passives.style.marginLeft = x - 60 + 'px';
        if (v.above) v.above.panel.style.margin = '0px 0px ' + Math.round(high - 52) + 'px ' + Math.round(x + abilities.actuallayoutwidth / small.actualuiscale_x / 2 - 240) + 'px';
        items.style.uiScale = now[2] + '%';
        health.style.margin = '0px 0px ' + Math.min(80, Math.round(1.2 * aside)) + 'px ' + (195 - aside) + 'px';      // to the edge, and up from the souls that are there
    }
    const tiles = () => mwTiles(opened.length + 1, state.tiles === 'main');
    let lowest = TOP, little = false;
    function arrange() {                        // all views, as windows or as parts of the screen
        const s = screen();
        if (!(s.w > 0 && s.h > 0)) return;
        const parts = state.split ? tiles() : [], withMap = state.tiles === 'main' ? 0 : parts.length - 1;
        const edges = parts.map((_, i) => 2 * Math.max(1, options.seen(i, 'border')));          // at least a dark line around every part, which also hides that the parts are not whole pixels
        // below the middle of the game's top bar hangs its display of the mid boss and of attacked objectives
        const hangs = middle && middle.IsValid(), hide = split() && ready() && !state.objectives;
        if (hangs) middle.visible = !hide;
        // the lowest place for a name or buttons that would lie under it, so that the crosshair stays free
        const under = (from) => Math.abs(from + 160 - s.w / 2) < 410;
        const right = ([x, y, w]) => !y && x > 0 && x + w > 239.9;              // the name in the right corner of the screen, as that of the left view in the left one
        const room = parts.map(([x, y, w, h], i) => y || (right(parts[i]) || !under(x * s.w / 240)) && !under((x + w) * s.w / 240 - 320) ? 0 : Math.floor((h * s.h / 240 - edges[i]) / 2) - 52);
        const shown = hangs && !hide ? BOSS.map((id) => middle.FindChildTraverse(id)).filter(Boolean) : [], small = room.some((n) => n && n < 240);       // smaller above a view of half the height
        if (small !== little && shown.length) shown.forEach((part) => { part.style.uiScale = (little = small) ? '75%' : null; });
        if (!state.split) return opened.forEach((v) => { if (!drag || drag.v !== v) place(v); });
        const ends = shown.filter((part) => part.actuallayoutheight > 0).map((part) => (part.GetPositionWithinWindow().y + part.actuallayoutheight) / root.actualuiscale_y);
        const lower = Math.max(TOP, ...ends.filter((end) => end < 400).map((end) => Math.round(end) + 4));      // no layout yet: a huge number or NaN
        if (lower !== lowest) notice.style.margin = (lowest = lower) + 54 + 'px 0px 0px 0px';       // below the names
        parts.forEach((part, i) => {
            const [x, y, width, height] = part.map((n, side) => n * (side % 2 ? s.h : s.w) / 240), w = width - edges[i], h = height - edges[i], scale = Math.min(w, h / RATIO) / CANVAS;
            const low = y + height > s.h - 1 ? BOTTOM : 0;                      // room for the replay bar
            lay(i ? opened[i - 1] : views[0], { x, y, width, height, h, part: part[2] * 256 + part[3], scale, sheet: [w / scale, (h - low) / scale], top: y > 0 ? 0 : room[i] ? Math.max(TOP, Math.min(lower, room[i])) : TOP, map: i === withMap ? MAP - low : 0, right: right(part), low: y > 0 ? 0 : rates() });
        });
    }
    function dress(o, enemy, part, see) {       // border and shadow of a view, or of the window in the preview; part: of a split screen
        const width = see('border'), color = see('border_color');
        const border = part && width < 2 ? '1px solid #10130D' : width + 'px solid ' + (color !== 'team' ? color : enemy ? '#4E76C4' : '#D4870C');
        const shadow = '#000000' + (see('shadow') && !part ? 'CC' : '00') + ' 0px 0px 22px 0px', now = border + shadow;
        if (now === o.dressed) return;
        o.dressed = now;
        o.win.style.border = border;
        o.win.style.boxShadow = shadow;
    }
    let clipped = null;
    let took = null;                            // whether that panel took the mouse before
    function cover() {                          // every frame: the main picture gets smaller only while the other parts of the split screen are there
        const open = (what) => !!top && top.IsValid() && top.BHasClass(what);
        hud.SetHasClass('MwCovered', open('gShopOpen'));
        hud.SetHasClass('MwBoard', open('gScoreboardOpen'));                    // over the views, which stay as they are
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
    function grab(v, panel, move, click) {      // move(v, start, dx, dy) while the button is held down on the panel; click: when the mouse stayed there
        let mine = null;
        panel.SetPanelEvent('onmousedown', guard(() => {
            closeStrip(panel);
            choose(v);
            mine = drag = split() && move !== moveWindow ? null : { v, panel, move, from: mouse(), start: split() ? null : spot(v) };
        }));
        panel.SetPanelEvent('onactivate', guard(() => {                         // a plain panel only gets the mouse button once it can be activated
            const still = !mine || !mine.moved;
            letGo();
            if (still && click) click();
        }));
    }
    function pull() {                           // every frame while something is held
        const { v, start } = drag, m = mouse(), dx = m.x - drag.from.x, dy = m.y - drag.from.y;
        if (!state.open || !inUse().includes(v) || state.split !== !start) return drop();           // the view is gone, or the arrangement is another one
        if (!drag.moved) {
            if (Math.abs(dx) + Math.abs(dy) < 4 && drag.panel.BHasHoverStyle()) return;         // may still be a click
            drag.moved = true;
            drag.panel.SetPanelEvent('onmouseup', guard(letGo));    // not earlier: a panel with it gets no clicks, right clicks included
            hud.AddClass('MwDragging');
        }
        if (start) return drag.move(v, start, dx, dy);
        drag.to = inUse().find((o) => o !== v && o.at && m.x >= o.at.x && m.x < o.at.x + o.at.width && m.y >= o.at.y && m.y < o.at.y + o.at.height);
        if (drag.to) drag.to.flash = ticks + 2; // its frame: let go, and the two change places
    }
    function letGo() {                          // the mouse button is up
        const { v, to } = drag || {};
        drop();
        if (to) exchange(v, to);
    }
    function drop() {
        const held = drag && drag.moved ? drag.panel : null;
        if (held) $.Schedule(0, guard(() => { if (held.IsValid()) held.ClearPanelEvent('onmouseup'); }));
        drag = null;
        hud.RemoveClass('MwDragging');
    }
    function moveWindow(v, s, dx, dy) { place(v, { x: s.x + dx, y: s.y + dy, w: s.w }); }
    function resizeWindow(sx, sy) {             // by the corner on that side; the opposite corner stays
        return (v, s, dx, dy) => {
            const all = screen(), edge = edgeOf(v);
            const roomX = sx > 0 ? all.w - s.x - edge : s.x + s.w, roomY = sy > 0 ? all.h - s.y - edge : s.y + s.w * RATIO;
            const w = clamp(s.w + Math.max(sx * dx, sy * dy / RATIO), MIN, Math.min(MAX, roomX, roomY / RATIO));
            place(v, { x: sx > 0 ? s.x : s.x + s.w - w, y: sy > 0 ? s.y : s.y + (s.w - w) * RATIO, w });
        };
    }

    // ---- strips -------------------------------------------------------------------------------------------------------------------
    // A small panel at the button that opened it: what a view shows, or how many views there are and where. One click on a player or a camera is all.
    const LAYOUTS = ['windows', 'equal', 'main'];
    let strip = null;                           // the open one. by: its button, v: its view, own: number of the view of the scene in use it is for, show: brings it up to date
    function closeStrip(except) {               // unless it belongs to this button
        if (!strip || strip.by === except) return;
        $.DispatchEvent('UIHideTextTooltip', strip.panel);
        strip.panel.DeleteAsync(0);
        strip = null;
    }
    function openStrip(kind, v, by, own) {      // own: from the page of the scenes. A second click on the button closes it
        const again = !!strip && strip.by === by, s = screen(), scale = root.actualuiscale_x, at = by.GetPositionWithinWindow(), width = kind === 'source' ? 470 : 330;
        const below = (at.y + by.actuallayoutheight) / scale + 6;
        closeStrip();
        if (again) return;
        findCards();
        const panel = make('Panel', front, 'MwStrip', { class: 'MwStrip_' + kind, hittest: 'true' });
        panel.style.position = Math.round(clamp((at.x + by.actuallayoutwidth / 2) / scale - width / 2, 4, s.w - width - 4)) + 'px ' + Math.round(below + 150 < s.h ? below : at.y / scale - 150) + 'px 0px';
        strip = { by, v, panel, own, show: kind === 'source' ? sources(panel, v, own) : layouts(panel) };
        strip.show();
    }
    function face(parent, c) {                  // the hero of a card of the top bar, as the game's own small picture
        const badge = c.card.FindChildTraverse('HeroBadge'), id = badge && badge.heroid;
        if (id > 0) make('CitadelHeroImage', parent, '', { class: 'MwPortrait', heroid: String(id), heroimagestyle: 'minimap_icon', scaling: 'stretch-to-cover-preserve-aspect', hittest: 'false' });
        else label(parent, '', nameOf(c.n).slice(0, 4));
    }
    const shownBy = (v, player = seat(playerOf(v))) => sourceOf({ player, camera: freeOf(v) ? v.stands || 'free' : '' });
    function sourceIn(i) {                      // what view i of the scene in use shows there: 0 whoever is there, a player from the left, "c3" or "free"
        const w = Object(Object(options.scene()).views)[i], v = inUse()[i];
        return w ? sourceOf(w) : v ? shownBy(v, v.fixed ? seat(playerOf(v)) : 0) : 0;           // not kept in it yet
    }
    function sources(parent, v, own) {          // the players by team, the free camera and the saved ones; gives back what brings it up to date
        const mine = own === undefined, now = () => mine ? shownBy(v) : sourceIn(own), marks = [];
        const row = (cls) => make('Panel', parent, '', { class: cls, hittest: 'false' }), heads = row('MwHeads'), shelf = row('MwShelf');
        function entry(row, cls, what, about, act) {
            const b = make('Button', row, '', { class: cls });
            b.SetPanelEvent('onactivate', guard(() => { closeStrip(); act(); }));
            tip(b, about);
            marks.push(() => b.SetHasClass('MwOn', now() === what));
            return b;
        }
        for (let n = 1; n <= 12; n++) {
            const c = cards[n - 1], there = !!c && present(c.n);
            if (!there && mine) continue;
            const who = entry(heads, (c ? sideOf(c) === 2 : n > 6) ? 'MwWho MwEnemy' : 'MwWho', n, there ? nameOf(c.n) + '  ' + text(c.card, 'PlayerName') : 'Player ' + n + ' from the left', () => mine ? take(v, c.n) : decideSource(own, n));
            if (there) face(who, c); else label(who, '', String(n));
        }
        if (!mine) label(entry(shelf, 'MwWord', 0, 'Whoever is there', () => decideSource(own, 0)), '', 'Any player');
        if (mine) lens(entry(shelf, 'MwButton', 'free', keyed('Free camera', 'camera'), () => { if (freeOf(v) !== 2 || !spotOf(v)) toggleFree(v); }));
        for (const c of chosen.cameras) label(entry(shelf, 'MwChip', 'c' + c.number, c.name, () => mine ? toCamera(c.number, v) : decideSource(own, 0, c.number)), '', String(c.number));
        if (mine) {
            image(entry(shelf, 'MwButton', null, keyed('Save this place as a new camera', 'camera_save'), () => saveCamera(v)), 'MwIcon', PLUS);
            const again = entry(shelf, 'MwButton', null, () => 'Put ' + Object(options.camera(v.from)).name + ' here', () => saveCamera(v, v.from));
            image(again, 'MwIcon', SAVE);
            marks.push(() => { again.visible = !!freeOf(v) && v.from > 0 && !spotOf(v); });             // moved since it came from there
        }
        return () => marks.forEach((mark) => mark());
    }
    function layouts(r) {                       // how many views, where, and "keep it", as a row in the strip and on the page of the scenes; gives back what brings it up to date
        const about = { windows: 'Small windows', equal: 'Split screen, equal parts', main: 'Split screen, main view larger' };
        const drawn = LAYOUTS.map((how) => {
            const [picture, draw] = sketch(r, 64, 36, () => setLayout(how));
            tip(picture, about[how]);
            return () => {
                draw({ split: how !== 'windows', tiles: how, views: Array.from({ length: Math.max(2, inUse().length) }, () => ({ place: '' })) });
                picture.SetHasClass('MwOn', state.open && (state.split ? state.tiles : 'windows') === how);
            };
        });
        const less = button(r, '', '', 'One view less', () => setViews(opened.length - 1)), count = label(r, '', ''), more = button(r, '', '', costly('One more view', 'add'), () => add());
        label(less, '', '-');
        label(more, '', '+');
        const save = button(r, 'MwSaveScene', SAVE, () => state.scene ? 'Save in "' + options.scene().name + '"' : 'Save as a new scene', () => saveSetup(state.scene));
        return () => {
            drawn.forEach((show) => show());
            put(count, String(inUse().length));
            less.enabled = state.open;
            more.enabled = opened.length < rules.window.views.max || !state.open;
            save.SetHasClass('MwChanged', changed());
        };
    }

    // ---- options panel ------------------------------------------------------------------------------------------------------------
    const box = make('Panel', front, 'MwOptions', { hittest: 'true' }), head = make('Panel', box, 'MwOptionsHead', { hittest: 'false' });
    make('Label', head, 'MwOptionsTitle', { hittest: 'false' }).text = 'More views';
    const startTab = button(head, 'MwStartTab', 'icons/icon_info.vsvg', 'Start here', () => {});
    button(head, '', CLOSE, keyed('Close', 'options'), toggleOptions);
    const tabs = make('Panel', box, 'MwTabs', { hittest: 'false' }), preview = make('Panel', box, 'MwPreview', { hittest: 'false' });
    const controls = [];                        // functions that bring what is shown up to date
    const nameFields = [];                      // of the scenes, the cameras and the teams
    let optionsOpen = false, page = null, asking = null, beside = '';   // asking: the action, scene or camera that gets the next key; beside: where the panel is
    let scope = 'scene';                        // whose look the page Overlay is for: all scenes, the one in use, or the view with this number
    for (const e of ['onactivate', 'oncontextmenu']) box.SetPanelEvent(e, guard(() => { asking = null; closeStrip(); }));      // and no click gets through to the game

    // The preview: a still picture of the game with a second view on it, because the options can also be open where there is nobody to show.
    // Its window gets the look of the chosen scope in showPreview(), the same way as a view does in update().
    image(preview, 'MwStill', 'buttons/temp_preview_panel_reticle_png.vtex', 'stretch-to-cover-preserve-aspect');
    const faces = make('Panel', preview, 'MwFaces', { hittest: 'false' });
    for (const hero of ['kelvin', 'haze', 'lash']) image(make('Panel', faces, '', { class: 'MwFace', hittest: 'false' }), 'MwFacePicture', 'heroes/' + hero + '_sm_psd.vtex');
    const mini = make('Panel', preview, 'MwMini', { hittest: 'false' }), miniView = make('Panel', mini, 'MwMiniView', { hittest: 'false' });
    image(miniView, 'MwStill', 'buttons/temp_preview_panel_subtitles_png.vtex', 'stretch-to-cover-preserve-aspect');
    const miniHud = make('Panel', miniView, 'MwMiniHud', { hittest: 'false' });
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
    label(part('name_above'), '', 'Player');
    const sampleTeam = label(shown.name_above, 'MwPartTeam', '');
    const charges = part('stamina'), cast = part('casts');
    for (let i = 0; i < 3; i++) make('Panel', charges, '', { class: 'MwCharge' });
    label(cast, '', 'PETRIFIED');
    part('purchases', [item('tech', 'extra_charge')]);
    label(shown.purchases, '', 'Item Purchased');
    make('Panel', cast, '', { class: 'MwCast' });
    shown.status = label(miniView, 'MwMiniDead', 'DEAD  24');
    const sample = { win: mini, dressed: '' }, over = make('Panel', mini, 'MwInside', { hittest: 'false' });
    shown.name = names(over, 'MwCalled', 'false');
    shown.name.GetChild(0).text = 'HAZE';
    shown.name.GetChild(1).text = 'Player';
    const sampleClub = badge(over, 'MwCalledTeam', 'MwOfTeam');
    shown.team = sampleClub.panel;
    function showPreview() {
        const at = page === start ? 'all' : scoped(), see = (name) => options.valueAt(at, name), b = see('border');
        const enemy = (typeof at === 'number' ? inUse()[at] : active).win.BHasClass('MwEnemy'), side = enemy ? 2 : 1;
        mini.SetHasClass('MwEnemy', enemy);
        mini.SetHasClass('MwHudOff', !see('hud'));
        overlay.SetHasClass('MwNoHud', !see('hud'));
        for (const name in rules.show) mini.SetHasClass('MwNo_' + name, !see(name));
        shown.status.visible = see('status');
        fill(sampleClub, side);
        put(sampleTeam, ownName(side) || theirName(side));
        dress(sample, enemy, false, see);
        if (sample.border === b) return;
        sample.border = b;                      // the picture stays where it is
        mini.style.position = MINI.x - b + 'px ' + (MINI.y - b) + 'px 0px';
        mini.style.width = MINI.w + 2 * b + 'px';
        mini.style.height = MINI.w * RATIO + 2 * b + 'px';
    }

    function change(edit) {
        edit();
        asking = null;
        refresh();
        placePickers();
        sync();
    }
    const setKey = (what, key) => change(() => options.setKey(what, key));      // what: an action, a scene or a camera
    function setLogo(side, id) {                // choosing one switches them on
        change(() => {
            options.set('teams', 'logo_' + side, id);
            if (id) options.set('teams', 'logos', true);
        });
    }
    function word(parent, cls, text, action) {  // a button with a word on it
        const b = make('Button', parent, '', { class: cls });
        label(b, '', text);
        b.SetPanelEvent('onactivate', guard(action));
        return b;
    }
    function newPage(text, tab = word(tabs, 'MwTab', text, () => {})) {          // gives back its panel. tab: its button, if that is not a word in the row
        const body = make('Panel', box, 'MwPage' + text, { class: 'MwPage', hittest: 'false' });
        if (text) tab.style.width = 'fill-parent-flow(' + (text.length + 2) + '.0)';             // as much room as the word needs
        tab.SetPanelEvent('onactivate', guard(() => { page = body; asking = null; closeStrip(); sync(); }));
        controls.push(() => { body.visible = body === page; tab.SetHasClass('MwOn', body === page); });
        return body;
    }
    function columns(parent, n) {               // two or three
        const all = make('Panel', parent, '', { class: 'MwHalves', hittest: 'false' });
        return Array.from({ length: n }, () => make('Panel', all, '', { class: n > 2 ? 'MwThird' : 'MwHalf', hittest: 'false' }));
    }
    function row(parent, text) {                // one line of a page: what it is, then what it can be
        const r = make('Panel', parent, '', { class: 'MwRow', hittest: 'false' });
        if (text) label(r, '', text).AddClass('MwRowName');
        return r;
    }
    // now: what a control shows, act: what it does with a new value
    const setting = (group, name) => [() => chosen[group][name], (value) => options.set(group, name, value)];
    const lookOf = (name) => [() => options.valueAt(scoped(), name), (value) => options.decide(scoped(), name, value)];
    function words(parent, text, now, act, list) {              // list: value, word and perhaps more about it
        const r = row(parent, text);
        for (const [value, called, more] of list) {
            const b = word(r, 'MwWord', called, () => change(() => act(value)));
            if (more) tip(b, more);
            controls.push(() => b.SetHasClass('MwOn', now() === value));
        }
        return r;
    }
    function check(parent, text, now, act) {
        const t = make('ToggleButton', parent, '', { class: 'MwCheck', text });
        t.SetPanelEvent('onactivate', guard(() => change(() => act(t.checked))));
        controls.push(() => { if (t.checked !== now()) t.checked = now(); });
        return t;
    }
    function nameField(parent, cls, now, act) { // a name, changed by typing; now(): undefined while there is nothing to name
        const name = make('TextEntry', parent, '', { class: cls, maxchars: '24' });
        const done = guard(() => { if (now() !== undefined && name.text.trim() !== now()) change(() => act(name.text.trim())); });
        nameFields.push(name);
        name.SetPanelEvent('oninputsubmit', () => { done(); $.DispatchEvent('DropInputFocus', name); });
        name.SetPanelEvent('onblur', done);
        controls.push(() => { if (now() !== undefined && name.text !== now() && !name.BHasKeyFocus()) name.text = now(); });
    }
    function keyField(parent, what) {           // a click on it, and the next key is the one for what(): the name of an action, a scene or a camera
        const field = word(parent, 'MwKey', '', () => {
            asking = asking === what() ? null : what();
            rules.keys.toggle.values.forEach(listen);
            sync();
        });
        button(parent, '', CLOSE, 'No key', () => setKey(what(), ''));
        controls.push(() => {
            const it = what();
            if (!it) return;
            field.SetHasClass('MwOn', asking === it);
            put(field.GetChild(0), asking === it ? 'Press a key' : keyName(typeof it === 'string' ? chosen.keys[it] : it.key) || 'None');
        });
    }
    function twice(b, action, about) {          // what cannot be taken back needs a second click within four seconds, and about the same thing; nothing: one click will do
        let at = -99, what;
        const sure = () => !!about() && about() === what && ticks - at < 40;
        b.SetPanelEvent('onactivate', guard(() => { if (about() && !sure()) { at = ticks; what = about(); } else { at = -99; action(); } sync(); }));
        controls.push(() => b.SetHasClass('MwSure', sure()));
        return sure;
    }
    function sketch(parent, w, h, act) {        // a small drawing of the screen as a scene has it, inside w x h: the picture, and what draws it
        const picture = make('Button', parent, '', { class: 'MwDrawing' }), fields = views.map(() => make('Panel', picture, '', { class: 'MwArea', hittest: 'false' }));
        let drawn = '';
        picture.SetPanelEvent('onactivate', guard(act));
        return [picture, (setup) => {
            const at = drawing(setup), now = at.join(' ');
            if (now === drawn) return;
            drawn = now;
            fields.forEach((f, k) => {
                f.visible = k < at.length;
                if (!f.visible) return;
                const [x, y, width, height] = at[k].map((v, side) => Math.round(v * (side % 2 ? h : w) / 240));
                f.style.position = x + 'px ' + y + 'px 0px';
                f.style.width = width + 'px';
                f.style.height = height + 'px';
            });
        }];
    }
    function dresses(parent, at) {              // the ready-made looks, for the scope at()
        const r = row(parent);
        options.styles.forEach((style, i) => {
            const b = word(r, 'MwWord', style.name, () => change(() => options.useStyle(at(), i + 1)));
            controls.push(() => b.SetHasClass('MwOn', options.styleAt(at()) === i + 1));
        });
        return r;
    }

    const scenes = newPage('Scenes'), overlay = newPage('Overlay'), cameras = newPage('Cameras'), teams = newPage('Teams'), settings = newPage('Settings'), start = newPage('', startTab);
    for (const tall of [scenes, cameras, teams, settings]) tall.AddClass('MwTall');
    controls.push(() => { preview.visible = page === overlay || page === start; });

    // Scenes: all of them; below, the one in use: how many views, where, what they show, and which one is heard.
    for (let i = 0; i < about.most; i++) {
        const r = make('Panel', scenes, '', { class: 'MwRow MwSetup', hittest: 'false' }), it = () => chosen.setups[i], mine = () => state.scene === i + 1, [picture, draw] = sketch(r, 44, 25, () => useSetup(i + 1));
        tip(picture, () => 'Use this scene' + (it().key ? '  [' + keyName(it().key) + ']' : ''));
        nameField(r, 'MwName', () => Object(it()).name, (text) => options.rename(it(), text));
        keyField(r, it);
        twice(button(r, 'MwSaveAgain', SAVE, () => mine() ? 'Save what is on the screen' : 'Click twice: what is on the screen takes the place of this scene'), () => saveSetup(i + 1), () => mine() ? null : it());
        twice(button(r, 'MwDelete', TRASH, 'Click twice: delete this scene'), () => removeSetup(i + 1), it);
        controls.push(() => {
            r.visible = !!it();
            if (!it() || page !== scenes) return;
            r.SetHasClass('MwOn', mine());
            r.SetHasClass('MwChanged', mine() && changed());
            draw(it());
        });
    }
    controls.push(() => scenes.SetHasClass('MwDense', chosen.setups.length > 7));
    const layoutRow = make('Panel', scenes, '', { class: 'MwLayouts', hittest: 'false' }), showLayouts = layouts(layoutRow);
    tip(word(layoutRow, 'MwWord', 'New scene', () => saveSetup()), 'What is on the screen, as one more scene');
    controls.push(() => { if (page === scenes) showLayouts(); });
    function sourceName(i) {                    // what sourceIn() finds, in words
        const what = sourceIn(i), c = cards[what - 1];
        return !what ? 'Any player' : what === 'free' ? 'A place' : typeof what === 'string' ? Object(options.camera(Number(what.slice(1)))).name : c && present(c.n) ? nameOf(c.n) : 'Player ' + what;
    }
    const setSound = (n) => change(() => { state.sound = n; if (options.scene()) options.scene().sound = n; });        // kept in the scene at once, like the sources
    columns(scenes, 2).forEach((half, side) => {
        for (let i = side; i < views.length; i += 2) {
            const r = row(half, String(i + 1)), what = word(r, 'MwWord', '', () => openStrip('source', inUse()[i], what, i));
            const ear = button(r, '', 'icons/icon_sound_on.vsvg', 'Sound of this view', () => setSound(i));
            controls.push(() => {
                r.visible = !!options.scene() && i < inUse().length;
                if (!r.visible || page !== scenes) return;
                put(what.GetChild(0), sourceName(i));
                ear.SetHasClass('MwOn', state.sound === i);
            });
        }
    });
    const always = word(row(scenes), 'MwWord', 'Sound: always the active view', () => setSound(-1));
    controls.push(() => always.SetHasClass('MwOn', state.sound < 0));

    // Overlay: the look of all scenes, of the one in use or of a single view.
    function scoped() {                         // the chosen scope, as far as it is there now
        if (typeof scope === 'number' && scope < inUse().length) return scope;
        return scope !== 'all' && options.scene() ? 'scene' : 'all';
    }
    function works(name) {                      // whether it changes anything for the scope. The main view beside windows is the game's own picture
        const at = scoped();
        if (options.whole(name)) return typeof at !== 'number';
        if (at === 0) return state.split ? name !== 'shadow' : ['name_above', 'purchases', 'purchase_time'].includes(name);
        return true;
    }
    function slider(line, name, unit) {
        const [now, set] = lookOf(name), { min, max } = rules.window[name], bar = make('Slider', line, '', { class: 'HorizontalSlider', direction: 'horizontal' }), value = label(line, '', '');
        value.AddClass('MwValue');
        Object.assign(bar, { min, max, increment: 1 });
        bar.SetPanelEvent('onvaluechanged', guard(() => { const n = Math.round(bar.value); if (n !== now()) change(() => set(n)); }));
        controls.push(() => { if (Math.round(bar.value) !== now()) bar.SetValueNoEvents(now()); put(value, now() + unit); });
        return line;
    }
    function marked(panel, name) {              // there only where it works, with a mark where the scope has a value of its own
        controls.push(() => {
            panel.visible = works(name);
            panel.SetHasClass('MwDiffers', options.owns(scoped(), name));
        });
        return panel;
    }
    const scopes = row(overlay);
    for (const [at, called, more] of [['all', 'All scenes'], ['scene', 'This scene'], ...views.map((_, i) => [i, String(i + 1), i ? 'View ' + (i + 1) : 'Main view'])]) {
        const b = word(scopes, 'MwWord', called, () => { scope = at; sync(); });
        if (more) { b.AddClass('MwNarrow'); tip(b, more); }
        controls.push(() => {
            b.visible = at === 'all' || (at === 'scene' ? !!options.scene() : at < inUse().length);
            b.SetHasClass('MwOn', at === scoped());
        });
    }
    const undo = button(scopes, 'MwAsWider', 'icons/reset.vsvg', () => ({ all: 'Click twice: the original look', scene: 'As all scenes' })[scoped()] || 'As the scene');
    twice(undo, () => change(() => options.resetLook(scoped())), () => scoped() === 'all' ? 'all' : null);
    const styleRow = dresses(overlay, scoped);
    controls.push(() => {
        undo.visible = scoped() === 'all' || Object.keys(about.look).some((name) => options.owns(scoped(), name));
        styleRow.visible = works('border');
    });
    const PARTS = { hud: 'Small HUD', name: 'Name', team: 'Team', health: 'Health', level: 'Level', souls: 'Souls', abilities: 'Abilities', active_items: 'Active items', passive_items: 'Cooldowns', items: 'All items',
        buffs: 'Buffs', crosshair: 'Crosshair', stamina: 'Stamina', casts: 'Cast bars', purchases: 'Purchases', status: 'Respawn time', name_above: 'Name at abilities' }, thirds = columns(overlay, 3);
    Object.keys(PARTS).forEach((name, i) => {
        const t = marked(check(thirds[Math.floor(i / 6)], PARTS[name], ...lookOf(name)), name);
        t.SetHasClass('MwOfHud', !['hud', 'name', 'team', 'status'].includes(name));
        t.SetPanelEvent('onmouseover', () => shown[name].AddClass('MwLit'));    // the preview shows which part it is
        t.SetPanelEvent('onmouseout', () => shown[name].RemoveClass('MwLit'));
        if (name === 'purchases') tip(marked(slider(row(thirds[2]), 'purchase_time', ' s'), 'purchase_time'), 'How long a notice of a purchase stays');
    });
    const [tint, setTint] = lookOf('border_color');
    const borderRow = make('Panel', overlay, '', { class: 'MwLook', hittest: 'false' }), wide = marked(slider(row(borderRow, 'Border'), 'border', ' px'), 'border'), dots = marked(make('Panel', borderRow, '', { class: 'MwDots', hittest: 'false' }), 'border_color');
    for (const value of ['team', '#FFEFD740', '#FFEFD7', '#000000', '#69E799', '#D4870C', '#4E76C4', '#D73232']) {
        const b = word(dots, 'MwColor', '', () => change(() => setTint(value))), dot = make('Panel', b, '', { class: 'MwDot', hittest: 'false' });
        if (value !== 'team') dot.style.backgroundColor = value; else { dot.AddClass('MwTeam'); tip(b, 'Colour of the team'); }
        controls.push(() => b.SetHasClass('MwOn', tint().toUpperCase() === value.toUpperCase()));
    }
    const lastRow = row(overlay);
    marked(check(lastRow, 'Shadow', ...lookOf('shadow')), 'shadow');
    marked(words(lastRow, 'Spectator box', ...lookOf('box'), [['game', "Game's", 'Player and keys at the top right, as the game shows them'], ['own', 'Ours', 'Only the watched player and the button for these options'], ['hidden', 'None']]), 'box');
    tip(marked(check(overlay, 'Objective bars in split screen', ...lookOf('objectives')), 'objectives'), "The game's health bars of attacked objectives and the mid boss, over the views");

    // Cameras: places on the map that a view can show instead of a player.
    const firstRow = row(cameras);
    button(firstRow, 'MwAddCamera', PLUS, keyed('Save the place of the active view', 'camera_save'), () => saveCamera());
    const none = label(firstRow, '', ''), cameraList = make('Panel', cameras, 'MwCameras', { hittest: 'true' });        // can be longer than the page
    controls.push(() => {
        none.visible = !chosen.cameras.length;
        put(none, keyed('Steer a view with the free camera', 'camera')() + ', then save its place.');
    });
    for (let i = 0; i < about.cameras; i++) {
        const r = make('Panel', cameraList, '', { class: 'MwRow MwCameraRow', hittest: 'false' }), it = () => chosen.cameras[i], go = word(r, 'MwChip', '', () => toCamera(it().number));
        tip(go, 'Show it in the active view');
        nameField(r, 'MwName', () => Object(it()).name, (text) => options.rename(it(), text));
        keyField(r, it);
        twice(button(r, 'MwSaveAgain', SAVE, 'Click twice: put it where the active view is now'), () => saveCamera(selected(), it().number), it);
        twice(button(r, 'MwDelete', TRASH, 'Click twice: delete this camera'), () => removeCamera(it().number), it);
        controls.push(() => {
            r.visible = !!it();
            if (!it() || page !== cameras) return;
            put(go.GetChild(0), String(it().number));
            r.SetHasClass('MwOn', spotOf(selected()) === it().number);
        });
    }

    function club(side) {                       // the name and the logo of one team
        const own = 'name_' + side, r = row(teams, theirName(side));
        r.AddClass('MwSide' + side);
        nameField(r, 'MwName MwClub', () => chosen.teams[own], (text) => options.set('teams', own, text));
        if (!LOGOS.length) return;
        const shelf = make('Panel', teams, '', { class: 'MwShelf', hittest: 'false' });
        for (const [id, called] of [['', 'No logo'], ...LOGOS]) {
            const b = word(shelf, 'MwLogo', '', () => setLogo(side, id));
            image(b, 'MwCrest', id ? 'multiwatch/' + id + '_png.vtex' : CLOSE);
            tip(b, called);
            controls.push(() => b.SetHasClass('MwOn', chosen.teams['logo_' + side] === id));
        }
    }
    club(1);
    button(teams, 'MwExchange', 'hud/zipline/icon_swap_request.vsvg', keyed('Swap the two teams', 'swap_teams'), swapTeams);
    club(2);
    words(teams, 'Names', ...setting('teams', 'names'), [['below', 'Below', "The game's own name stays, yours is below it"], ['instead', 'Instead', "Yours takes the place of the game's own name"], ['off', 'Off']]);
    if (LOGOS.length) check(teams, 'Logos', ...setting('teams', 'logos'));
    label(teams, 'MwLogoHint', 'Pictures from the folder "logos" are here after the next start.');

    settings.AddClass('MwDense');
    const switches = columns(settings, 2), keyHalves = columns(settings, 2);
    check(switches[0], 'Buttons at the portraits', ...setting('window', 'buttons'));
    check(switches[0], 'Clean picture', ...setting('window', 'clean'));
    check(switches[1], 'Messages', () => state.messages !== 'none', (on) => { state.messages = on ? 'all' : 'none'; });
    check(switches[1], 'Guide at the next start', ...setting('window', 'guide'));
    const KEYS = { toggle: 'Open or close', split: 'Split screen', add: 'One more view', select: 'Next active view', swap: 'Make main view', next: 'Next player', previous: 'Previous player', sound: 'Sound from here', hud: 'HUD of players',
        camera: 'Free camera', camera_save: 'Save a camera', camera_next: 'Next saved camera', camera_previous: 'Previous saved camera', setup_next: 'Next scene', setup_previous: 'Previous scene', clean: 'Clean picture', swap_teams: 'Swap the teams', options: 'Options' };
    Object.keys(KEYS).filter((name) => rules.keys[name]).forEach((name, i, all) => keyField(row(keyHalves[i < all.length / 2 ? 0 : 1], KEYS[name]), () => name));
    label(settings, '', 'Players, from the left').AddClass('MwHeading');
    const playerKeys = columns(settings, 3);
    for (let i = 0; i < 12; i++) {
        const r = row(playerKeys[Math.floor(i / 4)], String(i + 1)), who = make('Panel', r, '', { class: 'MwKeyOf', hittest: 'false' });
        let hero = '';
        keyField(r, () => 'player_' + (i + 1));
        controls.push(() => {
            const c = cards[i], now = page === settings && c && c.card.IsValid() ? text(c.card, 'HeroName') : hero;
            if (now === hero) return;
            for (const old of who.Children()) old.DeleteAsync(0);
            hero = now;
            face(who, c);
        });
    }
    const hint = label(settings, 'MwHint', ''), dock = label(settings, 'MwDock', '');        // over the Esc menu every key arrives, in a match the game keeps its own
    controls.push(() => {
        const n = read('mw_docked');
        put(hint, 'Click a field, then press a key. ' + (ready() ? 'Keys that the game itself uses cannot be chosen.' : 'Some keys belong to the game while you watch and will not work.'));
        put(dock, !n ? 'The page for a browser, OBS or a Stream Deck is not running.'
            : 'For a browser, OBS or a Stream Deck: http://' + (n > 65535 ? '(address of this computer)' : '127.0.0.1') + ':' + n % 65536);
    });
    const resets = make('Panel', box, 'MwResets', { hittest: 'false' }), all = (group) => Object.keys(rules[group]).map((name) => [group, name]);
    const back = word(resets, 'MwReset', 'Reset this page', () => change(() => options.reset(page === teams ? all('teams') : [['window', 'buttons'], ['window', 'messages'], ['window', 'clean'], ...all('keys')])));
    const original = word(resets, 'MwReset', '', () => {}), sure = twice(original, () => change(() => {
        options.resetSetups();
        options.reset([['window', 'x'], ['window', 'y'], ['window', 'width'], ...Object.keys(chosen.places).map((name) => ['places', name])]);
    }), () => 'scenes');
    controls.push(() => {
        back.visible = page === teams || page === settings;
        original.visible = page === settings;
        put(original.GetChild(0), sure() ? 'Click again: your own scenes will be gone' : 'Original scenes');
    });

    // The page to start with: ready-made scenes and looks, one click each, and the few keys that are enough. It opens by itself, once.
    const nobody = label(start, 'MwNobody', 'Watch a replay or a live match: the second view opens by itself.');
    controls.push(() => { nobody.visible = !ready(); });
    const choices = make('Panel', start, 'MwChoices', { hittest: 'false' });
    for (let i = 0; i < 6; i++) {
        const choice = make('Panel', choices, '', { class: 'MwChoice', hittest: 'false' }), it = () => chosen.setups[i], [picture, draw] = sketch(choice, 64, 36, () => useSetup(i + 1));
        const side = make('Panel', choice, '', { class: 'MwAbout', hittest: 'true' }), called = label(side, '', ''), key = label(side, '', '');
        key.AddClass('MwCap');
        side.SetPanelEvent('onactivate', guard(() => useSetup(i + 1)));
        tip(picture, () => it().name);
        controls.push(() => {
            choice.visible = !!it();
            if (!it() || page !== start) return;
            choice.SetHasClass('MwOn', state.scene === i + 1);
            draw(it());
            put(called, it().name);
            key.visible = !!it().key;
            put(key, keyName(it().key));
        });
    }
    dresses(start, () => 'all');
    const firstKeys = make('Panel', start, 'MwFirstKeys', { hittest: 'false' });
    for (const [action, text] of [['toggle', 'Show or hide the views'], ['next', 'Next player'], ['options', 'These options']]) {
        const line = keyLine(firstKeys, '', text, () => ACTIONS[action]());
        line.GetChild(0).AddClass('MwCap');
        controls.push(() => { line.visible = !!chosen.keys[action]; put(line.GetChild(0), keyName(chosen.keys[action])); });
    }
    gameKey(firstKeys, 'SpectatorToggleFreeCursor', 'Buttons on every view');
    check(start, 'Open this page at the next start', ...setting('window', 'guide'));
    page = start;

    function showOptions(on) {
        if (on === optionsOpen) return;
        optionsOpen = on;
        asking = null;
        pointer();
    }
    function greet() {                          // the page to start with, once: as soon as there is somebody to show
        if (!state.guide || !loaded || optionsOpen || state.clean || !state.open || !usable() || !present(opened[0].player)) return;
        state.guide = false;
        page = start;
        showOptions(true);
    }
    function toggleOptions() { showOptions(!optionsOpen); refresh(); sync(); }
    function showLook(v) {                      // the page for the look of this view; a second click closes it
        const at = number(v), again = optionsOpen && page === overlay && scoped() === at;
        scope = at;
        page = overlay;
        showOptions(!again);
        refresh();
        sync();
    }
    function placeOptions() {                   // beside the picture, at the same place whatever the border; or on it when there is no room
        const s = screen(), v = active.k || state.split ? active : opened[0], here = v.at;
        if (!(s.w > 0 && s.h > 0) || !here) return;
        const right = here.x + here.width - edgeOf(v) + 16, left = here.x - 13 - OPTIONS_W;
        const free = state.split ? here.x > 0 ? 22 : s.w - OPTIONS_W - 22 : right + OPTIONS_W <= s.w ? right : left >= 0 ? left : s.w - OPTIONS_W;
        const at = ready() ? [free, clamp(state.split ? TOP : here.y, 0, s.h - OPTIONS_H)]
            : [(s.w - OPTIONS_W) / 2, (s.h - OPTIONS_H) / 2];                   // nobody to show: in the middle, on top of the Esc menu
        const now = at.map(Math.round).join('px ') + 'px 0px';
        if (now !== beside) box.style.position = beside = now;
    }
    function sync() {
        const menu = hud.BHasClass('ShowEscapeMenu');
        if (optionsOpen && menu === ready()) showOptions(false);                // beside the picture until the Esc menu opens, on top of that menu until it closes
        if (later && !menu) { later = false; showOptions(true); }
        if (!optionsOpen || hud.BHasClass('MwCovered')) asking = null;
        hud.SetHasClass('MwOverMenu', optionsOpen && menu);
        box.visible = optionsOpen;
        if (!optionsOpen) return;
        placeOptions();
        showPreview();
        controls.forEach((show) => show());
    }

    // ---- mouse pointer ------------------------------------------------------------------------------------------------------------
    let holding = false, wanted = false, ours = false;  // Ctrl is held for the button on a warning; the pointer is needed here; it was not there before
    function cursor() { return read('mw_cursor') === 1; }
    function pointer() {                        // there while the options are open or that button is wanted, afterwards as it was before
        const want = optionsOpen && ready() || holding;
        if (want === wanted) return;
        wanted = want;
        if (want) ours = !cursor();
        if (ours) command('hud_free_cursor ' + (want ? 1 : 0));                 // the same as the game's own key for it
    }
    function hold() {
        const warned = front.BHasClass('MwTelling') && front.BHasClass('MwWarning'), steering = freeOf(selected()) === 2;       // there it is a key of the free camera
        if (warned) put(never, cursor() && !holding || steering ? "DON'T SHOW AGAIN" : "CTRL + CLICK: DON'T SHOW AGAIN");
        const now = warned && read('mw_ctrl') === 1 && usable() && !steering;
        if (now === holding) return;
        holding = now;
        pointer();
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

    // ---- the box with the watched player at the top right: the game's, this one or none ---------------------------------------------
    const boxLine = make('Panel', watchBox, '', { hittest: 'false' }), boxBelow = make('Panel', watchBox, '', { hittest: 'false' });
    image(boxLine, 'MwIcon', 'icons/icon_eye.vsvg');
    const watched = names(boxLine, 'MwBoxName', 'false'), watchedTeam = badge(boxBelow, 'MwBoxTeam', 'MwOfTeam');
    const boxGear = button(boxBelow, 'MwBoxOptions', 'icons/icon_gear.vsvg', keyed('Options', 'options'), toggleOptions);
    let theirBox = null;
    function fillBox(on) {
        const kind = !on ? 'game' : state.clean ? 'hidden' : state.box, own = kind === 'own' && !split();       // every part of a split screen has its own name and buttons
        if (!theirBox || !theirBox.IsValid()) theirBox = hud.FindChildTraverse('spectate_target');
        if (theirBox) theirBox.GetParent().visible = kind === 'game';               // without the choice for the map, at the bottom
        watchBox.visible = own;
        if (!own) return;
        const c = cardOf(playerOf(views[0])), side = c ? sideOf(c) : 0;
        watchBox.SetHasClass('MwEnemy', side === 2);
        put(watched.GetChild(0), titleOf(views[0]));
        put(watched.GetChild(1), c ? text(c.card, 'PlayerName') : '');
        fill(watchedTeam, side);
        boxGear.visible = pointed();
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
    let previous = 0, watchers = null;          // the main view's player at the last refresh; the game's number of spectators, which gives its corner to a name
    function refresh() {
        const on = ready() && loaded, main = read('mw_main');
        if (loaded) { fit(); arrange(); }
        hud.SetHasClass('MwSplit', on && split());
        hud.SetHasClass('MwHudOff', !state.hud);
        hud.SetHasClass('MwClean', state.clean);
        hud.SetHasClass('MwPointed', pointed());
        if (!watchers || !watchers.IsValid()) watchers = hud.FindChildTraverse('spectator_count');
        if (watchers) watchers.style.opacity = on && !state.clean && inUse().some((v) => v.at && v.at.right && (sees(v, 'name') || sees(v, 'team') && !v.club.panel.BHasClass('MwEmpty'))) ? '0' : null;
        hud.SetHasClass('MwLive', !hud.BHasClass('replay_playback'));
        showButtons();
        showTeams();
        showPurchases();
        fillBox(on);
        const under = views.filter((v) => v.win.BHasHoverStyle()), near = (v) => v === active || under.includes(v) || !!strip && strip.v === v;
        mainTools.visible = pointed() && !split() && (near(views[0]) || !under.length);
        mainTools.SetHasClass('MwAlone', !state.open);
        mainTools.SetHasClass('MwHeard', source() === views[0]);
        launcher.visible = !state.open;
        for (const v of views) v.tools.visible = pointed() && near(v);
        if (strip && (strip.own === undefined ? pointed() && inUse().includes(strip.v) : optionsOpen && page === scenes)) strip.show(); else closeStrip();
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
            if (!seated()) {                    // a slot number in a new match can belong to a different hero
                previous = asked = 0;
                for (const v of views) { v.player = v.free = v.bound = 0; v.provisional = false; }
            }
            began = ticks;
            return;
        }
        [...Object.values(chosen.keys), ...[...chosen.setups, ...chosen.cameras].map((thing) => thing.key)].forEach(listen);     // only now: a player on a team keeps all keys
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
            // On joining, the first available hero may also become the main camera's target.
            // Retry automatic duplicates as heroes arrive. Once settled, windows can deliberately mirror the main view.
            if (gone || (split() || v.provisional) && !v.free && taken.includes(v.player)) {
                const players = order(), there = [...taken, ...opened.map(playerOf)];
                const next = players.find((n) => !there.includes(n));
                v.player = next || (gone ? players.find((n) => n !== main) || players[0] || 0 : v.player);
                v.provisional = !next || !main;
            } else if (main) v.provisional = false;
            if (!v.free) taken.push(v.player);
        }
        list.forEach(update);
        warn();
    }
    const cardOf = (n) => cards.find((c) => c.n === n && c.card.IsValid());
    function nameOf(n) { const c = cardOf(n); return c ? text(c.card, 'HeroName') : n ? 'Player ' + n : ''; }
    function update(v) {                        // what a view shows
        const { win, small } = v, n = playerOf(v), c = cardOf(n), side = c ? sideOf(c) : 0, player = c ? text(c.card, 'PlayerName') : '', live = hud.BHasClass('MwLive'), see = (name) => sees(v, name);
        win.SetAttributeInt('mw_want', v.k ? v.player : n);                     // a free camera also needs somebody
        // A live server sends the abilities of a player only while somebody watches that player, and abilities that never came leave the last
        // player's on the screen. New panels for every player prevent that.
        if (!small.GetChildCount()) buildHud(v);
        else if (live && n && v.bound !== n) buildAbilities(v);
        if (n) v.bound = n;
        if (v.buyer !== n) for (const notice of boughtBy(v)) notice.DeleteAsync(0);           // another player's
        v.buyer = n;
        makeRoom(v);
        win.SetHasClass('MwHudOff', !see('hud'));
        for (const part in rules.show) win.SetHasClass('MwNo_' + part, !see(part));
        if (v.spare && v.spare.IsValid()) v.spare.visible = !live && see('souls');     // the server sends the unspent souls of the main view's player only
        if (v.level && v.level.IsValid()) v.level.visible = see('level');
        const seen = { gun: see('crosshair'), button_hints_container: see('crosshair'), dash: see('stamina'), progress: see('casts') };
        for (const part of sightOf(v) ? v.sight.Children() : []) part.style.opacity = seen[part.id] ? null : '0';     // made anew by the game now and then; marks on other heroes would stand where the main view sees them
        const team = win.GetAttributeInt('mw_team', 0);
        small.SetHasClass('team1', team === 2);
        small.SetHasClass('team2', team === 3);
        win.SetHasClass('MwEnemy', side === 2);
        win.SetHasClass('MwNobody', !n);
        win.SetHasClass('MwActive', v === active && several());
        win.SetHasClass('MwMarked', v.flash > ticks);
        win.SetHasClass('MwHeard', v === source());
        win.SetHasClass('MwFlying', freeOf(v) > 0);
        put(v.called.GetChild(0), titleOf(v));
        put(v.called.GetChild(1), c ? player : v.free === 2 ? 'W A S D, Shift, Ctrl, mouse' : '');
        fill(v.club, side);
        if (v.above) fill(v.above, side, player);
        put(v.worth, c ? soulsOf(c.card) : '');
        dress(v, side === 2, split(), see);
        const dead = n > 0 && win.GetAttributeInt('mw_dead', 0) === 1, wait = dead && c ? text(c.card, 'RespawnTimer') : '';
        const remark = dead && see('status') ? 'DEAD' + (wait ? '  ' + wait : '') : v.k && n && read('mw_main') === n && !state.clean ? 'Also in the main view' : '';
        put(v.note, remark);
        v.note.SetHasClass('MwVisible', remark !== '');
    }
    let large = false;                          // the user knows already
    function save() {
        const line = options.line();
        if (!loaded || drag || line === saved) return;
        const fits = line.replace(/[^\x00-\x7f]/g, '---').length < 16384;     // bytes of UTF-8 at most; the game cuts off the rest, see stored in native/multiwatch.c
        if (fits) root.SetAttributeString('mw_save', saved = line);
        else if (!large) tell('These settings are too long to be kept. Delete a scene or a camera.');
        large = !fits;
    }
    every(0, guard(() => {
        request();
        hold();
        if (drag) pull();
        cover();
        steer();
        orders();
    }));
    every(0.1, guard(() => { ticks++; if (!loaded) load(); sit(); settle(); refresh(); sync(); publish(); }));
    every(1, guard(() => { findCards(); if (waiting) useSetup(waiting); menuEntry(); showHelp(); measure(); watchRate(); greet(); save(); }));
})(mwOptions(MW_SETTINGS), MW_STOCK);
