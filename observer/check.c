/* Offline consumer of the public header and the import library. Synthetic host
   only. No game, renderer, or access to a running client is needed. */
#include "observer.h"
#include <stdio.h>
#include <stdlib.h>

enum Fault { OK, FAIL, OLD_FRAME, OLD_SEAT, OTHER_PANEL, OTHER_PLAYER, OTHER_HUD };
typedef struct Sample {
    MWFrame frame;
    MWView staged[MW_VIEWS];
    uint32_t drawn;
    enum Fault fault;
} Sample;

static int draw(void *context, const MWView *view, MWReceipt *r)
{
    Sample *s = context;
    if (view->panel >= MW_VIEWS || (s->drawn & (1u << view->panel))) return 0;
    s->staged[view->panel] = *view;
    s->drawn |= 1u << view->panel;
    r->match = s->frame.match;
    r->seat = s->frame.seat;
    r->frame = s->frame.frame;
    r->panel = view->panel;
    r->player = view->player;
    r->hud_player = view->hud_player;
    /* Faults on the last extra view, after earlier views succeeded. */
    if (view->panel == 5) switch (s->fault) {
        case FAIL: return 0;
        case OLD_FRAME: --r->frame; break;
        case OLD_SEAT: --r->seat; break;
        case OTHER_PANEL: r->panel = 1; break;
        case OTHER_PLAYER: r->player = 1; break;
        case OTHER_HUD: r->hud_player = 1; break;
        default: break;
    }
    return 1;
}

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "Check failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (0)
#define RUN mw_observer_render_v1(&s.frame, &layout, draw, &s, &out)
#define REJECT(why) do { \
    s.drawn = 0; out.panels = 63; out.sound = 5; \
    CHECK(RUN == (why)); CHECK(!out.panels && !out.sound); \
} while (0)

int main(int argc, char **argv)
{
    Sample s = { { 10000000001ULL, 2, 345, 1, 1, 1, 4095, 4095, 1 }, { {0} }, 0, OK };
    MWLayout layout = { s.frame.match, s.frame.seat, 62, 20600, 5, 1, { {0} } };
    MWOutput out = {0};
    uint32_t k;
    for (k = 0; k < MW_VIEWS; ++k) {
        layout.panel[k].wanted = k + 1;
        layout.panel[k].part = layout.pane;
    }
    if (argc > 1) {  /* Playback of a layout from tests/observer_ui.js */
        int status;
        CHECK(argc == 1 + 4 + 3 * MW_VIEWS);
        layout.visible = (uint32_t)atoi(argv[1]);
        layout.pane = (uint32_t)atoi(argv[2]);
        layout.sound = (uint32_t)atoi(argv[3]);
        layout.show_hud = (uint32_t)atoi(argv[4]);
        for (k = 0; k < MW_VIEWS; ++k) {
            layout.panel[k].wanted = (uint32_t)atoi(argv[5 + 3*k]);
            layout.panel[k].free_mode = (uint32_t)atoi(argv[6 + 3*k]);
            layout.panel[k].part = (uint32_t)atoi(argv[7 + 3*k]);
        }
        status = RUN;
        CHECK(out.panels == s.drawn);
        printf("%d %u %u\n", status, out.panels, out.sound);
        for (k = 0; k < MW_VIEWS; ++k) if (s.drawn & (1u << k)) {
            const MWView *v = &s.staged[k];
            printf("%u %u %u %u %u\n", v->panel, v->player, v->hud_player, v->free_mode, v->part);
        }
        return 0;
    }

    CHECK(RUN == MW_OK && s.drawn == 63 && out.panels == 63 && out.sound == 5);
    for (k = 0; k < MW_VIEWS; ++k) CHECK(s.staged[k].player == k+1 && s.staged[k].hud_player == k+1);
    puts("Six view requests accepted for one synthetic observer frame.");
    s.frame.spectator = 0; REJECT(MW_FORBIDDEN); CHECK(!s.drawn);
    s.frame.spectator = 1; s.frame.multiview_allowed = 0; REJECT(MW_FORBIDDEN);
    s.frame.multiview_allowed = 1;
    ++layout.seat; REJECT(MW_STALE_SEAT); --layout.seat;
    ++layout.match; REJECT(MW_STALE_SEAT); --layout.match;
    layout.visible = 64; REJECT(MW_INVALID_LAYOUT);
    layout.visible = 0; REJECT(MW_INACTIVE);
    layout.visible = 62;
    s.frame.main_player = 7; REJECT(MW_WRONG_TARGET); CHECK(!s.drawn);
    s.frame.main_player = 1;
    layout.panel[5].part = 0; REJECT(MW_INVALID_LAYOUT);
    layout.panel[5].part = layout.pane;
    layout.panel[5].wanted = 31; REJECT(MW_TARGET_UNAVAILABLE); CHECK(!s.drawn);
    layout.panel[5].wanted = 6;
    s.frame.players &= ~(1u << 5); REJECT(MW_TARGET_UNAVAILABLE); CHECK(!s.drawn);
    s.frame.players = 4095;
    layout.panel[5].free_mode = 1; s.frame.freecam_allowed = 0; REJECT(MW_FORBIDDEN);
    s.frame.freecam_allowed = 1;
    layout.panel[5].free_mode = 2; layout.panel[4].free_mode = 3; REJECT(MW_INVALID_LAYOUT);
    layout.panel[5].free_mode = layout.panel[4].free_mode = 0;

    s.fault = FAIL; REJECT(MW_DRAW_FAILED); CHECK(s.drawn == 63);
    s.fault = OLD_FRAME; REJECT(MW_WRONG_FRAME);
    s.fault = OLD_SEAT; REJECT(MW_WRONG_FRAME);
    s.fault = OTHER_PANEL; REJECT(MW_WRONG_TARGET);
    s.fault = OTHER_PLAYER; REJECT(MW_WRONG_TARGET);
    s.fault = OTHER_HUD; REJECT(MW_WRONG_TARGET);
    s.fault = OK; s.drawn = 0; ++s.frame.frame;
    layout.sound = 8; s.frame.hud_players &= ~(1u << 5);
    CHECK(RUN == MW_OK && !out.sound && s.staged[5].player == 6 && !s.staged[5].hud_player);
    puts("Seat, permissions, frame, player, HUD and listener checks passed.");
    return 0;
}
