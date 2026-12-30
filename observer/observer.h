/* Multiwatch's host API for a tournament client. All calls are synchronous.
   The host owns the world, camera controller, HUD, render targets and authorization. */
#ifndef MULTIWATCH_OBSERVER_H
#define MULTIWATCH_OBSERVER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32) && defined(MW_BUILD_DLL)
#define MW_API __declspec(dllexport)
#else
#define MW_API
#endif

enum { MW_VIEWS = 6, MW_PLAYERS = 30 };
enum MWStatus {
    MW_OK = 0, MW_INACTIVE, MW_FORBIDDEN, MW_STALE_SEAT, MW_INVALID_LAYOUT,
    MW_TARGET_UNAVAILABLE, MW_DRAW_FAILED, MW_WRONG_FRAME, MW_WRONG_TARGET
};

/* Supplied by the host from one immutable snapshot. Seat changes on every new
   grant, including a reconnect to the same match. Player n occupies bit n-1.
   freecam_allowed applies to extra cameras. The host controls the primary. */
typedef struct MWFrame {
    uint64_t match, seat, frame;
    uint32_t spectator, multiview_allowed, freecam_allowed;
    uint32_t players, hud_players, main_player;  /* 0 main_player = native free camera */
} MWFrame;

/* One entry per MwWindow<k>, including any gaps left by closed windows.
   'part' and 'pane' use the Panorama encoding width * 256 + height, in 240ths. */
typedef struct MWPanel {
    uint32_t wanted, free_mode, part;
} MWPanel;

typedef struct MWLayout {
    uint64_t match, seat;
    uint32_t visible, pane, sound, show_hud;    /* visible: bit k for each visible EXTRA view */
    MWPanel panel[MW_VIEWS];
} MWLayout;

/* Submit to a private target for this panel. Panel 0 is the host's main view.
   Free modes match mw_free (1 parked, 2 steered, 3 cursor). For a free camera
   both player fields are zero. No player HUD is permitted when hud_player is 0. */
typedef struct MWView {
    uint32_t panel, player, hud_player, free_mode, part;
} MWView;

/* Return identity from the actual rendered surfaces. Do not copy the request
   into this structure without verifying what the host rendered. */
typedef struct MWReceipt {
    uint64_t match, seat, frame;
    uint32_t panel, player, hud_player;
} MWReceipt;

/* Nonzero means the private target is ready. Zero aborts this batch. */
typedef int (*MWDraw)(void *snapshot, const MWView *view, MWReceipt *rendered);

typedef struct MWOutput {
    uint32_t panels, sound;                    /* bit 0 is the main view */
} MWOutput;

/* No retained state or callbacks. On MW_OK, recheck the seat at presentation
   and publish all indicated panels together. Otherwise discard staged targets,
   clear previous extras and leave the normal client in control. */
MW_API int mw_observer_render_v1(const MWFrame *frame, const MWLayout *layout,
                                 MWDraw draw, void *snapshot, MWOutput *out);

#ifdef __cplusplus
}
#endif
#endif
