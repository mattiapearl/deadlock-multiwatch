/* multiwatch.c - the code multiwatch adds to client.dll (patcher.py links the compiled object into the DLL).

   In the HUD, the panel with id "MwRoot" is the inset window. Inside it the layout and script put a CitadelMonitorPanel (the
   second view) and second copies of the game's own HUD panels (abilities, items, health, souls). This code
     - points the second view's camera at the inset player (mw_camera),
     - makes the HUD copies inside the window show that player instead of the player in the main view (mw_tick, mw_event, bind),
     - tells the script who can be shown, and about the mouse pointer and Ctrl, through attributes on MwRoot and on the top-bar
       cards (publish),
     - passes console requests on to the script (request),
     - keeps the choices for window, HUD and keys in citadel/cfg/multiwatch_window.txt (settings).
   The script decides who is shown: attribute mw_want on MwRoot = player number (as in spec_player), 0 = nobody.
   It is for watching (replays, spectator slots). While this game's own player is on a playing team everything here stays off.
   No C runtime, no static pointers: every address below is filled in by patcher.py. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32; typedef unsigned long long u64;
unsigned long __readgsdword(unsigned long);
#pragma intrinsic(__readgsdword)

/* in the game (addresses resolved by patcher.py) */
extern u8 *game_entities, *game_spec_track, *game_r_farz, *game_ui;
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
extern void game_health_clear(u8 *panel, void *event);           /* health panel: forget the damage and healing numbers beside the bar */
extern u8 *game_viewed_pawn(u8 flag);
extern u8 *game_local_controller(int screen);
extern u8 game_cursor(void);                        /* is the mouse pointer shown while watching? */
extern u8 game_image[];                             /* the DLL itself (its first byte) */
extern u8 vt_health[], vt_abilities[], vt_passives[], vt_icon[], vt_actives[], vt_active_icon[], vt_items[], vt_item_icon[], vt_souls[], vt_level[], vt_card[];
extern void *(*imp_CreateFileW)(const u16 *, u32, u32, void *, u32, u32, void *);
extern int (*imp_ReadFile)(void *, void *, u32, u32 *, void *);
extern int (*imp_WriteFile)(void *, const void *, u32, u32 *, void *);
extern int (*imp_CloseHandle)(void *);
extern u32 (*imp_GetModuleFileNameW)(void *, u16 *, u32);
extern double (*imp_Plat_FloatTime)(void);              /* seconds */
extern const u16 *(*imp_GetCommandLineW)(void);
extern int (*imp_MessageBoxW)(void *, const u16 *, const u16 *, u32);
extern int (*imp_TerminateProcess)(void *, u32);
extern void *(*imp_GetModuleHandleA)(const char *);
extern void *(*imp_GetProcAddress)(void *, const char *);

/* field offsets, written by patcher.py */
struct { int scene_node, origin, camera_angles, crouch, hero_pawn, life_state, eye_angles, team, card_slot, level_slot; } mw_offsets = { 1, 1, 1, 1, 1, 1, 1, 1, 1, 1 };

/* "viewed player" override: while mw_override_thread is this thread, the game's two viewed-pawn functions return mw_override_pawn */
u8 *mw_override_pawn = 0; u32 mw_override_thread = 0;
static u8 *root;                                    /* the window's UI panel this frame, or 0 */
static u32 frame;
static u8 blocked = 1;                              /* 1 = this game's own player is on a playing team: show nothing */
static int wanted;                                  /* the inset player's number this frame, 0 = nobody */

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

static u8 *find_root(u8 *hud)                       /* the window is a direct child of the HUD */
{
    u8 *ui = *(u8 **)(hud + 8); int i;
    if (!ui || !game_ui) return 0;
    for (i = ui_count(ui); i-- > 0;) { u8 *c = ui_child(ui, i); const char *id = c ? ui_id(c) : 0; if (id && same(id, "MwRoot")) return c; }
    return 0;
}

static int in_window(u8 *obj)
{
    u8 *ui; int i;
    if (!root || !obj) return 0;
    for (ui = *(u8 **)(obj + 8), i = 0; ui && i < 40; ui = ui_parent(ui), i++) if (ui == root) return 1;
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

/* ---- the second view's camera: behind and above the player, like the game's own third-person camera */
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
static const float *smooth(const float *a)
{
    static int player; static double last, changed, step; static float seen[2], first[2], second[2];
    double now = imp_Plat_FloatTime(), dt = now - last, k; int i;
    last = now;
    if (player != wanted || dt > 0.5) {             /* somebody else, or nothing was drawn for a while: start at the real angles */
        player = wanted; step = 1 / 64.0;
        for (i = 0; i < 2; i++) first[i] = second[i] = a[i];
    }
    if (a[0] != seen[0] || a[1] != seen[1]) {
        if (now - changed < 0.15) step += (now - changed - step) * 0.1;
        changed = now; seen[0] = a[0]; seen[1] = a[1];
    }
    k = dt / (0.75 * step + dt);
    for (i = 0; i < 2; i++) {
        first[i] = half_turn(first[i] + (float)(half_turn(a[i] - first[i]) * k));
        second[i] = half_turn(second[i] + (float)(half_turn(first[i] - second[i]) * k));
    }
    return second;
}

static float camera_at[3], player_at[3];           /* where the second view's camera and its player are this frame */

/* The main view ends at r_farz when that is set, as many optimized gameinfo.gi files do. The second view ends there too: whatever lies
   behind it costs a lot of time and the main view doesn't show it either. */
static float view_distance(void)
{
    float set = game_r_farz ? *(float *)(game_r_farz + 0x58) : 0;
    return set > 2 ? set : 30000;                   /* the picture starts at 2 */
}

u8 mw_camera(u8 *panel, float *origin, float *angles, float *znear, float *zfar, float *fov)
{
    u8 *pawn, *node; const float *o, *a; double sp, cp, sy, cy; int i;
    if (!in_window(panel)) return game_camera(panel, origin, angles, znear, zfar, fov);
    pawn = hero(wanted - 1); node = pawn ? *(u8 **)(pawn + mw_offsets.scene_node) : 0;
    if (!node) return 0;                            /* draws nothing */
    o = (float *)(node + mw_offsets.origin); a = (float *)(pawn + mw_offsets.camera_angles);
    if (a[0] == 0 && a[1] == 0 && a[2] == 0) a = (float *)(pawn + mw_offsets.eye_angles);     /* not sent (yet) */
    a = smooth(a);
    sin_cos(a[0], &sp, &cp); sin_cos(a[1], &sy, &cy);
    origin[0] = (float)(o[0] - 135 * cp * cy + 34 * sy);
    origin[1] = (float)(o[1] - 135 * cp * sy - 34 * cy);
    origin[2] = (float)(o[2] + 135 * sp + 86 - 31 * *(float *)(pawn + mw_offsets.crouch));
    angles[0] = a[0]; angles[1] = a[1]; angles[2] = 0;
    *znear = 2; *zfar = view_distance(); *fov = 90;
    for (i = 0; i < 3; i++) { camera_at[i] = origin[i]; player_at[i] = o[i] + (i == 2 ? 36 : 0); }
    return 1;
}

/* What there is to draw in the second view. The game makes the view of a monitor without visibility data and then draws everything up to
   zfar, also what is behind walls. So ask the map, as the game does for the main view: what can be seen from the camera, together with
   what can be seen from the player, because the camera may be inside a wall or behind it. */
typedef struct { int places, unused; u64 seen[64]; } visibility;      /* one bit for every place on the map */

visibility *mw_visible(const float *at, u8 *world)                    /* at: camera of the monitor that is about to be drawn */
{
    static visibility from[2]; u8 *map; int camera, player, i;
    if (!world || at[0] != camera_at[0] || at[1] != camera_at[1] || at[2] != camera_at[2]) return 0;       /* another monitor of the game */
    map = *(u8 **)(world + 0x30);
    if (!map) return 0;
    camera = CALL(int (*)(u8 *, const float *), map, 0x40)(map, camera_at);
    player = CALL(int (*)(u8 *, const float *), map, 0x40)(map, player_at);
    if (camera < 0 || player < 0) return 0;         /* never seen: outside of the map the answer is 0, for the game's own view too */
    CALL(void (*)(u8 *, int, visibility *), map, 0x80)(map, camera, &from[0]);
    if (player != camera) {
        CALL(void (*)(u8 *, int, visibility *), map, 0x80)(map, player, &from[1]);
        for (i = 0; i < 64; i++) from[0].seen[i] |= from[1].seen[i];
    }
    return &from[0];
}

/* ---- HUD copies: run their per-frame callbacks and game events as if the inset player were the one being watched */
typedef struct { u8 *pawn; u32 thread; } saved;
static saved override_on(u8 *pawn)
{
    saved s; s.pawn = mw_override_pawn; s.thread = mw_override_thread;
    mw_override_pawn = pawn; mw_override_thread = (u32)__readgsdword(0x48);
    return s;
}
static void override_off(saved s)                   /* the game does all of this on one thread; should two ever meet, nothing stays behind */
{
    mw_override_thread = s.thread == (u32)__readgsdword(0x48) ? s.thread : 0; mw_override_pawn = s.pawn;
}

u64 mw_tick(u8 *helper)                             /* helper: +8 panel, +10h callback */
{
    u8 *obj = *(u8 **)(helper + 8), *pawn; u64 (*callback)(u8 *) = *(u64 (**)(u8 *))(helper + 0x10); u64 r; saved s;
    if (!in_window(obj)) return callback(obj);
    pawn = hero(wanted - 1);
    if (!pawn) return 0;
    s = override_on(pawn); r = callback(obj); override_off(s);
    return r;
}

u64 mw_event(u8 *helper, void *event)
{
    u64 r; saved s; u8 *pawn;
    if (!in_window(*(u8 **)(helper + 8))) return game_event(helper, event);
    pawn = hero(wanted - 1);
    if (!pawn) return 0;
    s = override_on(pawn); r = game_event(helper, event); override_off(s);
    return r;
}

/* The slanted health bar asks for the watched player before it puts its parts in place, and leaves it when there is none (free camera).
   Without this the window has no bar until the health of a player in the main view changes. */
void mw_place(u8 *bar, float width, float height)
{
    saved s; u8 *pawn;
    if (!in_window(bar)) { game_place(bar, width, height); return; }
    pawn = hero(wanted - 1);
    if (!pawn) { game_place_plain(bar, width, height); return; }
    s = override_on(pawn); game_place(bar, width, height); override_off(s);
}

/* "Another player is being watched" is about the main view: the numbers beside the health bar of the window stay */
void mw_health_clear(u8 *panel, void *event) { if (!in_window(panel)) game_health_clear(panel, event); }

/* Some messages of the server reach a panel directly: "damage" and "new hero" the health panel, "new hero" the souls panel. The panel asks
   there whether the message is about the watched player. Without this the window shows the damage numbers of the player in the main view. */
static u64 deliver(u64 (*handler)(u8 *, void *), u8 *obj, void *message)
{
    u64 r; saved s; u8 *pawn;
    if (!in_window(obj)) return handler(obj, message);
    pawn = hero(wanted - 1);
    if (!pawn) return 0;
    s = override_on(pawn); r = handler(obj, message); override_off(s);
    return r;
}
u64 mw_message0(u8 *obj, void *message) { return deliver(game_message0, obj, message); }
u64 mw_message1(u8 *obj, void *message) { return deliver(game_message1, obj, message); }
u64 mw_message2(u8 *obj, void *message) { return deliver(game_message2, obj, message); }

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

static int numbers_of = -1;                         /* whose damage numbers the window's health panel has collected */

/* ability, item and souls panels keep a player at +20h (none = the player in the main view); set it wherever it is not ours */
static void bind(u8 *ui, int slot, u32 player, int depth)
{
    u8 *obj = ui_object(ui); int i, n;
    if (obj) {
        u8 *vt = *(u8 **)obj;
        if (vt == vt_health) {
            if (numbers_of != slot) { numbers_of = slot; game_health_clear(obj, 0); }
            game_health_labels(obj);                        /* the game refreshes these numbers for its own copy only */
        } else if (vt == vt_abilities || vt == vt_passives || vt == vt_icon || vt == vt_actives || vt == vt_active_icon ||
                 vt == vt_items || vt == vt_item_icon || vt == vt_souls) {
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
    if (depth < 16) for (i = 0, n = ui_count(ui); i < n; i++) { u8 *c = ui_child(ui, i); if (c) bind(c, slot, player, depth + 1); }
}

/* ---- what the script needs to know */
static u16 s_want, s_request, s_blocked, s_main, s_players, s_dead, s_team, s_cursor, s_ctrl, s_slot, s_save, s_saved;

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
    s_dead = ui_symbol("mw_dead"); s_team = ui_symbol("mw_team"); s_cursor = ui_symbol("mw_cursor"); s_ctrl = ui_symbol("mw_ctrl"); s_slot = ui_symbol("mw_slot"); s_save = ui_symbol("mw_save"); s_saved = ui_symbol("mw_saved");
}

/* "spec_track -N" in the console or on a key is request N to the script (numbers: multiwatch.js). Negative on purpose: with a
   positive number the game turns the free-roaming spectator camera towards that entity. */
static void request(void)
{
    int *value = game_spec_track ? (int *)(game_spec_track + 0x58) : 0;
    if (value && *value < -1 && !ui_get(root, s_request, 0)) { ui_set(root, s_request, -*value); *value = -1; }
}

static int ctrl_held(void)                          /* from SDL, which reads the keyboard for the game; it lets go of all keys when the game loses the focus */
{
    static u16 (*held)(void); static u8 looked; void *sdl;
    if (!looked) { looked = 1; if ((sdl = imp_GetModuleHandleA("SDL3.dll")) != 0) held = (u16 (*)(void))imp_GetProcAddress(sdl, "SDL_GetModState"); }
    return held && (held() & 0xC0) != 0;            /* left or right */
}

static void publish(u8 *hud, u8 *pawn)
{
    u8 *main = game_viewed_pawn(1), *bar; int s, main_player = 0, players = 0;
    for (s = 0; s < 30; s++) { u8 *p = hero(s); if (p) { players |= 1 << s; if (p == main) main_player = s + 1; } }
    ui_set(root, s_blocked, blocked);
    ui_set(root, s_main, main_player);
    ui_set(root, s_players, players);
    ui_set(root, s_dead, pawn && pawn[mw_offsets.life_state] != 0);
    ui_set(root, s_team, pawn ? pawn[mw_offsets.team] : 0);
    ui_set(root, s_cursor, game_cursor());
    ui_set(root, s_ctrl, ctrl_held());
    if (frame % 32 == 1 && (bar = ui_find(*(u8 **)(hud + 8), "TopBar")) != 0) publish_cards(bar, 0);
}

/* ---- window and options: the script writes a line of text into attribute mw_save, it comes back as mw_saved the next time */
static char stored[4096]; static u8 loaded;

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

/* teams: 1 = spectator, 2 and 3 = the two playing teams */
static u8 playing(void)
{
    u8 *me = game_local_controller(0);
    return me && (me[mw_offsets.team] == 2 || me[mw_offsets.team] == 3);
}

/* ---- A game with changed files must stay off Valve's protected servers, and -insecure is what keeps it off them. So this is the DLL's entry
   point, which runs before anything else in it: without -insecure it says so and ends the game. */
static u8 insecure(void)                                    /* the line is split into words the way the game does it */
{
    const u16 *line = imp_GetCommandLineW(); const char *want = "-insecure"; int i;
    for (;;) {
        while (*line && *line <= ' ') line++;
        if (!*line) return 0;
        if (*line == '"') { while (*++line && *line != '"') ; if (*line) line++; continue; }
        for (i = 0; want[i] && (line[i] | 32) == want[i]; i++) ;
        if (!want[i] && line[i] <= ' ') return 1;
        while (*line > ' ') line++;
    }
}

int mw_entry(void *module, u32 reason, void *reserved)
{
    if (reason == 1 && !insecure()) {
        imp_MessageBoxW(0, L"This copy of Deadlock has changed files (the second view for spectators). It only runs with the start option -insecure, "
                           L"which keeps it off protected servers. Start it with Multiwatch.bat.", L"Deadlock multiwatch", 0x50010);     /* in front of the game */
        imp_TerminateProcess((void *)-1, 1);                /* -1: this process */
        return 0;
    }
    return game_entry(module, reason, reserved);
}

/* ---- once per frame, in place of the game's call to its HUD update */
void mw_frame(u8 *hud)
{
    static u8 *was_root; u8 *pawn; saved s;
    blocked = playing();
    root = find_root(hud);
    game_hud_update(hud);
    root = find_root(hud);
    if (!root) { was_root = 0; wanted = 0; return; }
    frame++;
    symbols();
    wanted = blocked ? 0 : ui_get(root, s_want, 0);
    pawn = hero(wanted - 1);
    publish(hud, pawn);
    request();
    settings(was_root); was_root = root;
    if (pawn) { s = override_on(pawn); bind(root, wanted - 1, handle_of(game_controller(wanted - 1)), 0); override_off(s); }
    else numbers_of = -1;
}
