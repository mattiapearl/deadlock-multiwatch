// The other half of Multiwatch Live: runs in the game whose picture is shown in a window of the main game. It takes the spectator seat by itself,
// watches the player that live.py asks for, and says whom it shows. Orders come as a config file that the game itself runs, answers go to console.log;
// so the game needs neither the keyboard nor the front.
(function () {
    'use strict';
    const generation = globalThis.mwSeat = (globalThis.mwSeat || 0) + 1;
    const hud = $.GetContextPanel();
    let sent = '', beat = 0, pressed = 0, who = [];

    const command = (text) => $.DispatchEvent('CitadelConCommand', text);
    function cards() {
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

    function sit() {                            // press "Spectate" once; the hero buttons are never touched
        const buttons = hud.FindChildrenWithClassTraverse('SpectateButton').filter((b) => b.BHasClass('JoinTeamButton') && b.visible && b.actuallayoutwidth > 0);
        if (buttons.length !== 1 || beat - pressed < 20) return;
        pressed = beat;
        $.DispatchEvent('Activated', buttons[0], 'mouse');
    }
    function look() {
        beat++;
        const list = cards(), joined = hud.BHasClass('joined_team'), seated = joined && hud.BHasClass('TeamSpectator') && list.length > 0;
        hud.SetHasClass('MwSeat', seated);
        if (!joined) sit();
        if (seated) command('exec multiwatch_order');                           // a player on a team never takes orders
        if (beat % 10 === 1) who = seated ? names(list) : [];
        const now = JSON.stringify({ seat: seated ? 1 : 0, shows: seated ? list.findIndex(watched) + 1 : 0, of: list.length, who });
        if (now !== sent || beat % 10 === 0) $.Msg('[mwl] ' + (sent = now) + '\n');
    }
    (function run() {
        if (globalThis.mwSeat !== generation || !hud.IsValid()) return;
        try { look(); } catch (e) { $.Warning('[mwl] ' + e + '\n'); }
        $.Schedule(0.1, run);
    })();
})();
