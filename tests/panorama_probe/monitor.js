// Diagnostic for an isolated replay or local bot spectator. No native Multiwatch symbols.
// The two columns receive different slot hints. The normal spectator command
// is a positive control for the main camera, never a way to drive an inset.
(function () {
    'use strict';
    const hud = $.GetContextPanel();
    const log = (s) => $.Msg('[MW-Panorama] ' + s + '\n');
    const replay = () => hud.IsValid() && hud.BHasClass('replay_playback');
    const seat = typeof mwLocalSeat === 'function' ? mwLocalSeat(hud, log) : null;
    const active = seat ? seat.active : replay;
    function names(obj) {
        const a = [];
        for (const key in obj) a.push(key);
        for (let p = obj; p && p !== Object.prototype && p !== Function.prototype; p = Object.getPrototypeOf(p)) {
            for (const key of Object.getOwnPropertyNames(p)) if (!a.includes(key)) a.push(key);
        }
        return a.sort();
    }
    function describe(label, obj, base) {
        try {
            const methods = names(obj).filter((key) => !base.includes(key));
            log(label + ' additions=' + methods.length);
            for (let i = 0; i < methods.length; i += 28) log(label + ' ' + methods.slice(i, i + 28).join(' '));
        } catch (e) { log(label + ' reflection ' + String(e)); }
    }
    function command(cmd) {
        if (active()) $.DispatchEvent('CitadelConCommand', cmd);
    }
    const panels = [];
    function primary() {
        const bar = hud.FindChildTraverse('TopBar'), portraits = [];
        for (const team of ['TeamFriendly', 'TeamEnemy']) {
            const side = bar && bar.FindChildTraverse(team);
            const list = side && side.FindChildTraverse('PlayersContainer');
            if (list) for (const card of list.Children()) portraits.push(card);
        }
        portraits.sort((a, b) => a.GetPositionWithinWindow().x - b.GetPositionWithinWindow().x);
        return (portraits.findIndex((p) => p.BHasClass('SpectatorTarget')) + 1) + '/' + portraits.length;
    }
    function run() {
        if (!active()) return;
        const test = hud.FindChildTraverse('MwPanelTest');
        if (!test) return log('Missing test container');
        test.visible = true;
        if (seat) seat.watch(test);
        const base = names(test);
        describe('Panel', test, []);
        describe('HUD', hud, base);
        describe('$', $, []);
        log('Camera globals ' + names(globalThis).filter((n) => /camera|viewport|spectat|monitor|render|pov|scene|observer|player/i.test(n)).join(' '));
        log('Start ' + primary());
        function createPair(row) {
            for (let col = 0; col < 2; col++) {
                const name = 'CitadelMonitorPanel', player = col ? 7 : 1, slot = player - 1;
                const xml = row && seat;
                const cell = xml ? test.FindChildTraverse('MwSeatCell' + col) :
                    $.CreatePanel('Panel', test, 'MwCell' + row + col, { hittest: 'false' });
                if (!cell) { log('Missing seat cell ' + col); continue; }
                cell.style.position = (col ? 1460 : 20) + 'px ' + (180 + row * 308) + 'px 0px';
                cell.style.width = '440px';
                cell.style.height = '284px';
                cell.style.backgroundColor = col ? '#542c4c' : '#173f5c';
                const title = $.CreatePanel('Label', cell, '');
                title.style.position = '8px 3px 0px';
                title.style.fontSize = '19px';
                title.style.color = '#fff2de';
                const prefix = (xml ? 'HUD layout' : row ? 'Properties' : name) + '    /    requested ';
                title.text = prefix + player;
                // Undocumented hints are hypotheses, not evidence that a selector exists.
                const options = { hittest: 'false', rendershadows: 'true', rendervolumetricfog: 'false', renderportals: 'false',
                    player: String(player), playerid: String(slot), playerindex: String(player), playerslot: String(slot),
                    player_slot: String(slot), slot: String(slot), target: String(player), targetplayer: String(player) };
                try {
                    const p = xml ? cell.FindChildTraverse('MwMonitor')
                            : row ? $.CreatePanelWithProperties(name, cell, 'MwTest' + row + col, options)
                                  : $.CreatePanel(name, cell, 'MwTest' + row + col, options);
                    if (!p) { log(name + ' unavailable'); continue; }
                    if (xml) {
                        for (const key of ['player', 'playerindex', 'target', 'targetplayer', 'playerid', 'playerslot', 'player_slot', 'slot'])
                            p.SetAttributeInt(key, Number(options[key]));
                    } else {
                        p.style.width = '426px';
                        p.style.height = '240px';
                        p.style.position = '7px 32px 0px';
                    }
                    log(prefix + player + ' type=' + p.paneltype);
                    if (!col) describe(name, p, base);
                    panels.push({ p, title, col, prefix });
                } catch (e) { cell.visible = false; log(prefix + ' creation ' + String(e)); }
            }
        }
        createPair(0);
        if (seat || typeof $.CreatePanelWithProperties === 'function') createPair(1);
        // Check scene rendering independently, and let the stock player cam
        // parent initialize its own child if the layout supports that.
        for (const [type, x, options] of [
            ['CitadelScenePanel', 480, { map: 'ui/hero_select_backer/hero_select_backer', camera: 'hero_select_backer_camera' }],
            ['HudPlayerCam', 1010, {}],
            ['HudPlayerCamMonitor', 1010, {}],
            ['GameMonitorPanel', 1010, {}]
        ]) {
            try {
                const p = $.CreatePanel(type, test, 'Mw' + type, options);
                if (!p) { log(type + ' unavailable'); continue; }
                p.style.width = '426px';
                p.style.height = '240px';
                p.style.position = x + 'px 742px 0px';
                p.style.backgroundColor = '#1c2840';
                log(type + ' type=' + p.paneltype + ' child=' + !!p.FindChildTraverse('PlayerCamMonitor'));
                describe(type, p, base);
            } catch (e) { log(type + ' creation ' + String(e)); }
        }
        const label = $.CreatePanel('Label', test, 'MwPhase');
        label.style.position = '774px 180px 0px';
        label.style.backgroundColor = '#1c2840';
        label.style.fontSize = '20px';
        label.style.color = '#fff2de';
        function phase(name) {
            if (!active()) return;
            label.text = '   Sample ' + name + '    /    main ' + primary() + '   ';
            log('sample ' + name + ' main=' + primary() + ' sizes=' + panels.map(({p}) => p.IsValid() ?
                p.actuallayoutwidth + 'x' + p.actuallayoutheight : 'removed').join(','));
            if (name === 'A') for (const { p } of panels) {
                const pos = p.GetPositionWithinWindow();
                log('panel ' + p.id + ' x=' + pos.x + ' y=' + pos.y + ' scale=' + p.actualuiscale_x +
                    ' visible=' + p.visible + ' ready=' + (typeof p.BReadyForDisplay === 'function' && p.BReadyForDisplay()));
            }
        }
        $.Schedule(0.6, () => command('citadel_spectate_topbar_player 1'));
        $.Schedule(2.2, () => phase('A'));
        $.Schedule(3.4, () => command('citadel_spectate_topbar_player 7'));
        $.Schedule(5.2, () => phase('B'));
        $.Schedule(6.6, () => {
            if (!active()) return;
            for (const { p, title, col, prefix } of panels) {
                const player = col ? 1 : 7;
                if (!p.IsValid()) continue;
                title.text = prefix + player;
                for (const key of ['player', 'playerindex', 'target', 'targetplayer']) p.SetAttributeInt(key, player);
                for (const key of ['playerid', 'playerslot', 'player_slot', 'slot']) p.SetAttributeInt(key, player - 1);
            }
            phase('HINTS_REVERSED');
        });
        $.Schedule(8.2, () => phase('C'));
        // Distinguish the game's built-in teammate view from a selectable
        // monitor. Use the spelling in the installed citadel_keys.lst.
        $.Schedule(9.2, () => command('+citadel_swtich_player_cam 2'));
        $.Schedule(10.3, () => phase('D'));
        $.Schedule(11.2, () => command('-citadel_swtich_player_cam 2'));
        $.Schedule(11.8, () => command('spec_mode 4'));
        $.Schedule(13.2, () => phase('E'));
        $.Schedule(14.4, () => { if (test.IsValid()) test.visible = false; log('done'); });
    }
    let attempts = 0;
    function wait() {
        if (!hud.IsValid()) return;
        const ready = seat ? seat.ready() : replay() && hud.BHasClass('joined_team');
        if (ready && primary() !== '0/0') {
            log('Ready');
            $.Schedule(seat ? 8 : .8, () => { if (active()) try { run(); } catch (e) { log('Error ' + String(e)); } });
            return;
        }
        if (!(attempts % 20)) log('waiting replay=' + replay() + ' joined=' + hud.BHasClass('joined_team') +
            ' primary=' + primary() + (seat ? ' seat=' + JSON.stringify(seat.state()) : ''));
        if (++attempts < (seat ? 240 : 180)) $.Schedule(.25, wait);
    }
    log('loaded');
    $.Schedule(.25, wait);
})();
