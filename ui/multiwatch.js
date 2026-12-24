// multiwatch.js: the second-view window of the spectator HUD and its options panel. build.py puts the settings in place of MW_SETTINGS
// (last line) and options.js in front.
//
// It talks to the patched client.dll (native/multiwatch.c) through attributes of the panel #MwRoot:
//   mw_want      written here: number of the player shown in the window, 0 = none
//   mw_request   set by the game for "spec_track -N" (console or key), set back to 0 here:
//                2 open/close, 3 next player, 4 previous player, 5 swap with the main view, 6 small HUD on/off, 7 next size, 8 close,
//                9 options, 100+n show player n
//   mw_blocked   1 while the local player is on a playing team; everything stays hidden then
//   mw_main      player in the main view
//   mw_players   bit n-1 is set when player n has a hero
//   mw_dead      1 while the player in the window is dead
//   mw_cursor    1 while the game shows the mouse pointer for its key J (hud_free_cursor)
//   mw_ctrl      1 while Ctrl is held down
//   mw_save, mw_saved   one line of text the game keeps in cfg/multiwatch_window.txt
// and through mw_slot, the player number, on every card of the top bar.
(function (options) {
    'use strict';
    const generation = globalThis.mwGeneration = (globalThis.mwGeneration || 0) + 1;        // running the file again retires the run before
    const hud = $.GetContextPanel(), root = hud.FindChildTraverse('MwRoot');
    const win = root.FindChildTraverse('MwWindow'), view = root.FindChildTraverse('MwView');
    const { rules, chosen, keyName } = options, state = chosen.window;          // state: place, size and look of the window
    const BAR = 30, RATIO = 9 / 16, MIN = rules.window.width.min, MAX = rules.window.width.max, SIZES = [480, 640, 800, 960], CANVAS = 1280;
    const OPTIONS_W = 480, OPTIONS_H = 644;     // size of the options panel, as in multiwatch.css
    const MINI = { x: 170, y: 46, w: 288, bar: 21 };    // the window in the preview: place and width of its picture, height of its bar
    const ICONS = 's2r://panorama/images/';
    let player = 0;                             // the one in the window
    let top = null, cards = [], picks = [], drag = null, loaded = false, saved = '', placed = '', dressed = '', bound = 0;
    let worth = null, spare = null, level = null;       // parts of the small HUD: net worth, unspent souls, level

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
    for (const old of root.FindChildrenWithClassTraverse('MwMade')) old.DeleteAsync(0);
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
    function glyph(parent) {                    // the picture-in-picture sign: a screen with a small screen in its corner
        const g = make('Panel', parent, '', { class: 'MwGlyph', hittest: 'false' });
        make('Panel', g, '', { class: 'MwGlyphInner', hittest: 'false' });
    }

    function names(parent, id, hittest) {       // hero and player name
        const p = make('Panel', parent, id, { class: 'MwNames', hittest });
        make('Label', p, '', { class: 'MwHeroName', hittest: 'false' });
        make('Label', p, '', { class: 'MwPlayerName', hittest: 'false' });
        return p;
    }

    const picture = make('Panel', view, 'MwPicture', { hittest: 'true' });      // takes the mouse for the picture
    const small = make('Panel', view, 'MwHud', { class: 'spec_mode player_selected viewing_as_player view_is_in_eye ShowGoldAndAPOnHud', hittest: 'false' });
    const note = make('Label', view, 'MwNote', { hittest: 'false' });
    const bar = make('Panel', win, 'MwBar', { hittest: 'true' });
    button(bar, 'MwPrev', 'icons/arrow_west.vsvg', keyed('Previous player', 'previous'), () => step(-1));
    const title = names(bar, 'MwTitle', 'true');
    button(bar, 'MwNext', 'icons/arrow_east.vsvg', keyed('Next player', 'next'), () => step(1));
    button(bar, 'MwSwap', 'hud/zipline/icon_swap_request.vsvg', keyed('Swap with the main view', 'swap'), swap);
    button(bar, 'MwHudButton', 'icons/icon_eye.vsvg', keyed('Show or hide this player\'s HUD', 'hud'), toggleHud);
    button(bar, 'MwSize', 'icons/arrow_diagonal.vsvg', keyed('Next size', 'size'), nextSize);
    button(bar, 'MwGear', 'icons/icon_gear.vsvg', keyed('Options', 'options'), toggleOptions);
    button(bar, 'MwClose', 'control_icons/24px/x_close.vsvg', keyed('Close', 'toggle'), close);
    const corners = [[-1, -1, 'MwCornerTL'], [1, -1, 'MwCornerTR'], [-1, 1, 'MwCornerBL'], [1, 1, 'MwCornerBR']]
        .map(([sx, sy, id]) => ({ sx, sy, panel: make('Panel', win, id, { class: 'MwCorner', hittest: 'true' }) }));
    const launcher = make('Button', root, 'MwOpen', { class: 'MwButton' });
    glyph(launcher);
    launcher.SetPanelEvent('onactivate', guard(open));
    tip(launcher, keyed('Watch a second player', 'toggle'));
    const gear = button(root, 'MwEdgeGear', 'icons/icon_gear.vsvg', keyed('Options of the second view', 'options'), toggleOptions);     // while there is no bar

    // The game's own HUD parts once more, for the player in the window: the patched client points everything below #MwRoot at that
    // player. Ids and classes are the stock ones, so the stock styles apply; ui/multiwatch.css only gives them new places.
    function buildAbilities() {
        const old = small.FindChildTraverse('AbilitiesContainer');
        if (old) old.DeleteAsync(0);
        const abilities = make('Panel', small, 'AbilitiesContainer', { class: 'abilitiesContainer', hittest: 'false' });
        make('CitadelHudPassiveAbilities', abilities, 'hud_passive_items', { class: 'items passive_items', hittest: 'false', hittestchildren: 'false' });
        make('CitadelHudAbilities', abilities, 'hud_signature', { class: 'abilities', slots: 'signature_1 signature_2 signature_3 signature_4' });
        make('ActiveAbilitiesMenu', abilities, 'ActiveAbilitiesMenu', { class: 'active_abilities', slots: 'item_1 item_2 item_3 item_4' });
    }
    function buildHud() {
        names(small, 'MwName', 'false');
        make('CitadelHudHealthContainer', small, 'health_and_abilities_container');
        buildAbilities();
        const stats = make('Panel', small, 'StatsAndModsContainer', { class: 'clamp_width', hittest: 'false' });
        const left = make('Panel', stats, 'LowerLeft', { hittest: 'false' });
        const souls = make('CitadelHudSoulAPContainer', left, 'gold_and_ap_container', { class: 'ShowGoldAndAPOnHud' });
        spare = souls.FindChildTraverse('hudGoldContainer');
        level = souls.FindChildTraverse('PlayerLevelContainer');
        const total = make('Panel', left, 'MwWorth', { hittest: 'false' });      // in its place in a live match, see refresh()
        make('Panel', total, 'MwWorthIcon');
        worth = make('Label', total, 'MwWorthValue');
        make('Label', total, 'MwWorthName').text = 'NET WORTH';
        const mods = make('Panel', left, 'ModsContainer', { class: 'ModsContainer', hittest: 'false' });
        for (const [id, category] of [['ModPurchasedPanelUniversal', 'Universal'], ['ModPurchasedPanelUniversalLocked', 'Locked Universal']]) {
            const section = make('Panel', mods, '', { class: 'ModSection FlexMods', hittest: 'false' });
            make('CitadelModsPurchasedPanel', section, id, {
                class: 'mod_universal modsButton', mod_category: category, show_cooldowns: 'true', show_spectating_player_items: 'true' });
        }
    }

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
    function placePickers() {                   // a small button below every portrait: show this player in the window
        cards.forEach((c, i) => {               // they are ours, not the cards' children: our stylesheet does not reach into the cards
            if (!picks[i]) {
                const pick = picks[i] = make('Button', root, '', { class: 'MwButton MwPick' });
                root.MoveChildBefore(pick, win);
                glyph(pick);
                pick.SetPanelEvent('onactivate', guard(() => { if (cards[i]) show(cards[i].n); }));
                tip(pick, keyed('Show in the second view', 'player_' + (i + 1)));
            }
            const at = c.card.GetPositionWithinWindow(), scale = root.actualuiscale_x;
            if (!(at.x < 1e5)) return;          // no layout yet
            picks[i].style.position = Math.round((at.x + c.card.actuallayoutwidth / 2) / scale - 15) + 'px ' + Math.round(at.y / scale + 152) + 'px 0px';
        });
        showButtons();
    }
    function showButtons() {                    // the ones below the portraits and the sign that opens the window
        const on = ready() && (state.buttons === 'always' || state.buttons === 'pointer' && cursor() || state.buttons === 'ctrl' && holding);
        launcher.visible = on && !state.open;
        picks.forEach((pick, i) => {
            const c = cards[i];
            pick.visible = on && !!c && c.card.IsValid() && c.card.actuallayoutheight > 0;
            pick.SetHasClass('MwChosen', state.open && !!c && c.n === player);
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
    function show(n) {
        player = n;
        state.open = true;
        refresh();
    }
    function step(direction) {                  // next or previous player, leaving out the one in the main view
        const list = order(), main = read('mw_main');
        let at = list.indexOf(player);
        if (at < 0) at = direction > 0 ? -1 : list.length;
        for (let i = 0; i < list.length; i++) {
            at = (at + direction + list.length) % list.length;
            if (list[at] !== main || list.length === 1) return show(list[at]);
        }
    }
    function swap() {
        const main = read('mw_main'), other = player;
        if (!state.open || !present(other)) return;
        command('spec_player ' + other);
        if (main > 0) show(main); else step(1);  // free camera: nobody to trade with, so the window moves on
    }
    function open() { state.open = true; refresh(); }
    function close() { state.open = false; refresh(); }
    function toggleHud() { state.hud = !state.hud; refresh(); }
    function nextSize() {
        const w = SIZES.find((s) => s > state.width + 1) || SIZES[0];
        place(state.x + state.width - w, state.y, w);     // the upper right corner stays, so the button stays under the mouse
    }
    const toggle = () => state.open ? close() : open();
    function usable() {                         // the hotkeys leave the shop, the scoreboard and a chat message alone
        const chat = hud.FindChildTraverse('ChatInput');
        return ready() && !root.BHasClass('MwCovered') && !(chat && chat.BHasKeyFocus());
    }
    const ACTIONS = { toggle, next: () => step(1), previous: () => step(-1), swap, hud: toggleHud, size: nextSize, options: toggleOptions };
    for (let i = 1; i <= 12; i++) ACTIONS['player_' + i] = () => { if (cards[i - 1]) show(cards[i - 1].n); };
    const heard = {};
    function listen(key) {                      // from now on the game tells us about this key, unless it uses the key itself; there is no way back
        if (!key || heard[key]) return;
        heard[key] = true;
        guard(() => $.RegisterKeyBind('', 'key_' + key, guard(() => { if (globalThis.mwGeneration === generation && (asking || usable())) pressed(key); })))();
    }
    function pressed(key) {
        if (asking) return set('keys', asking, key);
        const action = Object.keys(ACTIONS).find((name) => chosen.keys[name] === key);
        if (action) ACTIONS[action]();
    }
    function request() {
        const n = read('mw_request');
        if (!n) return;
        root.SetAttributeInt('mw_request', 0);
        if (n > 100) return show(n - 100);
        const action = { 2: toggle, 3: ACTIONS.next, 4: ACTIONS.previous, 5: swap, 6: toggleHud, 7: nextSize, 8: close, 9: toggleOptions }[n];
        if (action) action();
    }

    // ---- place and size -----------------------------------------------------------------------------------------------------------
    const screen = () => ({ w: hud.actuallayoutwidth / hud.actualuiscale_x, h: hud.actuallayoutheight / hud.actualuiscale_y });     // not #MwRoot: it can be hidden
    const above = () => state.bar === 'always' ? BAR : 0;                       // room for the bar; "hover" shows it on the picture
    function place(x, y, w) {                   // x and y: the window's corner, border included; w: width of the picture
        const s = screen(), edge = 2 * state.border;
        if (!(s.w > 0 && s.h > 0)) return;                                      // no layout yet
        w = Math.round(clamp(w, MIN, Math.min(MAX, s.w - edge, (s.h - edge - above()) / RATIO)));
        const h = Math.round(w * RATIO), width = w + edge, height = h + edge + above();
        state.width = w;
        state.x = Math.round(clamp(x, 0, s.w - width));
        state.y = Math.round(clamp(y, 0, s.h - height));
        const now = [state.x, state.y, width, height].join(' ');
        if (now === placed) return;
        placed = now;
        win.style.position = state.x + 'px ' + state.y + 'px 0px';
        win.style.width = width + 'px';
        win.style.height = height + 'px';
        view.style.height = h + 'px';
        small.style.uiScale = 100 * w / CANVAS + '%';
        placeOptions();
    }
    function dress() {                          // border, corners and shadow, also of the window in the preview
        const paint = (color) => color === 'team' ? (root.BHasClass('MwEnemy') ? '#BDCBFF' : '#FBDCA0') : color;
        const border = state.border + 'px solid ' + paint(state.border_color), corner = Math.max(0, state.corners - state.border) + 'px';
        const strength = Math.round(state.shadow_strength * 2.55).toString(16).padStart(2, '0');
        const shadow = paint(state.shadow_color) + strength + ' 0px 0px ' + state.shadow + 'px 0px';
        const now = [border, state.corners, shadow, above()].join(' ');
        if (now === dressed) return;
        dressed = now;
        for (const [frame, line, pictures] of [[win, bar, [view, view.FindChildTraverse('MwMonitor')]], [mini, miniBar, [miniView, miniStill]]]) {
            frame.style.border = border;
            frame.style.borderRadius = state.corners + 'px';
            frame.style.boxShadow = shadow;
            line.style.borderRadius = corner + ' ' + corner + ' 0px 0px';
            for (const p of pictures) p.style.borderRadius = above() ? '0px 0px ' + corner + ' ' + corner : corner;
        }
        const room = above() && MINI.bar;       // the picture in the preview stays where it is
        mini.style.position = MINI.x - state.border + 'px ' + (MINI.y - state.border - room) + 'px 0px';
        mini.style.width = MINI.w + 2 * state.border + 'px';
        mini.style.height = MINI.w * RATIO + 2 * state.border + room + 'px';
    }
    function mouse() {                          // in layout units, like the window's position
        const m = $.MousePosition();
        return { x: (m.x === undefined ? m[0] : m.x) / root.actualuiscale_x, y: (m.y === undefined ? m[1] : m.y) / root.actualuiscale_y };
    }
    function grab(panel, move) {                // move(start, dx, dy) while the button is held down on the panel
        panel.SetPanelEvent('onmousedown', guard(() => { drag = { panel, move, from: mouse(), start: { x: state.x, y: state.y, w: state.width } }; }));
        panel.SetPanelEvent('onactivate', guard(drop));     // a plain panel only gets the mouse button once it can be activated
    }
    function pull() {                           // every frame while something is held
        const m = mouse(), dx = m.x - drag.from.x, dy = m.y - drag.from.y;
        if (!drag.moved) {
            if (Math.abs(dx) + Math.abs(dy) < 4 && drag.panel.BHasHoverStyle()) return;         // may still be a click
            drag.moved = true;
            drag.panel.SetPanelEvent('onmouseup', guard(drop));     // not earlier: a panel with it gets no clicks, right clicks included
            root.AddClass('MwDragging');
        }
        drag.move(drag.start, dx, dy);
    }
    function drop() {
        const held = drag && drag.moved ? drag.panel : null;
        if (held) $.Schedule(0, guard(() => { if (held.IsValid()) held.ClearPanelEvent('onmouseup'); }));
        drag = null;
        root.RemoveClass('MwDragging');
    }
    const moveWindow = (s, dx, dy) => place(s.x + dx, s.y + dy, s.w);
    grab(title, moveWindow);
    grab(picture, moveWindow);
    win.SetPanelEvent('oncontextmenu', guard(() => { drop(); toggleOptions(); }));
    for (const c of corners) grab(c.panel, (s, dx, dy) => {
        const all = screen(), edge = 2 * state.border;
        const roomX = c.sx > 0 ? all.w - s.x - edge : s.x + s.w, roomY = c.sy > 0 ? all.h - s.y - edge - above() : s.y + s.w * RATIO;
        const w = clamp(s.w + Math.max(c.sx * dx, c.sy * dy / RATIO), MIN, Math.min(MAX, roomX, roomY / RATIO));
        place(c.sx > 0 ? s.x : s.x + s.w - w, c.sy > 0 ? s.y : s.y + (s.w - w) * RATIO, w);     // the opposite corner stays
    });

    // ---- options panel ------------------------------------------------------------------------------------------------------------
    const box = make('Panel', root, 'MwOptions', { hittest: 'true' }), head = make('Panel', box, 'MwOptionsHead', { hittest: 'false' });
    make('Label', head, 'MwOptionsTitle', { hittest: 'false' }).text = 'Second view';
    button(head, '', 'control_icons/24px/x_close.vsvg', keyed('Close', 'options'), toggleOptions);
    const scene = make('Panel', box, 'MwScene', { hittest: 'false' }), tabs = make('Panel', box, 'MwTabs', { hittest: 'false' });
    const pages = [], controls = [];            // controls: functions that bring what is shown up to date
    let optionsOpen = false, page = null, asking = '', beside = '';     // asking: the action that gets the next key; beside: where the panel is
    for (const e of ['onactivate', 'oncontextmenu']) box.SetPanelEvent(e, guard(() => { asking = ''; }));      // and no click gets through to the game

    // The preview: a still picture of the game with a second view on it, because the options can also be open where there is nobody to show.
    // Its window gets border, corners and shadow from dress(); bar, HUD and buttons follow the classes that refresh() gives to #MwRoot.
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
    shown.status = label(miniView, 'MwMiniDead', 'DEAD  24');
    label(miniView, 'MwMiniHint', 'Point here to see the title bar');
    const miniIcon = (file) => image(miniBar, 'MwMiniIcon', file + '.vsvg');
    miniIcon('icons/arrow_west');
    for (const parent of [part('name'), miniBar]) {
        const both = names(parent, '', 'false');
        both.GetChild(0).text = 'HAZE';
        both.GetChild(1).text = 'Player';
    }
    ['icons/arrow_east', 'hud/zipline/icon_swap_request', 'icons/icon_eye', 'icons/arrow_diagonal', 'icons/icon_gear', 'control_icons/24px/x_close'].forEach(miniIcon);
    label(scene, 'MwSceneCtrl', 'CTRL');
    image(scene, 'MwScenePointer', 'icons/icon_cursor.vsvg');

    function change(edit) {                     // the picture stays where it is when the bar or the border comes or goes
        const before = state.border, bar = above();
        edit();
        state.x = clamp(state.x + before - state.border, 0, rules.window.x.max);
        state.y = clamp(state.y + before - state.border + bar - above(), 0, rules.window.y.max);
        asking = '';
        refresh();
        placePickers();
        sync();
    }
    const set = (group, name, value) => change(() => options.set(group, name, value));
    function word(parent, cls, text, action) {  // a button with a word on it
        const b = make('Button', parent, '', { class: cls });
        make('Label', b, '', { hittest: 'false' }).text = text;
        b.SetPanelEvent('onactivate', guard(action));
        return b;
    }
    function newPage(text) {
        const p = { names: [], body: make('Panel', box, '', { class: 'MwPage', hittest: 'false' }) };
        const tab = word(tabs, 'MwTab', text, () => { page = p; asking = ''; sync(); });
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
    function words(p, text, name, list, tips = {}) {
        const r = row(p, text, 'window', name);
        for (const value in list) {
            const b = word(r, 'MwWord', list[value], () => set('window', name, value));
            if (tips[value]) tip(b, tips[value]);
            controls.push(() => b.SetHasClass('MwOn', state[name] === value));
        }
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
    function check(p, text, group, name) {
        p.names.push([group, name]);
        const t = make('ToggleButton', p.body, '', { class: 'MwCheck', text });
        t.SetPanelEvent('onactivate', guard(() => set(group, name, t.checked)));
        controls.push(() => { if (t.checked !== chosen[group][name]) t.checked = chosen[group][name]; });
        const where = shown[name];              // the preview shows which part it is
        if (!where) return;
        t.SetHasClass('MwOfHud', group === 'show' && name !== 'name' && name !== 'status');
        t.SetPanelEvent('onmouseover', () => where.AddClass('MwLit'));
        t.SetPanelEvent('onmouseout', () => where.RemoveClass('MwLit'));
    }
    function hotkey(p, text, name, parent) {
        const r = row(p, text, 'keys', name, parent), field = word(r, 'MwKey', '', () => {
            asking = asking === name ? '' : name;
            rules.keys[name].values.forEach(listen);
            sync();
        });
        button(r, '', 'control_icons/24px/x_close.vsvg', 'No key', () => set('keys', name, ''));
        controls.push(() => {
            field.SetHasClass('MwOn', asking === name);
            put(field.GetChild(0), asking === name ? 'Press a key' : keyName(chosen.keys[name]) || 'None');
        });
        return r.GetChild(0);
    }

    const look = newPage('Window'), parts = newPage('Player'), portraits = newPage('Portraits'), keys = newPage('Keys');
    const COLORS = ['#FFEFD7', '#000000', '#69E799', '#FBDCA0', '#BDCBFF', '#D73232'];
    check(look, 'Show the second view', 'window', 'open');
    words(look, 'Title bar', 'bar', { always: 'Always', hover: 'On hover', never: 'Never' });
    slider(look, 'Border', 'border', ' px');
    colors(look, 'Border colour', 'border_color', ['team', '#FFEFD740', ...COLORS]);
    slider(look, 'Rounded corners', 'corners', ' px');
    slider(look, 'Shadow', 'shadow', ' px');
    slider(look, 'Shadow strength', 'shadow_strength', ' %');
    colors(look, 'Shadow colour', 'shadow_color', ['team', ...COLORS]);
    check(parts, 'HUD of the player', 'window', 'hud');
    for (const [name, text] of [['name', 'Name'], ['health', 'Health'], ['level', 'Level'], ['souls', 'Souls (in live matches: net worth)'],
        ['abilities', 'Abilities'], ['active_items', 'Active items'], ['passive_items', 'Cooldowns of passive items'], ['items', 'All items'],
        ['status', 'Sign and respawn time when dead']]) check(parts, text, 'show', name);
    controls.push(() => { shown.status.visible = page === parts && chosen.show.status; });
    heading(portraits, 'Buttons below the portraits');
    words(portraits, '', 'buttons', { always: 'Always', pointer: 'With pointer', ctrl: 'Hold Ctrl', never: 'Never' }, {
        pointer: 'Only while the mouse pointer is shown', ctrl: 'Only while Ctrl is held down, which also shows the mouse pointer' });
    heading(portraits, 'Keys for the players, portraits from left to right');
    const halves = make('Panel', portraits.body, 'MwHalves', { hittest: 'false' });
    const columns = [0, 1].map(() => make('Panel', halves, '', { class: 'MwHalf', hittest: 'false' }));
    for (let i = 0; i < 12; i++) {
        const who = hotkey(portraits, String(i + 1), 'player_' + (i + 1), columns[i < 6 ? 0 : 1]);
        controls.push(() => {
            if (page === portraits) put(who, i + 1 + '   ' + (cards[i] && cards[i].card.IsValid() ? text(cards[i].card, 'HeroName') : ''));
        });
    }
    for (const [name, text] of [['toggle', 'Open or close'], ['next', 'Next player'], ['previous', 'Previous player'], ['swap', 'Swap views'],
        ['hud', 'HUD of the player'], ['size', 'Next size'], ['options', 'Options']]) hotkey(keys, text, name);
    const hint = make('Label', keys.body, 'MwHint', { hittest: 'false' });     // over the Esc menu every key arrives, in a match the game keeps its own
    controls.push(() => put(hint, 'Click a field, then press a key. ' + (ready() ? 'Keys that the game itself uses cannot be chosen.'
        : 'Some keys belong to the game while you watch and will not work. In a replay, only keys that work can be chosen.')));
    word(box, 'MwReset', 'Reset this page', () => change(() => options.reset(page.names)));
    page = look;

    function showOptions(on) {
        if (on === optionsOpen) return;
        optionsOpen = on;
        asking = '';
        pointer();
    }
    function toggleOptions() { showOptions(!optionsOpen); refresh(); sync(); }
    function placeOptions() {                   // beside the picture, which stays where it is while border and bar change; or on it when there is no room
        const s = screen(), x = state.x + state.border, right = x + state.width + 13, left = x - 13 - OPTIONS_W;
        if (!(s.w > 0 && s.h > 0)) return;
        const free = right + OPTIONS_W <= s.w ? right : left >= 0 ? left : s.w - OPTIONS_W;
        const at = ready() ? [free, clamp(state.y + state.border + above() - BAR - 1, 0, s.h - OPTIONS_H)]
            : [(s.w - OPTIONS_W) / 2, (s.h - OPTIONS_H) / 2];                   // nobody to show: in the middle, on top of the Esc menu
        const now = at.map(Math.round).join('px ') + 'px 0px';
        if (now !== beside) box.style.position = beside = now;
    }
    function sync() {
        const menu = hud.BHasClass('ShowEscapeMenu');
        if (optionsOpen && menu === ready()) showOptions(false);                // beside the picture until the Esc menu opens, on top of that menu until it closes
        if (later && !menu) { later = false; showOptions(true); }
        if (!optionsOpen || root.BHasClass('MwCovered')) asking = '';
        root.SetHasClass('MwOverMenu', optionsOpen && menu);
        box.visible = optionsOpen;
        if (!optionsOpen) return;
        placeOptions();
        dress();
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
        const now = state.buttons === 'ctrl' && read('mw_ctrl') === 1 && usable();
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
        $.CreatePanel('Label', b, '', { class: 'menuButtonLabel' }).text = 'SECOND VIEW';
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

    const shield = make('Panel', root, 'MwGrab', { hittest: 'true' });          // on top of all: takes the mouse while the window is moved or resized
    for (const e of ['onmouseup', 'onmousedown', 'onactivate']) shield.SetPanelEvent(e, guard(drop));

    // ---- loops --------------------------------------------------------------------------------------------------------------------
    function load() {                           // the choices of the last session
        const line = root.GetAttributeString('mw_save', '') || root.GetAttributeString('mw_saved', '');       // mw_save: after a reload of this script
        if (!line) return;
        loaded = true;
        if (line !== '-') options.load(line);                                   // -: nothing kept yet
    }
    function refresh() {
        const on = ready();
        root.SetHasClass('MwShown', on && state.open);
        root.SetHasClass('MwHudOff', !state.hud);
        for (const mode of rules.window.bar.values) root.SetHasClass('MwBar_' + mode, state.bar === mode);
        for (const mode of rules.window.buttons.values) root.SetHasClass('MwButtons_' + mode, state.buttons === mode);
        for (const part in chosen.show) root.SetHasClass('MwNo_' + part, !chosen.show[part]);
        gear.visible = on && state.open && state.bar === 'never' && cursor();
        root.SetHasClass('MwCovered', !!top && top.IsValid() && (top.BHasClass('gShopOpen') || top.BHasClass('gScoreboardOpen')));
        showButtons();
        if (!on || !loaded) return root.SetAttributeInt('mw_want', 0);
        Object.values(chosen.keys).forEach(listen);                             // only now: a player on a team keeps all keys
        if (state.open && !present(player)) {                             // nobody chosen yet, or the player left
            const main = read('mw_main'), list = order();
            player = list.find((n) => n !== main) || list[0] || 0;
        }
        root.SetAttributeInt('mw_want', state.open ? player : 0);
        if (!state.open) return;
        // A live server sends the abilities of a player only while somebody watches that player, and abilities that never came leave the last
        // player's on the screen. New panels for every player prevent that.
        const live = !hud.BHasClass('replay_playback');
        if (!small.GetChildCount()) buildHud();
        else if (live && bound !== player) buildAbilities();
        bound = player;
        root.SetHasClass('MwLive', live);
        if (spare && spare.IsValid()) spare.visible = !live && chosen.show.souls;       // the server sends the unspent souls of the main view's player only
        if (level && level.IsValid()) level.visible = chosen.show.level;
        small.SetHasClass('team1', read('mw_team') === 2);
        small.SetHasClass('team2', read('mw_team') === 3);
        const c = cards.find((k) => k.n === player && k.card.IsValid());
        root.SetHasClass('MwEnemy', !!c && c.team === 'TeamEnemy');
        for (const p of [title, small.FindChildTraverse('MwName')]) {
            put(p.GetChild(0), c ? text(c.card, 'HeroName') : 'Player ' + player);
            put(p.GetChild(1), c ? text(c.card, 'PlayerName') : '');
        }
        put(worth, c ? soulsOf(c.card) : '');
        dress();
        if (!drag) place(state.x, state.y, state.width);
        const dead = read('mw_dead') === 1, wait = dead && c ? text(c.card, 'RespawnTimer') : '';
        const remark = dead && chosen.show.status ? 'DEAD' + (wait ? '  ' + wait : '') : read('mw_main') === player ? 'Also in the main view' : '';
        put(note, remark);
        note.SetHasClass('MwVisible', remark !== '');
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
    }));
    every(0.1, guard(() => { if (!loaded) load(); refresh(); sync(); }));
    every(1, guard(() => { findCards(); menuEntry(); showHelp(); save(); }));
})(mwOptions(MW_SETTINGS));
