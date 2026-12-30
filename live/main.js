// Runs after ui/multiwatch.js in a game that has nothing but Valve's own program files. The changed client.dll is missing there, so this file
// tells the script what it needs to know, read from the game's own top bar. The windows have no camera of their own either: live.py lays the
// live picture of another spectator's game over each of them, see seat.js. It learns the places from the lines that report() writes to console.log.
(function () {
    'use strict';
    const generation = globalThis.mwGeneration;
    const hud = $.GetContextPanel(), root = hud.FindChildTraverse('MwRoot'), VIEWS = 5;
    const wish = [], since = [];                // for each window: its player, and for how many rounds
    let sent = '', beat = 0, round = 0, who = [], kept = '';

    function cards() {                          // the players, as the top bar shows them from left to right
        const top = hud.FindChildTraverse('TopBar'), found = [];
        for (const team of ['TeamFriendly', 'TeamEnemy']) {
            const side = top && top.FindChildTraverse(team), list = side && side.FindChildTraverse('PlayersContainer');
            found.push(...(list ? list.Children() : []));
        }
        return found;
    }
    const watched = (card) => card.BHasClass('SpectatorTarget') || card.FindChildrenWithClassTraverse('SpectatorTarget').length > 0;
    // a number for a name: enough to tell whether two games show the same players, and no player's name leaves the game; 0: not known
    const mark = (card, kind) => [...(card.FindChildrenWithClassTraverse(kind)[0] || {}).text || ''].reduce((n, c) => (n * 31 + c.codePointAt(0)) % 1000003, 0);
    const names = (list) => list.flatMap((card) => [mark(card, 'HeroName'), mark(card, 'PlayerName')]);
    const spot = (panel) => { const p = panel.GetPositionWithinWindow(); return [p.x, p.y, panel.actuallayoutwidth, panel.actuallayoutheight].map(Math.round); };
    const meet = ([x, y, w, h], [X, Y, W, H]) => x < X + W && X < x + w && y < Y + H && Y < y + h;
    const set = (panel, name, value) => { if (panel.GetAttributeInt(name, -1) !== value) panel.SetAttributeInt(name, value); };

    function report(views) {                    // at every change, and once a second as a sign of life
        const now = JSON.stringify({ main: views, who, size: [hud.actuallayoutwidth, hud.actuallayoutheight].map(Math.round) });
        if (now === sent && ++beat % 30) return;
        $.Msg('[mwl] ' + (sent = now) + '\n');
    }
    function keep() {                           // the choices for the next start: live.py writes them to a file, build.py puts that into the next add-on
        const line = root.GetAttributeString('mw_save', '');
        if (!line || line === kept) return;
        kept = line;
        const parts = line.match(/[^]{1,500}/gu);                               // the game cuts long lines
        parts.forEach((part, i) => $.Msg('[mwl] ' + JSON.stringify({ keep: [i + 1, parts.length, part] }) + '\n'));
    }
    function look() {
        const list = cards(), seated = hud.BHasClass('joined_team') && hud.BHasClass('TeamSpectator') && list.length > 0;      // only for spectators
        list.forEach((card, i) => set(card, 'mw_slot', i + 1));                 // the number that citadel_spectate_topbar_player takes
        set(root, 'mw_players', seated ? 2 ** list.length - 1 : 0);
        set(root, 'mw_main', seated ? list.findIndex(watched) + 1 : 0);
        set(root, 'mw_blocked', seated ? 0 : 1);
        if (round++ % 30 === 0) who = seated ? names(list) : [];
        const popups = hud.FindChildTraverse('PopupManager');
        const away = popups && popups.Children().some((p) => p.visible) ||       // the game shows something else
            ['MwCovered', 'HudHidden', 'ShowEscapeMenu', 'HudTakeoverEnabled'].some((c) => hud.BHasClass(c));
        const over = ['MwOptions', 'MwStrip'].map((id) => hud.FindChildTraverse(id)).filter((p) => p && p.visible && p.actuallayoutwidth > 0).map(spot);
        const views = [];
        for (let k = 1; k <= VIEWS; k++) {
            const win = root.FindChildTraverse('MwWindow' + k), n = win.GetAttributeInt('mw_want', 0), card = list[n - 1];
            set(win, 'mw_dead', card && card.BHasClass('Dead') ? 1 : 0);
            since[k] = wish[k] === n ? since[k] + 1 : 0;
            wish[k] = n;
            win.FindChildTraverse('MwWaiting').SetHasClass('MwLate', since[k] > 60);       // the picture covers it, a change of player takes half a second
            if (!seated || !card || !win.BHasClass('MwOn')) continue;
            const place = spot(win.FindChildTraverse('MwView'));
            views.push([n, ...place, away || over.some((o) => meet(o, place)) ? 0 : 1]);       // 0: a menu lies there, no picture over it
        }
        report(views);
        keep();
    }
    if (!root) return $.Warning('[mwl] no windows in this HUD\n');
    set(root, 'mw_live', 1);
    if (!root.GetAttributeString('mw_saved', '')) root.SetAttributeString('mw_saved', globalThis.mwKept || '-');     // -: nothing kept yet, the script starts with its presets
    hud.AddClass('MwElsewhere');
    for (let k = 1; k <= VIEWS; k++) {
        const view = root.FindChildTraverse('MwWindow' + k).FindChildTraverse('MwView');
        (view.FindChildTraverse('MwWaiting') || $.CreatePanel('Label', view, 'MwWaiting')).text = 'Waiting for another game';
    }
    (function run() {
        if (globalThis.mwGeneration !== generation || !root.IsValid()) return;
        try { look(); } catch (e) { $.Warning('[mwl] ' + e + '\n'); }
        $.Schedule(0.03, run);
    })();
})();
