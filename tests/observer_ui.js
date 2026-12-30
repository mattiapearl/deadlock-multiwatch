// Append to panorama.js and the built UI in a seated, non-replay lobby.
// Read the attributes consumed by the renderer in window ID order, even when a window is hidden.
(() => {
    const snapshot = () => mwObserverLayout(hud);

    function order(text) {
        const n = root.GetAttributeInt('mw_order_n', 0) + 1;
        root.SetAttributeString('mw_order', text);
        root.SetAttributeInt('mw_order_n', n);
        wait(.3);
        if (root.GetAttributeInt('mw_order_done', 0) !== n || root.GetAttributeInt('mw_order_refused', 0) === n)
            throw new Error('Dock order failed: ' + text);
    }

    root.SetAttributeInt('mw_cursor', 1);
    wait(1.2);
    if (hud.BHasClass('replay_playback') || !front.FindChildrenWithClassTraverse('MwPick')[6].visible)
        throw new Error('Expected the seventh portrait button in the live spectator HUD');
    pick(7);
    root.SetAttributeInt('mw_cursor', 0);
    const pip = snapshot();

    key('f10');
    const six = snapshot();
    hud.AddClass('ShowEscapeMenu');
    wait(.3);
    const menu = snapshot();
    hud.RemoveClass('ShowEscapeMenu');
    wait(.3);
    order('player 9 2');
    order('sound 2');
    const changed = snapshot();
    order('free 2');
    const free = snapshot();
    order('free 2');
    order('sound 3');
    order('close 1');
    key('h');
    const gap = snapshot();

    // A team change can revoke the spectator seat while the HUD and portraits still exist.
    root.SetAttributeInt('mw_blocked', 1);
    wait(.3);
    const closed = snapshot();
    out.push({ pip, six, menu, changed, free, gap, closed });
})();
