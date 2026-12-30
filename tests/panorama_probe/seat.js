// Optional component for the isolated local bot fixture. No role is inferred
// from having a target, a death camera or merely having joined a team.
function mwLocalSeat(hud, log) {
    let sawChoice = false, started = false, stopped = false;
    function marked(item, name) {
        return !!item && (item.BHasClass(name) ||
            (typeof item.BAscendantHasClass === 'function' && item.BAscendantHasClass(name)));
    }
    function state() {
        const bar = hud.FindChildTraverse('spectate_bar');
        const control = bar && (bar.FindChildTraverse('swap_camera') || bar.FindChildTraverse('cursor_mode'));
        const has = (name) => marked(hud, name) || marked(bar, name) || marked(control, name);
        const top = hud.FindChildTraverse('TopBar');
        return {
            joined: has('joined_team'), spectator: has('TeamSpectator'), mode: has('spec_mode'),
            player: has('localPlayerTeam1') || has('localPlayerTeam2') ||
                !!(top && top.FindChildrenWithClassTraverse('LocalPlayer').length),
            playback: has('replay_playback')
        };
    }
    function valid(s) {
        return s.joined && s.spectator && s.mode && !s.player && !s.playback;
    }
    function ready() {
        if (stopped || !hud.IsValid()) return false;
        const s = state();
        if (s.playback || s.player) { stopped = true; return false; }
        if (!s.joined && !sawChoice) {
            const buttons = hud.FindChildrenWithClassTraverse('SpectateButton').filter((p) =>
                p.BHasClass('JoinTeamButton') && p.visible && p.actuallayoutwidth > 0 && p.actuallayoutheight > 0);
            if (buttons.length === 1) {
                // TeamSpectator is already present on the choice screen.
                // Wait for the operator's actual selection and the joined HUD.
                sawChoice = true;
                log('Waiting for Spectate selection');
            }
            return false;
        }
        if (s.joined && !sawChoice) { stopped = true; return false; }
        if (sawChoice && valid(s) && !started) {
            started = true;
            log('Local spectator ' + JSON.stringify(s));
            $.DispatchEvent('CitadelConCommand', 'citadel_solo_bot_match 1');
        }
        return started && valid(s);
    }
    function active() {
        return !stopped && started && hud.IsValid() && valid(state());
    }
    function watch(test) {
        // Once the seat goes away, never resume queued work for a new seat.
        if (!active()) {
            stopped = true;
            if (test.IsValid()) test.visible = false;
            log('Seat ended');
        } else if (test.IsValid() && test.visible) {
            $.Schedule(.05, () => watch(test));
        }
    }
    return { ready, active, watch, state };
}
