#include "observer.h"

static int valid_part(uint32_t part)
{
    uint32_t width = part >> 8, height = part & 255;
    return width && width <= 240 && height && height <= 240;
}

static int contains(uint32_t mask, uint32_t player)
{
    return player && player <= MW_PLAYERS && (mask & (1u << (player - 1)));
}

int mw_observer_render_v1(const MWFrame *frame, const MWLayout *layout,
                          MWDraw draw, void *snapshot, MWOutput *out)
{
    MWView views[MW_VIEWS] = {0};
    uint32_t k, panels, sound, steering = 0;
    if (!out) return MW_INVALID_LAYOUT;
    out->panels = out->sound = 0;
    if (!frame || frame->spectator != 1 || frame->multiview_allowed != 1 ||
        !frame->match || !frame->seat) return MW_FORBIDDEN;
    if (!layout || !draw || !snapshot) return MW_INVALID_LAYOUT;
    if (frame->match != layout->match || frame->seat != layout->seat) return MW_STALE_SEAT;
    if (!layout->visible) return MW_INACTIVE;
    if ((layout->visible & ~((1u << MW_VIEWS) - 2u)) ||
        (layout->pane && (!valid_part(layout->pane) || layout->pane != layout->panel[0].part)))
        return MW_INVALID_LAYOUT;

    /* Validate the entire layout before asking for even the first render.
       Hidden panels may still have old attributes. Never consult their targets. */
    panels = layout->visible | 1u;
    sound = layout->sound;
    if (sound >= MW_VIEWS || !(panels & (1u << sound))) sound = 0;
    for (k = 0; k < MW_VIEWS; ++k) {
        const MWPanel *panel = &layout->panel[k];
        MWView *view = &views[k];
        if (!(panels & (1u << k))) continue;
        view->panel = k;
        view->part = k ? panel->part : layout->pane;
        if (layout->pane ? !valid_part(view->part) : view->part != 0) return MW_INVALID_LAYOUT;
        if (!k) {
            /* The main camera is authoritative, even during a UI target change. */
            view->player = frame->main_player;
            if (layout->pane && panel->wanted != view->player) return MW_WRONG_TARGET;
            if (!view->player) continue;
        } else if (panel->free_mode) {
            if (frame->freecam_allowed != 1) return MW_FORBIDDEN;
            if (panel->free_mode > 3 || (panel->free_mode >= 2 && ++steering > 1)) return MW_INVALID_LAYOUT;
            view->free_mode = panel->free_mode;
            continue;
        } else {
            view->player = panel->wanted;
        }
        if (!contains(frame->players, view->player)) return MW_TARGET_UNAVAILABLE;
        if (layout->show_hud && contains(frame->hud_players, view->player)) view->hud_player = view->player;
    }

    /* Staging is per frame. A stale texture, wrong hero or mismatched HUD
       cancels the entire presentation, including its listener switch. */
    for (k = 0; k < MW_VIEWS; ++k) {
        MWReceipt r = {0};
        const MWView *v = &views[k];
        if (!(panels & (1u << k))) continue;
        if (!draw(snapshot, v, &r)) return MW_DRAW_FAILED;
        if (r.match != frame->match || r.seat != frame->seat || r.frame != frame->frame)
            return MW_WRONG_FRAME;
        if (r.panel != k || r.player != v->player || r.hud_player != v->hud_player)
            return MW_WRONG_TARGET;
    }
    out->panels = panels;
    out->sound = sound;
    return MW_OK;
}
