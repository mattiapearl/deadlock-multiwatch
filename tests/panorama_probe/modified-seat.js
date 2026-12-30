// Optional MW_DEV driver for an isolated local match with the existing mod.
// Observe native output flags. Never set team, main target state or camera output.
(function () {
    'use strict';
    const hud = $.GetContextPanel();
    const log = text => $.Msg('[MW-Panorama] ' + text + '\n');
    const root = hud.FindChildTraverse('MwRoot');
    const active = () => hud.IsValid() && root && root.IsValid() &&
        !hud.BHasClass('replay_playback') && hud.BHasClass('joined_team') &&
        root.GetAttributeInt('mw_blocked', 1) === 0;
    function later(seconds, fn) {
        $.Schedule(seconds, () => {
            if (active()) try { fn(); } catch (e) { log('Error ' + String(e)); }
        });
    }
    function command(name) { if (active()) $.DispatchEvent('CitadelConCommand', name); }
    function targets() {
        const bar = hud.FindChildTraverse('TopBar'), cards = [];
        for (const team of ['TeamFriendly', 'TeamEnemy']) {
            const side = bar && bar.FindChildTraverse(team);
            const list = side && side.FindChildTraverse('PlayersContainer');
            if (list) for (const card of list.Children()) {
                const slot = card.GetAttributeInt('mw_slot', 0);
                if (slot) cards.push({slot, x:card.GetPositionWithinWindow().x});
            }
        }
        return cards.sort((a,b) => a.x - b.x).map(c => c.slot);
    }
    function sample(phase) {
        const win = root.FindChildTraverse('MwWindow1'), panel = win.FindChildTraverse('MwMonitor');
        const pos = panel.GetPositionWithinWindow();
        log('sample ' + phase + ' main=' + root.GetAttributeInt('mw_main', 0) +
            ' inset=' + win.GetAttributeInt('mw_want', 0) + ' shown=' + win.BHasClass('MwOn') +
            ' eye=' + !!win.GetAttributeString('mw_eye', '') + ' free=' + win.GetAttributeInt('mw_free', 0) +
            ' rect=' + [pos.x, pos.y, panel.actuallayoutwidth, panel.actuallayoutheight].join(','));
    }
    function run() {
        const slots = targets();
        log('Start slots=' + slots.join(','));
        if (slots.length < 8) { log('Error roster incomplete'); return; }
        const main = n => command('citadel_spectate_topbar_player ' + n);
        const inset = n => root.SetAttributeInt('mw_request', 100 + slots[n - 1]);
        sample('AUTO');
        main(1);
        later(.6, () => inset(7));
        later(2, () => sample('A'));
        later(3.2, () => inset(8));
        later(4.6, () => sample('B'));
        later(5.8, () => main(6));
        later(7.5, () => sample('C'));
        later(8.7, () => main(8));  // same hero as the inset, as a visual reference
        later(10.3, () => sample('D'));
        later(11.5, () => inset(7));
        later(13, () => sample('E'));
        later(14.5, () => log('done'));
    }
    function wait() {
        if (!hud.IsValid() || hud.BHasClass('replay_playback')) return;
        if (!active()) { $.Schedule(.25, wait); return; }
        log('Ready');
        command('citadel_solo_bot_match 1');
        later(9, run);
    }
    log('loaded');
    $.Schedule(.25, wait);
})();
