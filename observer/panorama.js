// Read the Multiwatch panels after the HUD update. The host supplies match and
// seat separately, from the session in which it created this HUD.
function mwObserverLayout(hud) {
    'use strict';
    const root = hud.FindChildTraverse('MwRoot');
    if (!root || !root.IsValid()) return null;
    let on = root.GetAttributeInt('mw_blocked', 1) === 0 && hud.BHasClass('joined_team') &&
             root.GetAttributeInt('mw_players', 0) !== 0 && root.visible;
    const hidden = ['HudHidden', 'ShowEscapeMenu', 'HudTakeoverEnabled', 'MwCovered'];
    for (let p = hud; on && p; p = p.GetParent())
        if (!p.visible || hidden.some((name) => p.BHasClass(name))) on = false;
    // The six windows are direct children. Avoid traversing every HUD subtree per frame.
    const windows = root.Children(), slots = [];
    let visible = 0;
    for (let k = 0; k < 6; k++) {
        const win = windows.find((p) => p.id === 'MwWindow' + k);
        if (!win || !win.IsValid()) return null;
        if (k && on && win.visible && win.BHasClass('MwOn')) visible |= 1 << k;
        slots.push({ wanted: win.GetAttributeInt('mw_want', 0), free: win.GetAttributeInt('mw_free', 0),
                     part: win.GetAttributeInt('mw_part', 0) });
    }
    return { visible, pane: root.GetAttributeInt('mw_pane', 0), sound: root.GetAttributeInt('mw_sound', 0),
             show_hud: hud.BHasClass('MwHudOff') ? 0 : 1, slots };
}
