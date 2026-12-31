/* multiwatch.c - the code multiwatch adds to client.dll (patcher.py links the compiled object into the DLL).

   In the HUD, the panel with id "MwRoot" holds the windows, MwWindow0 to MwWindow5. Inside a window the layout and script put a
   CitadelMonitorPanel (another view of the game) and copies of the game's own HUD panels (abilities, items, health, souls). MwWindow0
   has no view of its own: in split screen it lies on the main picture. This code
     - points the camera of every window at the window's player (mw_camera),
     - makes the HUD copies inside a window show that player instead of the player in the main view (mw_tick, mw_event, bind),
     - puts the main picture into its part of the screen in split screen (mw_viewport, mw_widen, mw_matrices)
       and lets it leave out only what is hidden there (mw_lookup),
     - tells the script who can be shown, how long a frame takes, and about the mouse pointer and Ctrl, through attributes on MwRoot, on
       the windows and on the top-bar cards (publish),
     - passes console requests on to the script (request),
     - keeps the choices for windows, HUD and keys in citadel/cfg/multiwatch_window.txt (settings).
   The script decides who is shown: attribute mw_want on a window = player number (as in spec_player), 0 = nobody.
   mw_part on a window and mw_pane on MwRoot = part of the screen it fills in split screen (width * 256 + height, in 1/240 of the screen),
   0 = a window of its own, or the main picture on the whole screen.
   It is for watching: everything here stays off unless this game's own player has a spectator's seat, which shows the whole match anyway.
   No C runtime, no static pointers: every address below is filled in by patcher.py. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef unsigned long long u64;
unsigned long __readgsdword(unsigned long);
double sqrt(double);
double fabs(double);
void __movsb(u8 *, const u8 *, u64);
long _InterlockedExchange(volatile long *, long);
#pragma intrinsic(__readgsdword, sqrt, fabs, __movsb, _InterlockedExchange)

/* in the game (addresses resolved by patcher.py) */
extern u8 *game_entities, *game_spec_track, *game_r_farz, *game_ui, *game_r_citadel_upscaling, *game_citadel_camera_hero_fov, *game_sensitivity, *game_m_yaw, *game_zoom_sensitivity_ratio, *game_mouse_inverty,
          *game_citadel_camera_pitch_inverted, *game_citadel_observer_roaming_speed;
extern u8  game_effects[];                          /* what colours the whole picture: from +18h on 6 x 28h, each with +8 number of events that fade it in and out */
extern u8 *game_entity_by_index(u8 *entities, int index);
extern u8 *game_controller(int slot);               /* player number - 1 -> player controller, 0 when there is no such player */
extern int game_entry(void *module, u32 reason, void *reserved);
extern void game_hud_update(u8 *hud);
extern void game_health_labels(u8 *container);
extern u8  game_camera(u8 *panel, float *origin, float *angles, float *znear, float *zfar, float *fov);
extern u64 game_event(u8 *helper, void *event);
extern void game_place(u8 *bar, float width, float height), game_place_plain(u8 *panel, float width, float height);  /* put the parts in place: health bar, any other panel */
extern void game_souls_target(u8 *panel, void *event); /* souls panel: "another player is being watched" */
extern u64 game_message0(u8 *panel, void *message), game_message1(u8 *panel, void *message), game_message2(u8 *panel, void *message);
extern u64 game_message3(u8 *panel, void *message), game_message4(u8 *panel, void *message);
extern u64 game_bought(u8 *panel, void *message);
extern void game_toast(u8 *panel, u32 *item, u8 sold, u8 loud);
extern void game_crosshair_renew(u8 *panel, void *event);        /* crosshair panel: make its parts (they depend on the hero) again */
extern void game_health_clear(u8 *panel, void *event);           /* health panel: forget the damage and healing numbers beside the bar */
extern u8 *game_viewed_pawn(u8 flag);
extern void game_viewport(int screen, int *x, int *y, int *width, int *height, int *a, int *b);      /* where on the screen the main picture goes */
extern float game_widen(float fov, float ratio);    /* field of view of a 4:3 picture -> of one with another shape; ratio = its shape / (4:3) */
extern void game_matrices(void *engine, void *view, float *to_view, float *to_projection, float *to_screen, float *to_pixels);   /* of the main picture */
extern void game_lookup(void *values, u32 name, float *size);       /* gives the graphics card a value for its programs: see mw_lookup */
extern u8 *game_local_controller(int screen);
extern void game_listener(void *client, float *ears, int screen);       /* where the sound is heard from: place, angles, a unit's number, flags */
extern const float *game_view_origin(int screen), *game_view_angles(int screen);        /* of the main view */
extern u8 game_cursor(void);                        /* is the mouse pointer shown while watching? */
extern u8 game_image[];                             /* the DLL itself (its first byte) */
extern u8 vt_health[], vt_abilities[], vt_passives[], vt_icon[], vt_actives[], vt_active_icon[], vt_items[], vt_item_icon[], vt_souls[], vt_status[], vt_crosshair[], vt_level[], vt_card[];
extern void *(*imp_CreateFileW)(const u16 *, u32, u32, void *, u32, u32, void *);
extern int (*imp_ReadFile)(void *, void *, u32, u32 *, void *);
extern int (*imp_WriteFile)(void *, const void *, u32, u32 *, void *);
extern int (*imp_CloseHandle)(void *);
extern u32 (*imp_GetModuleFileNameW)(void *, u16 *, u32);
extern double (*imp_Plat_FloatTime)(void);              /* seconds */
extern void *(*imp_GetModuleHandleA)(const char *);
extern void *(*imp_GetProcAddress)(void *, const char *);

/* field offsets, written by patcher.py */
struct { int scene_node, origin, camera_angles, crouch, hero_pawn, life_state, eye_angles, team, abilities, list, kind, card_slot, level_slot; } mw_offsets = { 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1 };

/* "viewed player" override: while mw_override_thread is this thread, the game's two viewed-pawn functions return mw_override_pawn */
u8 *mw_override_pawn = 0; u32 mw_override_thread = 0;
static u8 *root;                                    /* the UI panel around all windows this frame, or 0 */
static u32 frame;
static u32 drawn;                                   /* counts the main pictures */
static u8 blocked = 1;                              /* 1 = this game's own player is no spectator: show nothing */

typedef struct { int places, unused; u64 seen[64]; } visibility;      /* one bit for every place on the map */
typedef struct {
    u8 *ui;                                         /* the window's UI panel this frame, or 0 */
    int wanted;                                     /* its player's number this frame, 0 = nobody */
    int crosshair_of;                               /* the player whose hero the crosshair panel was made for */
    u32 part;                                       /* attribute mw_part: its part of a split screen, as in mw_pane; 0 = a window of its own */
    int numbers_of;                                 /* whose damage numbers its health panel has collected (player number) */
    int smoothed; double last, changed, step; float seen[2], first[2], second[2];        /* see smooth() */
    float camera_at[3], angles[3], player_at[3];    /* where its camera and its player are this frame */
    int free; float speed[3]; double flown;         /* attribute mw_free: 0 = the camera follows the player; see fly() */
    u32 shown;                                      /* the last main picture together with which it was drawn */
    u32 times, first_time;                          /* counts its pictures; the count when they were last measured */
    visibility from[2];                             /* what can be seen from there */
} window;
enum { WINDOWS = 6 };
static window windows[WINDOWS];

/* ---- UI panels. ui = the engine side of a panel, obj = the game side ([obj+8] = ui) */
#define CALL(type, p, offset) ((type)(*(void ***)(p))[(offset) / 8])
static u8 *ui_object(u8 *ui)            { return CALL(u8 *(*)(u8 *), ui, 0x40)(ui); }
static const char *ui_id(u8 *ui)        { return CALL(const char *(*)(u8 *), ui, 0x50)(ui); }
static u8 *ui_parent(u8 *ui)            { return CALL(u8 *(*)(u8 *), ui, 0xf8)(ui); }
static u8 *ui_find(u8 *ui, const char *id) { return CALL(u8 *(*)(u8 *, const char *), ui, 0x178)(ui, id); }
static int ui_count(u8 *ui)             { return CALL(int (*)(u8 *), ui, 0x1b8)(ui); }
static u8 *ui_child(u8 *ui, int i)      { return CALL(u8 *(*)(u8 *, int), ui, 0x1c0)(ui, i); }
static u16 ui_symbol(const char *name)  { return CALL(u16 (*)(u8 *, int, const char *), game_ui, 0x390)(game_ui, 0, name); }
static int ui_get(u8 *ui, u16 name, int none)               { return CALL(int (*)(u8 *, u16, int), ui, 0x8f0)(ui, name, none); }
static void ui_set(u8 *ui, u16 name, int value)             { if (ui_get(ui, name, -99) != value) CALL(void (*)(u8 *, u16, int), ui, 0x920)(ui, name, value); }
static const char *ui_get_text(u8 *ui, u16 name)            { return CALL(const char *(*)(u8 *, u16, const char *), ui, 0x8e8)(ui, name, ""); }
static void ui_set_text(u8 *ui, u16 name, const char *text) { CALL(void (*)(u8 *, u16, const char *), ui, 0x918)(ui, name, text); }

static int same(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

static void find_windows(u8 *hud)                   /* MwRoot is a direct child of the HUD, the windows are direct children of MwRoot */
{
    static char name[] = "MwWindow0"; u8 *ui = *(u8 **)(hud + 8); int i, k;
    root = 0;
    for (k = 0; k < WINDOWS; k++) windows[k].ui = 0;
    if (!ui || !game_ui) return;
    for (i = ui_count(ui); i-- > 0 && !root;) { u8 *c = ui_child(ui, i); const char *id = c ? ui_id(c) : 0; if (id && same(id, "MwRoot")) root = c; }
    if (!root) return;
    for (i = ui_count(root); i-- > 0;) {
        u8 *c = ui_child(root, i); const char *id = c ? ui_id(c) : 0;
        if (id) for (k = 0; k < WINDOWS; k++) { name[8] = (char)('0' + k); if (same(id, name)) windows[k].ui = c; }
    }
}

static window *window_of(u8 *obj)                   /* the window around one of the game's panels, or 0 */
{
    u8 *ui, *below = 0; int i, k;
    if (!root || !obj) return 0;
    for (ui = *(u8 **)(obj + 8), i = 0; ui && ui != root && i < 40; ui = ui_parent(ui), i++) below = ui;
    if (ui == root && below) for (k = 0; k < WINDOWS; k++) if (windows[k].ui == below) return &windows[k];
    return 0;
}

/* ---- players. slot = player number - 1 */
static u32 handle_of(u8 *entity)
{
    u8 *id = entity ? *(u8 **)(entity + 0x10) : 0; u32 e;
    if (!id) return ~0u;
    e = *(u32 *)(id + 0x10);
    return ((e >> 15) - (*(u32 *)(id + 0x30) & 1)) << 15 | (e == ~0u ? 0x7fff : e & 0x7fff);
}

static u8 *hero(int slot)
{
    u8 *c = game_controller(slot), *pawn; u32 h;
    if (!c) return 0;
    h = *(u32 *)(c + mw_offsets.hero_pawn);
    if (h == ~0u || !(h & 0x7fff) || (h & 0x7fff) == 0x7fff) return 0;
    pawn = game_entity_by_index(game_entities, h & 0x7fff);
    return pawn && handle_of(pawn) == h ? pawn : 0;
}

/* ---- a window's camera: behind and above the player, like the game's own third-person camera */
static void sin_cos(float degrees, double *s, double *c)
{
    double q = degrees / 90.0, r, r2, a, b; int n = (int)(q < 0 ? q - 0.5 : q + 0.5);
    r = (degrees - n * 90.0) * 0.017453292519943295; r2 = r * r;
    a = r * (1 + r2 * (-1 / 6.0 + r2 * (1 / 120.0 + r2 * (-1 / 5040.0 + r2 / 362880.0))));
    b = 1 + r2 * (-0.5 + r2 * (1 / 24.0 + r2 * (-1 / 720.0 + r2 * (1 / 40320.0 - r2 / 3628800.0))));
    switch (n & 3) { case 0: *s = a; *c = b; break; case 1: *s = b; *c = -a; break; case 2: *s = -a; *c = -b; break; default: *s = -b; *c = a; }
}

static float half_turn(float degrees) { return degrees - 360 * (float)(int)(degrees / 360 + (degrees < 0 ? -0.5f : 0.5f)); }   /* -180 .. 180 */

/* The player's angles change with every game tick (64 a second), the picture more often. Two low-pass filters make the camera turn
   evenly, about 0.03 s behind. Their time follows the measured time between changes, so slow motion is smooth too. */
static const float *smooth(window *w, const float *a)
{
    double now = imp_Plat_FloatTime(), dt = now - w->last, k; int i;
    w->last = now;
    if (w->smoothed != w->wanted || dt > 0.5) {     /* somebody else, or nothing was drawn for a while: start at the real angles */
        w->smoothed = w->wanted; w->step = 1 / 64.0;
        for (i = 0; i < 2; i++) w->first[i] = w->second[i] = a[i];
    }
    if (a[0] != w->seen[0] || a[1] != w->seen[1]) {
        if (now - w->changed < 0.15) w->step += (now - w->changed - w->step) * 0.1;
        w->changed = now; w->seen[0] = a[0]; w->seen[1] = a[1];
    }
    k = dt / (0.75 * w->step + dt);
    for (i = 0; i < 2; i++) {
        w->first[i] = half_turn(w->first[i] + (float)(half_turn(a[i] - w->first[i]) * k));
        w->second[i] = half_turn(w->second[i] + (float)(half_turn(w->first[i] - w->second[i]) * k));
    }
    return w->second;
}

/* The main view ends at r_farz when that is set, as many optimized gameinfo.gi files do. The windows end there too: whatever lies
   behind it costs a lot of time and the main view doesn't show it either. */
static float view_distance(void)
{
    float set = game_r_farz ? *(float *)(game_r_farz + 0x58) : 0;
    return set > 2 ? set : 30000;                   /* the picture starts at 2 */
}

/* In a split screen all pictures follow one rule for their field of view, so that every player's shows equally much: a part with the shape
   of the screen shows what the whole screen would, a narrower one less at the sides but more above and below. (With the full height kept the
   hero stands at the edge of a half, with the full width kept he is tiny.) */
static float whole = 4 / 3.0f;                      /* how much the game widens the picture on the whole screen: 3/4 of its shape, or of r_aspectratio, which many gameinfo.gi files raise to see more */
static float widening(u32 part)                     /* width * 256 + height, in 1/240 of the screen */
{
    double half = sqrt((double)(part >> 8) / (part & 255));
    return (float)(whole * half * sqrt(half));      /* to the power of 3/4 */
}
static float field_of_view(window *w)
{
    float set = game_citadel_camera_hero_fov ? *(float *)(game_citadel_camera_hero_fov + 0x58) : 0;     /* not what the main view has at the moment: that player may look through a scope */
    return !w->part ? 90 : game_widen(set > 1 && set < 170 ? set : 90, widening(w->part));              /* a window of its own is small and shows its player from nearer */
}

/* ---- keys and mouse, from SDL, which reads them for the game; it lets go of all keys when the game loses the focus */
typedef u8 (*event_filter)(void *data, u8 *event);
static u16 (*sdl_modifiers)(void); static u32 (*sdl_mouse)(float *x, float *y); static const u8 *sdl_keys;
static void *(*sdl_focus)(void); static u8 (*sdl_relative)(void *window), (*sdl_typing)(void *window);
static void (*sdl_set_filter)(event_filter, void *data); static u8 (*sdl_get_filter)(event_filter *, void **data);

static void sdl(void)
{
    static u8 looked; void *dll; const u8 *(*keyboard)(int *);
    if (looked || !(dll = imp_GetModuleHandleA("SDL3.dll"))) return;
    looked = 1;
    sdl_modifiers = (u16 (*)(void))imp_GetProcAddress(dll, "SDL_GetModState");
    sdl_mouse = (u32 (*)(float *, float *))imp_GetProcAddress(dll, "SDL_GetRelativeMouseState");       /* since the last time it was asked; the game never asks */
    sdl_focus = (void *(*)(void))imp_GetProcAddress(dll, "SDL_GetKeyboardFocus"); sdl_relative = (u8 (*)(void *))imp_GetProcAddress(dll, "SDL_GetWindowRelativeMouseMode");
    sdl_typing = (u8 (*)(void *))imp_GetProcAddress(dll, "SDL_TextInputActive");
    keyboard = (const u8 *(*)(int *))imp_GetProcAddress(dll, "SDL_GetKeyboardState");
    if (keyboard) sdl_keys = keyboard(0);
    sdl_set_filter = (void (*)(event_filter, void *))imp_GetProcAddress(dll, "SDL_SetEventFilter");
    sdl_get_filter = (u8 (*)(event_filter *, void **))imp_GetProcAddress(dll, "SDL_GetEventFilter");
}
static int typing(void) { void *window; sdl(); return sdl_typing && sdl_focus && (window = sdl_focus()) != 0 && sdl_typing(window); }       /* into the console, for example */
static int ctrl_held(void) { sdl(); return sdl_modifiers && (sdl_modifiers() & 0xC0) != 0; }        /* left or right */

/* ---- free camera of a view: it stays where the last picture was taken from until keys and mouse move it. The main view has the game's own */
static float limit(float v, float low, float high) { return v < low ? low : v > high ? high : v; }

enum { A = 4, D = 7, S = 22, W = 26, SPACE = 44, CTRL = 224, SHIFT = 225, OTHER_CTRL = 228, OTHER_SHIFT = 229, RIGHT_BUTTON = 4 };       /* numbers of the keys in SDL */
enum { KEY_DOWN = 0x300, KEY_UP, MOUSE_MOVED = 0x400, BUTTON_DOWN, BUTTON_UP, WHEEL };                                              /* and of what happens */
static int steered;                                 /* 2: a view's camera is steered, 3: while the mouse belongs to the pointer (see fly), 0: none */
static float pace = 1;                              /* the mouse wheel makes the camera faster or slower */
enum { NEXT = 3 }; static int left;                 /* Space leaves it for the next player: the request of mw_next in build.py */
static event_filter former; static void *former_data; static u8 filtering;

/* The keys and the mouse that steer a view's camera are kept from the game: W A S D, Space and Ctrl would send the main view into the game's own free camera
   as well, and a click would show another player there. SDL asks here about everything that happens before it tells anybody, about the mouse in a thread of
   its own; what it knows itself about keys and mouse (sdl_keys, sdl_mouse) is up to date by then. */
static u8 keep_back(void *data, u8 *event)          /* 0: nobody hears of it */
{
    static u8 ours[256 + 32];                       /* the keys and mouse buttons that went down while a camera was steered: the game does not see them go up either */
    u32 type = *(u32 *)event, key = *(u32 *)(event + 24); u8 button = type == BUTTON_DOWN || type == BUTTON_UP, was;
    (void)data;
    if (type == WHEEL && steered == 2) { float y = *(float *)(event + 28); pace = limit(y > 0 ? pace * (1 + y / 4) : pace / (1 - y / 4), 0.1f, 8); }
    if ((type == WHEEL || type == MOUSE_MOVED) && steered == 2) return 0;
    if (button || (type == KEY_DOWN || type == KEY_UP) && (key == A || key == D || key == S || key == W || key == SPACE || key == CTRL || key == SHIFT || key == OTHER_CTRL || key == OTHER_SHIFT)) {
        if (button) key = 256 + (event[24] & 31);
        was = ours[key];
        if (type == KEY_UP || type == BUTTON_UP) ours[key] = 0;
        else if (button || !event[37]) was = ours[key] = button ? steered == 2 || steered == 3 && key == 256 + 3 : steered != 0;     /* the right one looks around beside a pointer; a held key that repeats itself stays whose it is */
        if (was) { if (key == SPACE && type == KEY_DOWN && !event[37]) left = 1; return 0; }
    }
    return !former || former(former_data, event);
}
static void guard(void)                             /* from the first steered camera on */
{
    if (filtering || !sdl_set_filter) return;
    filtering = 1;
    if (!sdl_get_filter || !sdl_get_filter(&former, &former_data)) former = 0;
    sdl_set_filter(keep_back, 0);
}

static float number(u8 *variable) { return *(float *)(variable + 0x58); }
/* flies like the game's own free camera: level with W A S D, up with Shift, down with Ctrl, as fast and turning as much as that one. The wheel is ours */
static void fly(window *w)
{
    static const float share[4] = {1, 1, 0.7071f, 0.5774f};                     /* no faster in two directions at once */
    static int looked; void *focus;
    double now, sy, cy; float x = 0, y = 0, time, turn, speed, want[3]; u32 buttons; int i, looks, ahead, aside, up;
    sdl();
    if (w->free < 2 || !sdl_keys || !sdl_mouse) { for (i = 0; i < 3; i++) w->speed[i] = 0; return; }
    now = imp_Plat_FloatTime(); time = (float)(now - w->flown); w->flown = now;
    buttons = sdl_mouse(&x, &y);
    /* what a pointer did is no looking around: one that has just appeared, or that passes by while another program has the keys */
    i = looked; looked = looks = sdl_focus && sdl_relative && (focus = sdl_focus()) != 0 && sdl_relative(focus);
    if (time > 0.25f) return;                       /* begins only now: what the mouse did before does not count */
    if (w->free == 2 ? looks && i : buttons & RIGHT_BUTTON) {
        turn = number(game_sensitivity) * number(game_m_yaw) * number(game_zoom_sensitivity_ratio) * number(game_citadel_camera_hero_fov) / 75 * 2;       /* degrees, measured in the game */
        if (game_mouse_inverty[0x58] != game_citadel_camera_pitch_inverted[0x58]) y = -y;
        w->angles[0] = limit(w->angles[0] + y * turn, -89, 89); w->angles[1] = half_turn(w->angles[1] - x * turn);
    }
    ahead = sdl_keys[W] - sdl_keys[S]; aside = sdl_keys[D] - sdl_keys[A]; up = (sdl_keys[SHIFT] | sdl_keys[OTHER_SHIFT]) - (sdl_keys[CTRL] | sdl_keys[OTHER_CTRL]);
    speed = pace * number(game_citadel_observer_roaming_speed) * share[(ahead != 0) + (aside != 0) + (up != 0)];
    sin_cos(w->angles[1], &sy, &cy);
    want[0] = speed * (float)(ahead * cy + aside * sy);
    want[1] = speed * (float)(ahead * sy - aside * cy);
    want[2] = speed * up;
    for (i = 0; i < 3; i++) {
        w->speed[i] += (want[i] - w->speed[i]) * time / (time + 0.12f);         /* starts and stops softly, at every frame rate alike */
        w->camera_at[i] = limit(w->camera_at[i] + w->speed[i] * time, -16000, 16000);
    }
}

static void is_drawn(window *w) { if (w->shown != drawn) w->times++; w->shown = drawn; }
u8 mw_camera(u8 *panel, float *origin, float *angles, float *znear, float *zfar, float *fov)
{
    window *w = window_of(panel); u8 *pawn, *node; const float *o, *a; double sp, cp, sy, cy; int i;
    if (!w) return game_camera(panel, origin, angles, znear, zfar, fov);
    if (w->free) {
        fly(w);
        for (i = 0; i < 3; i++) { origin[i] = w->player_at[i] = w->camera_at[i]; angles[i] = w->angles[i]; }
        *znear = 2; *zfar = view_distance(); *fov = field_of_view(w);
        is_drawn(w); w->smoothed = 0;
        return 1;
    }
    pawn = hero(w->wanted - 1); node = pawn ? *(u8 **)(pawn + mw_offsets.scene_node) : 0;
    if (!node) return 0;                            /* draws nothing */
    o = (float *)(node + mw_offsets.origin); a = (float *)(pawn + mw_offsets.camera_angles);
    if (a[0] == 0 && a[1] == 0 && a[2] == 0) a = (float *)(pawn + mw_offsets.eye_angles);     /* not sent (yet) */
    a = smooth(w, a);
    sin_cos(a[0], &sp, &cp); sin_cos(a[1], &sy, &cy);
    origin[0] = (float)(o[0] - 135 * cp * cy + 34 * sy);
    origin[1] = (float)(o[1] - 135 * cp * sy - 34 * cy);
    origin[2] = (float)(o[2] + 135 * sp + 86 - 31 * *(float *)(pawn + mw_offsets.crouch));
    angles[0] = a[0]; angles[1] = a[1]; angles[2] = 0;
    *znear = 2; *zfar = view_distance(); *fov = field_of_view(w);
    for (i = 0; i < 3; i++) { w->camera_at[i] = origin[i]; w->angles[i] = angles[i]; w->player_at[i] = o[i] + (i == 2 ? 36 : 0); }
    is_drawn(w);
    return 1;
}

/* What there is to draw in a window. The game makes the view of a monitor without visibility data and then draws everything up to
   zfar, also what is behind walls. So ask the map, as the game does for the main view: what can be seen from the camera, together with
   what can be seen from the player, because the camera may be inside a wall or behind it. */
visibility *mw_visible(const float *at, u8 *world)                    /* at: camera of the monitor that is about to be drawn */
{
    window *w = 0; u8 *map; int camera, player, i;
    for (i = 0; i < WINDOWS && !w; i++)
        if ((windows[i].wanted || windows[i].free) && at[0] == windows[i].camera_at[0] && at[1] == windows[i].camera_at[1] && at[2] == windows[i].camera_at[2]) w = &windows[i];
    if (!world || !w) return 0;                     /* another monitor of the game */
    map = *(u8 **)(world + 0x30);
    if (!map) return 0;
    camera = CALL(int (*)(u8 *, const float *), map, 0x40)(map, w->camera_at);
    player = CALL(int (*)(u8 *, const float *), map, 0x40)(map, w->player_at);
    if (camera < 0 || player < 0) return 0;         /* never seen: outside of the map the answer is 0, for the game's own view too */
    CALL(void (*)(u8 *, int, visibility *), map, 0x80)(map, camera, &w->from[0]);
    if (player != camera) {
        CALL(void (*)(u8 *, int, visibility *), map, 0x80)(map, player, &w->from[1]);
        for (i = 0; i < 64; i++) w->from[0].seen[i] |= w->from[1].seen[i];
    }
    return &w->from[0];
}

/* ---- split screen: the main picture fills only the top left part of the screen (anywhere else the game draws it wrongly). The game asks one
   function where the picture goes, one for the field of view that fits its shape, and one for the matrices that tell where on the screen a
   point of the world is; health bars, names and pings go by the third of those. */
static u32 pane;                                    /* attribute mw_pane: width * 256 + height, in 1/240 of the screen; 0 = the whole screen */
/* the game's description of the main view, from x on. scaled: what is drawn before the upscaling */
typedef struct { int x, scaled_y, y, scaled_width, width, scaled_height, height, other[22]; float fov; int more[14]; float aspect; } picture;
static picture *main_picture;
static float screen_shape;                         /* of the whole screen, also in split screen */
static float larger = 1;                           /* the main picture is drawn this much larger than the game thinks (mw_widen) */
void mw_viewport(int screen, int *x, int *y, int *width, int *height, int *a, int *b)
{
    game_viewport(screen, x, y, width, height, a, b);
    main_picture = (picture *)x; drawn++;
    if (!pane || *height <= 0) return;
    screen_shape = (float)*width / *height;
    *width = *width * (int)(pane >> 8) / 240; *height = *height * (int)(pane & 255) / 240;
}
float mw_widen(float fov, float ratio)
{
    picture *p = main_picture;
    whole = ratio;
    if (pane && p && p->width > 0 && p->height > 0) {
        float shape = (float)p->width / p->height;
        if (fabs(ratio - shape * 0.75f) < 0.001f) whole = screen_shape * 0.75f;                 /* no r_aspectratio: the game went by the size it got, which is that of the part */
        p->aspect = shape;
        ratio = widening(pane);
        if (game_r_citadel_upscaling && *(int *)(game_r_citadel_upscaling + 0x58) == 1 && p->scaled_width > 0) {       /* FSR 1 would stretch the picture over the whole width */
            larger = (float)p->width / p->scaled_width;
            p->scaled_width = p->width; p->scaled_height = p->height;
        } else larger = 1;
    }
    return game_widen(fov, ratio);
}
void mw_matrices(void *engine, void *view, float *to_view, float *to_projection, float *to_screen, float *to_pixels)
{
    float w = (pane >> 8) / 240.0f, h = (pane & 255) / 240.0f; int i;
    game_matrices(engine, view, to_view, to_projection, to_screen, to_pixels);
    if (!pane) return;
    for (i = 0; i < 4; i++) {                       /* four rows; the first two give x and y from -1 to 1 (y upwards) times the last one */
        to_screen[i] = w * to_screen[i] + (w - 1) * to_screen[12 + i];
        to_screen[4 + i] = h * to_screen[4 + i] + (1 - h) * to_screen[12 + i];
    }
}
/* What stands behind something else the graphics card leaves out of the main picture. It finds that out in a small copy of the depth picture, and
   that copy is always of the whole screen. The game gives it the size to look things up with; for a picture in a part of the screen it has to be
   the size of that part, or the wrong place is looked up and floors and houses are missing. (The game does the same for its mat_viewportscale,
   which mw_widen takes back for FSR 1.) */
void mw_lookup(void *values, u32 name, float *size)
{
    if (pane) { size[0] = size[0] * larger * (pane >> 8) / 240; size[1] = size[1] * larger * (pane & 255) / 240; }
    game_lookup(values, name, size);
}

/* ---- HUD copies: run their per-frame callbacks and game events as if the window's player were the one being watched */
typedef struct { u8 *pawn; u32 thread; } saved;             /* (a panel outside of the windows, updated in the middle of one of theirs, is about the main view: no override) */
static saved override_on(u8 *pawn)                  /* 0: none, the game's own answer */
{
    saved s; s.pawn = mw_override_pawn; s.thread = mw_override_thread;
    mw_override_pawn = pawn; mw_override_thread = pawn ? (u32)__readgsdword(0x48) : 0;
    return s;
}
static void override_off(saved s)                   /* the game does all of this on one thread; should two ever meet, nothing stays behind */
{
    mw_override_thread = s.thread == (u32)__readgsdword(0x48) ? s.thread : 0; mw_override_pawn = s.pawn;
}

u64 mw_tick(u8 *helper)                             /* helper: +8 panel, +10h callback */
{
    u8 *obj = *(u8 **)(helper + 8), *pawn; u64 (*callback)(u8 *) = *(u64 (**)(u8 *))(helper + 0x10); u64 r; saved s; window *w = window_of(obj);
    if (!w && !mw_override_thread) return callback(obj);
    pawn = w ? hero(w->wanted - 1) : 0;
    if (w && !pawn) return 0;
    s = override_on(pawn); r = callback(obj); override_off(s);
    return r;
}

u64 mw_event(u8 *helper, void *event)
{
    u64 r; saved s; u8 *pawn; window *w = window_of(*(u8 **)(helper + 8));
    if (!w && !mw_override_thread) return game_event(helper, event);
    pawn = w ? hero(w->wanted - 1) : 0;
    if (w && !pawn) return 0;
    s = override_on(pawn); r = game_event(helper, event); override_off(s);
    return r;
}

/* Crosshair, stamina, effects and many more are updated once for every picture by a callback of their own for one event of the user interface.
   The patcher puts this in front of all of these callbacks. */
u64 mw_picture(u8 *panel, void *unused, void *unused_too, u64 (*callback)(u8 *))
{
    u64 r; saved s; u8 *pawn; window *w = window_of(panel);
    (void)unused; (void)unused_too;
    if (!w && !mw_override_thread) return callback(panel);
    pawn = w ? hero(w->wanted - 1) : 0;
    if (w && !pawn) return 0;
    s = override_on(pawn); r = callback(panel); override_off(s);
    return r;
}

/* The slanted health bar asks for the watched player before it puts its parts in place, and leaves it when there is none (free camera).
   Without this the window has no bar until the health of a player in the main view changes. */
void mw_place(u8 *bar, float width, float height)
{
    saved s; u8 *pawn; window *w = window_of(bar);
    if (!w && !mw_override_thread) { game_place(bar, width, height); return; }
    pawn = w ? hero(w->wanted - 1) : 0;
    if (w && !pawn) { game_place_plain(bar, width, height); return; }
    s = override_on(pawn); game_place(bar, width, height); override_off(s);
}

/* "Another player is being watched" is about the main view: the numbers beside the health bar of the window and its souls stay */
void mw_health_clear(u8 *panel, void *event) { if (!window_of(panel)) game_health_clear(panel, event); }
void mw_souls_target(u8 *panel, void *event) { if (!window_of(panel)) game_souls_target(panel, event); }

/* Some messages of the server reach a panel directly: "damage" and "new hero" the health panel, "new hero" the souls panel, "effect
   begins" the text in the middle and the list at the left. The panel asks there whether the message is about the watched player. Without this the window shows the damage numbers of the player in the main view. */
static u64 deliver(u64 (*handler)(u8 *, void *), u8 *obj, void *message)
{
    u64 r; saved s; u8 *pawn; window *w = window_of(obj);
    if (!w && !mw_override_thread) return handler(obj, message);
    pawn = w ? hero(w->wanted - 1) : 0;
    if (w && !pawn) return 0;
    s = override_on(pawn); r = handler(obj, message); override_off(s);
    return r;
}
u64 mw_message0(u8 *obj, void *message) { return deliver(game_message0, obj, message); }
u64 mw_message1(u8 *obj, void *message) { return deliver(game_message1, obj, message); }
u64 mw_message2(u8 *obj, void *message) { return deliver(game_message2, obj, message); }
u64 mw_message3(u8 *obj, void *message) { return deliver(game_message3, obj, message); }
u64 mw_message4(u8 *obj, void *message) { return deliver(game_message4, obj, message); }

/* the souls panel counts up to its numbers over time, except when the watched player changes: then it asks the event for the entity
   under "target" and shows that player's numbers at once. This is such an event. */
typedef struct { void **table; u32 target; } target_event;
static u32 *event_target(target_event *e, u32 *out, const void *key, u32 none) { (void)key; (void)none; *out = e->target; return out; }

static void souls_now(u8 *obj, int slot)
{
    void *table[13]; target_event e;
    table[12] = (void *)event_target;
    e.table = table; e.target = handle_of(hero(slot));
    game_souls_target(obj, &e);
}

/* Ability, item, souls and status effect panels keep a player at +20h (none = the player in the main view); set it wherever it is not ours. */
static void bind(window *w, u8 *ui, u32 player, int depth)
{
    u8 *obj = ui_object(ui); int i, n, slot = w->wanted - 1;
    if (obj) {
        u8 *vt = *(u8 **)obj;
        if (vt == vt_health) {
            if (w->numbers_of != w->wanted) { w->numbers_of = w->wanted; game_health_clear(obj, 0); }
            game_health_labels(obj);                        /* the game refreshes these numbers for its own copy only */
        } else if (vt == vt_crosshair) {
            if (w->crosshair_of != w->wanted) { w->crosshair_of = w->wanted; game_crosshair_renew(obj, 0); }
        } else if (vt == vt_abilities || vt == vt_passives || vt == vt_icon || vt == vt_actives || vt == vt_active_icon ||
                 vt == vt_items || vt == vt_item_icon || vt == vt_souls || vt == vt_status) {
            if (*(u32 *)(obj + 0x20) != player) {
                CALL(void (*)(u8 *, int), obj, 0x2a8)(obj, slot);
                if (vt == vt_abilities || vt == vt_passives) obj[0xb8] = 1;     /* look the icons up again */
                if (vt == vt_souls) souls_now(obj, slot);
            }
        } else if (vt == vt_level && (*(int *)(obj + mw_offsets.level_slot) != slot || !(frame & 31))) {
            *(int *)(obj + mw_offsets.level_slot) = slot;
            CALL(void (*)(u8 *), obj, 0x1c8)(obj);          /* update; also now and then: no event comes for a jump in a replay or a new match */
        }
    }
    if (depth < 16) for (i = 0, n = ui_count(ui); i < n; i++) { u8 *c = ui_child(ui, i); if (c) bind(w, c, player, depth + 1); }
}

/* ---- what the script needs to know */
static u16 s_want, s_request, s_blocked, s_main, s_players, s_dead, s_team, s_cursor, s_ctrl, s_slot, s_save, s_saved, s_pane, s_part, s_time,
    s_free, s_goto, s_eye, s_sound, s_docked, s_order, s_order_n, s_order_done, s_order_refused, s_state, s_states, s_view;

static void publish_cards(u8 *ui, int depth)        /* top-bar cards get attribute mw_slot = their player number */
{
    u8 *obj = ui_object(ui); int i, n;
    if (obj && *(u8 **)obj == vt_card) { ui_set(ui, s_slot, *(int *)(obj + mw_offsets.card_slot) + 1); return; }
    if (depth < 8) for (i = 0, n = ui_count(ui); i < n; i++) { u8 *c = ui_child(ui, i); if (c) publish_cards(c, depth + 1); }
}

static void symbols(void)
{
    if (s_want) return;
    s_want = ui_symbol("mw_want"); s_request = ui_symbol("mw_request"); s_blocked = ui_symbol("mw_blocked"); s_main = ui_symbol("mw_main"); s_players = ui_symbol("mw_players");
    s_view = ui_symbol("mw_view"); s_dead = ui_symbol("mw_dead"); s_team = ui_symbol("mw_team"); s_cursor = ui_symbol("mw_cursor"); s_ctrl = ui_symbol("mw_ctrl"); s_slot = ui_symbol("mw_slot"); s_save = ui_symbol("mw_save"); s_saved = ui_symbol("mw_saved");
    s_pane = ui_symbol("mw_pane"); s_part = ui_symbol("mw_part"); s_time = ui_symbol("mw_time");
    s_free = ui_symbol("mw_free"); s_goto = ui_symbol("mw_goto"); s_eye = ui_symbol("mw_eye"); s_sound = ui_symbol("mw_sound"); s_docked = ui_symbol("mw_docked");
    s_order = ui_symbol("mw_order"); s_order_n = ui_symbol("mw_order_n"); s_order_done = ui_symbol("mw_order_done"); s_order_refused = ui_symbol("mw_order_refused");
    s_state = ui_symbol("mw_state"); s_states = ui_symbol("mw_states");
}

/* "spec_track -N" in the console or on a key is request N to the script (numbers: multiwatch.js). Negative on purpose: with a
   positive number the game turns the free-roaming spectator camera towards that entity. */
static void request(void)
{
    int *value = game_spec_track ? (int *)(game_spec_track + 0x58) : 0;
    if (ui_get(root, s_request, 0)) return;
    if (value && *value < -1) { ui_set(root, s_request, -*value); *value = -1; }
    else if (left) { left = 0; ui_set(root, s_request, NEXT); }
}

static void measure(void)                           /* attribute mw_time, of the main picture and of every window: how long a picture takes, in microseconds, over the last half second */
{
    static double since; static u32 first; double now = imp_Plat_FloatTime(); window *w;
    if (now - since < 0.5) return;
    if (now - since < 5 && drawn != first) ui_set(root, s_time, (int)((now - since) * 1000000 / (drawn - first)));     /* longer: the game was busy with something else */
    for (w = windows; w < windows + WINDOWS; w++) {
        if (w->ui && now - since < 5) ui_set(w->ui, s_time, w->times != w->first_time ? (int)((now - since) * 1000000 / (w->times - w->first_time)) : 0);
        w->first_time = w->times;
    }
    since = now; first = drawn;                     /* not the HUD's own frames: the game brings the HUD up to date only for every second picture */
}

static void publish(u8 *hud)
{
    u8 *main = game_viewed_pawn(1), *bar; int s, main_player = 0, players = 0;
    for (s = 0; s < 30; s++) { u8 *p = hero(s); if (p) { players |= 1 << s; if (p == main) main_player = s + 1; } }
    ui_set(root, s_blocked, blocked);
    ui_set(root, s_main, main_player);
    ui_set(root, s_players, players);
    ui_set(root, s_cursor, game_cursor());
    ui_set(root, s_ctrl, ctrl_held());
    if (frame % 32 == 1 && (bar = ui_find(*(u8 **)(hud + 8), "TopBar")) != 0) publish_cards(bar, 0);
}

/* ---- windows and options: the script writes a line of text into attribute mw_save, it comes back as mw_saved the next time */
static char stored[16384]; static u8 loaded;

static void *settings_file(int write)
{
    static u16 path[600]; const char *tail = "cfg\\multiwatch_window.txt"; u32 n = imp_GetModuleFileNameW(game_image, path, 500); int cut = 0;
    if (!n || n >= 500) return (void *)-1;
    while (n && cut < 3) if (path[--n] == '\\') cut++;       /* ...\citadel\bin\win64\client.dll -> ...\citadel\ */
    if (cut < 3) return (void *)-1;
    for (n++; *tail; ) path[n++] = (u16)*tail++;
    path[n] = 0;
    return imp_CreateFileW(path, write ? 0x40000000 : 0x80000000, 1, 0, write ? 2 : 3, 0x80, 0);
}

static void settings(u8 *was_root)
{
    void *f; u32 n = 0; const char *t; int i;
    if (!loaded) {
        loaded = 1;
        f = settings_file(0);
        if (f != (void *)-1) { if (!imp_ReadFile(f, stored, sizeof stored - 1, &n, 0)) n = 0; stored[n] = 0; imp_CloseHandle(f); }
    }
    if (root != was_root) { ui_set_text(root, s_saved, stored[0] ? stored : "-"); return; }     /* new window: hand it over */
    if (frame % 32) return;
    t = ui_get_text(root, s_save);
    if (!t || !*t || same(t, stored)) return;
    for (i = 0; t[i] && i < (int)sizeof stored - 1; i++) stored[i] = t[i];
    stored[i] = 0;
    f = settings_file(1);
    if (f != (void *)-1) { imp_WriteFile(f, stored, i, &n, 0); imp_CloseHandle(f); }
}

/* ---- where the cameras are, as text for the script: "x y z pitch yaw", each with at most two decimals */
static char *write_number(char *to, float value)
{
    int all = fabs(value) < 1000000 ? (int)(value * 100 + (value < 0 ? -0.5f : 0.5f)) : 0, n = all < 0 ? -all : all, i = 0; char digits[12];
    do { digits[i++] = (char)('0' + n % 10); n /= 10; } while (n || i < 3);
    if (all < 0) *to++ = '-';
    while (i > 2) *to++ = digits[--i];
    if (digits[0] != '0' || digits[1] != '0') { *to++ = '.'; *to++ = digits[1]; if (digits[0] != '0') *to++ = digits[0]; }
    return to;
}
static int read_numbers(const char *t, float *to, int count)        /* 1 when there are as many */
{
    int i;
    for (i = 0; i < count; i++) {
        double v = 0, unit = 1; int digits = 0, minus;
        while (*t == ' ') t++;
        minus = *t == '-'; t += minus;
        for (; *t >= '0' && *t <= '9'; t++) { v = v * 10 + (*t - '0'); if (++digits > 6) return 0; }
        if (*t == '.') for (t++; *t >= '0' && *t <= '9'; t++) v += (*t - '0') * (unit /= 10);
        if (!digits || *t && *t != ' ') return 0;
        to[i] = (float)(minus ? -v : v);
    }
    return 1;
}
static void tell_eye(u8 *ui, const float *at, const float *angles)
{
    char text[80], *to = text; int i;
    for (i = 0; i < 5; i++) { if (i) *to++ = ' '; to = write_number(to, i < 3 ? at[i] : angles[i - 3]); }
    *to = 0;
    if (!same(ui_get_text(ui, s_eye), text)) ui_set_text(ui, s_eye, text);
}
static void eyes(int k)
{
    window *w = &windows[k]; const char *where; float to[5]; int i;
    if (!k) { tell_eye(w->ui, game_view_origin(0), game_view_angles(0)); return; }
    where = ui_get_text(w->ui, s_goto);
    if (where && *where) {
        if (read_numbers(where, to, 5)) {
            for (i = 0; i < 3; i++) { w->camera_at[i] = limit(to[i], -16000, 16000); w->speed[i] = 0; }
            w->angles[0] = limit(to[3], -89, 89); w->angles[1] = half_turn(to[4]); w->angles[2] = 0; w->shown = drawn;
        }
        ui_set_text(w->ui, s_goto, "");
    }
    if (w->free && !w->shown)                       /* free from the start: begin with what the main view shows */
        for (i = 0; i < 3; i++) { w->camera_at[i] = game_view_origin(0)[i]; w->angles[i] = i < 2 ? game_view_angles(0)[i] : 0; }
    if (w->free || w->wanted) tell_eye(w->ui, w->camera_at, w->angles);
}

/* ---- sound: the engine asks once per picture where the ears are */
static int heard;                                   /* attribute mw_sound: number of the window whose place it is; 0 = the main view, as the game does it */
enum { WHOSE = 6 };                                 /* after place and angles: number of the entity whose ears they are, -1 = nobody's. Its own sounds are louder and not in space */

static window *heard_window(void)                   /* 0 = the main view, also when the window is not on the screen (any more) */
{
    window *w = &windows[heard];
    return heard && w->shown && drawn - w->shown <= 8 ? w : 0;
}

void mw_listener(void *client, float *ears, int screen)
{
    window *w = screen ? 0 : heard_window(); u8 *pawn; int i;
    game_listener(client, ears, screen);
    if (!w) return;
    for (i = 0; i < 3; i++) { ears[i] = w->camera_at[i]; ears[3 + i] = w->angles[i]; }
    pawn = w->free ? 0 : hero(w->wanted - 1);
    ((int *)ears)[WHOSE] = pawn ? (int)(handle_of(pawn) & 0x7fff) : -1;
}

/* Sounds without a place, such as those of hits given and taken: the game makes them for the watched player only, asked for here */
u8 *mw_hits(u8 flag)
{
    window *w = heard_window();
    return !w ? game_viewed_pawn(flag) : w->free ? 0 : hero(w->wanted - 1);
}

/* "Item purchased": the game makes this notice for the watched player only and puts it at the edge of the whole screen. Here every view
   asks for its own player, and each new notice gets the attribute mw_view = number of its view + 1; the script puts it there. Only the
   view that is heard makes the sound. */
static int silent;

static void name_notices(int view)
{
    u8 *all = ui_find(ui_parent(root), "ToastManager"); int i, n;
    for (i = 0, n = all ? ui_count(all) : 0; i < n; i++) { u8 *c = ui_child(all, i); if (c && ui_get(c, s_view, 0) == 0) ui_set(c, s_view, view + 1); }
}

void mw_toast(u8 *panel, u32 *item, u8 sold, u8 loud) { game_toast(panel, item, sold, silent ? 0 : loud); }

/* A dead player buys as "nobody", and the game takes every dead player for that one. What they own tells who it was: the item is there, or gone
   when it was sold, together with the message, but not in the last picture. So this keeps what every player owned in the last picture */
#define ITEMS 64
static u32 owned[30 * ITEMS];
static __declspec(noinline) u32 *owned_by(int slot) { return owned + slot * ITEMS; }

static void owns(u8 *pawn, u32 *items)
{
    u8 *list = pawn + mw_offsets.abilities + mw_offsets.list; int i, n = *(int *)list; u32 *h = *(u32 **)(list + 8);
    if (n < 0 || n > ITEMS || !h) n = 0;
    for (i = 0; i < ITEMS; i++) {
        u8 *e = i < n && h[i] != ~0u ? game_entity_by_index(game_entities, h[i] & 0x7fff) : 0;
        items[i] = e && handle_of(e) == h[i] ? *(u32 *)(e + mw_offsets.kind) : 0;
    }
}

static void remember_items(void)
{
    int s;
    for (s = 0; s < 30; s++) { u8 *p = hero(s); if (p) owns(p, owned_by(s)); else __stosb((u8 *)owned_by(s), 0, ITEMS * 4); }
}

static int amount(const u32 *items, u32 item) { int i, n = 0; for (i = 0; i < ITEMS; i++) n += items[i] == item; return n; }

static u8 *dead_buyer(u32 item, int sold)
{
    static u32 now[ITEMS]; int s;
    for (s = 0; s < 30; s++) {
        u8 *p = hero(s); int more;
        if (!p || !p[mw_offsets.life_state]) continue;
        owns(p, now); more = amount(now, item) - amount(owned_by(s), item);
        if (sold ? more < 0 : more > 0) { owns(p, owned_by(s)); return p; }     /* the next message is about somebody else */
    }
    return 0;
}

u64 mw_bought(u8 *panel, void *message)
{
    window *w, *ears = heard_window(); u64 r = 0; int i, dead; u8 *buyer = 0;
    if (!root) return game_bought(panel, message);
    dead = *(int *)((u8 *)message + 0x50) == -1;
    if (dead) buyer = dead_buyer(*(u32 *)((u8 *)message + 0x48), ((u8 *)message)[0x4c]);
    silent = ears != 0;
    if (!dead || (buyer && buyer == game_viewed_pawn(1))) { r = game_bought(panel, message); name_notices(0); }
    for (i = 1; i < WINDOWS; i++) {
        u8 *pawn; saved s;
        w = &windows[i];
        if (w->free || !w->shown || drawn - w->shown > 8 || (pawn = hero(w->wanted - 1)) == 0 || (dead && pawn != buyer)) continue;
        silent = ears != w; s = override_on(pawn); game_bought(panel, message); override_off(s); name_notices(i);
    }
    silent = 0;
    return r;
}

/* ---- dock.py, buttons outside the game: both use the same piece of memory. It puts one order at a time there, the script carries it out
   (attributes mw_order...) and describes what is on the screen (mw_state...). Numbers of orders: orders = the newest one, taken = it is dealt with,
   claimed = the script gets it now, refused = it was not carried out, given_up = the dock does not wait for it any longer, so it must not happen any more */
typedef struct { u32 magic, beat, orders, taken, states, length, port, network, claimed, refused, given_up; u8 unused[20]; char order[4032], state[28672]; } dock_memory;
static volatile dock_memory *dock;

static void open_dock(void)
{
    static u8 tried; void *kernel, *memory; void *(*create)(void *, void *, u32, u32, u32, const u16 *), *(*map)(void *, u32, u32, u32, u64);
    if (tried) return;
    tried = 1;
    if (!(kernel = imp_GetModuleHandleA("kernel32.dll"))) return;
    create = (void *(*)(void *, void *, u32, u32, u32, const u16 *))imp_GetProcAddress(kernel, "CreateFileMappingW");
    map = (void *(*)(void *, u32, u32, u32, u64))imp_GetProcAddress(kernel, "MapViewOfFile");
    if (!create || !map || !(memory = create((void *)-1, 0, 4, 0, sizeof(dock_memory), L"Local\\DeadlockMultiwatch"))) return;      /* 4: to be read and written */
    if ((dock = map(memory, 6, 0, 0, sizeof(dock_memory))) != 0) dock->magic = 0x3144574D;
}
static void talk(int is_new)                        /* is_new: the script has just started */
{
    static int told; const char *t; char order[256]; u32 n; int i;       /* the longest one is a name of a team with 24 letters, 4 bytes each */
    open_dock();
    if (!dock) return;
    dock->beat++;
    ui_set(root, s_docked, dock->port ? (int)(dock->port & 0xffff) + (dock->network ? 0x10000 : 0) : 0);
    if (is_new) told = 0;
    i = ui_get(root, s_states, 0);
    if (i != told && (t = ui_get_text(root, s_state)) != 0) {       /* before the answer to an order: it has the reason for a refusal */
        told = i;
        for (n = 0; t[n]; n++) ;
        if (n <= sizeof dock->state) {
            dock->states++;                         /* odd: is being written */
            __movsb((u8 *)dock->state, (const u8 *)t, n);
            dock->length = n; dock->states++;
        }
    }
    n = dock->orders;
    if (n != dock->taken) {
        int done = ui_get(root, s_order_done, 0) == (int)n, no = done ? ui_get(root, s_order_refused, 0) == (int)n : is_new;       /* one from before is out of date */
        if (!done && !no && ui_get(root, s_order_n, 0) != (int)n) {
            _InterlockedExchange((volatile long *)&dock->claimed, (long)n);     /* first say so, then look. The dock does it the other way round, so one of the two notices */
            no = dock->given_up == n;
            if (!no) {
                for (i = 0; i < (int)sizeof order - 1; i++) { char c = dock->order[i]; if (!(c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == ' ')) break; order[i] = c; }
                order[i] = 0;
                ui_set_text(root, s_order, order); ui_set(root, s_order_n, (int)n);
            }
        }
        if (no) dock->refused = n;
        if (done || no) dock->taken = n;
    }
}

/* teams: 0 = none yet, 1 = spectator, 2 and 3 = the two playing teams */
static u8 spectating(void)
{
    u8 *me = game_local_controller(0);
    return me && me[mw_offsets.team] == 1;
}

/* ---- The DLL's entry point: only here to give the keyboard back when the game lets go of this code. */
int mw_entry(void *module, u32 reason, void *reserved)
{
    if (!reason && !reserved && filtering && imp_GetModuleHandleA("SDL3.dll")) {                /* this code goes, SDL stays */
        event_filter now = keep_back; void *its;
        if (sdl_get_filter && !sdl_get_filter(&now, &its)) now = 0;
        if (now == keep_back) sdl_set_filter(former, former_data);                              /* else somebody else's came after ours */
    }
    return game_entry(module, reason, reserved);
}

/* ---- once per frame, in place of the game's call to its HUD update */
void mw_frame(u8 *hud)
{
    static u8 *was_root; int k, now = 0, open = 0;
    blocked = !spectating();
    find_windows(hud);
    game_hud_update(hud);
    find_windows(hud);
    if (!root) { was_root = 0; pane = 0; heard = steered = left = 0; for (k = 0; k < WINDOWS; k++) windows[k].wanted = windows[k].free = 0; return; }
    frame++;
    symbols();
    pane = blocked ? 0 : (u32)ui_get(root, s_pane, 0);
    publish(hud);
    remember_items();
    measure();
    request();
    settings(was_root); talk(root != was_root); was_root = root;
    heard = blocked ? 0 : ui_get(root, s_sound, 0);
    if (heard < 0 || heard >= WINDOWS) heard = 0;
    for (k = 0; k < WINDOWS; k++) {
        window *w = &windows[k]; u8 *pawn; saved s;
        w->wanted = blocked || !w->ui ? 0 : ui_get(w->ui, s_want, 0);
        w->part = w->ui ? ui_get(w->ui, s_part, 0) : 0;
        w->free = blocked || !w->ui || !k ? 0 : ui_get(w->ui, s_free, 0);
        if (w->free > 1 && typing()) w->free = 1;
        if (w->free > 1) now = w->free;
        if (k && (w->wanted || w->free)) open = 1;
        if (w->ui && !blocked) eyes(k);
        pawn = hero(w->wanted - 1);
        if (w->ui) { ui_set(w->ui, s_dead, pawn && pawn[mw_offsets.life_state] != 0); ui_set(w->ui, s_team, pawn ? pawn[mw_offsets.team] : 0); }
        if (pawn) { s = override_on(pawn); bind(w, w->ui, handle_of(game_controller(w->wanted - 1)), 0); override_off(s); }
        else w->numbers_of = 0;
    }
    steered = now;
    if (now) { sdl(); guard(); }
    /* killed, black, in a hotel, blinded, in darkness: they are about the player in the main view, but would lie over the other views too. Not the 6th, the start of a match */
    if (open) for (k = 0; k < 5; k++) *(int *)(game_effects + 0x20 + k * 0x28) = 0;
}
