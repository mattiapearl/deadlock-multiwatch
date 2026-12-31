/* Runs parts of multiwatch.c outside the game: with "smooth" the camera smoothing against a made-up clock, with "visible" what a window shows of
   a made-up map, with "distance" how far it reaches, with "numbers" whose damage numbers a window collects, with "two" the same with two windows,
   with "pictures" whose player a panel sees that the game updates for every picture,
   with "placing" whose health bar it draws, with "pane" where a split screen puts the main picture, with "time" how long a frame takes, with
   "ctrl" whether Ctrl is held, otherwise the DLL's entry point. test_offline.py compiles and calls it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "../native/multiwatch.c"

u8 game_effects[0x120];
u8 *game_entities, *game_spec_track, *game_r_farz, *game_ui, *game_r_citadel_upscaling, *game_citadel_camera_hero_fov, *game_sensitivity, *game_m_yaw, *game_zoom_sensitivity_ratio, *game_mouse_inverty,
   *game_citadel_camera_pitch_inverted, *game_citadel_observer_roaming_speed, game_image[1];
u8 vt_health[1], vt_abilities[1], vt_passives[1], vt_icon[1], vt_actives[1], vt_active_icon[1], vt_items[1], vt_item_icon[1], vt_souls[1], vt_status[1], vt_crosshair[1], vt_level[1], vt_card[1];
static u8 *controllers[30], *pawns[30];
u8 *game_entity_by_index(u8 *e, int i) { return pawns[i]; }
u8 *game_controller(int s) { return s < 0 ? 0 : controllers[s]; }
static int message_for(int kind, void *message)     /* prints message, handler and the player the panel takes for the watched one; 0 = the one in the main view */
{
    int s = 0;
    if (mw_override_thread) for (s = 29; s > 0 && pawns[s] != mw_override_pawn; s--) ;
    printf("%s%d:%d ", (char *)message, kind, mw_override_thread ? s + 1 : 0);
    return 0;
}
u64 game_message0(u8 *p, void *m) { return message_for(0, m); }
u64 game_message1(u8 *p, void *m) { return message_for(1, m); }
u64 game_message2(u8 *p, void *m) { return message_for(2, m); }
u64 game_message3(u8 *p, void *m) { return message_for(3, m); }
u64 game_message4(u8 *p, void *m) { return message_for(4, m); }
static u8 *in_main;                                                 /* the player in the main view, if a test needs to know */
static int buyer;                                                   /* place of the player who buys something; -1 = a dead one, whom the game does not name */
void game_toast(u8 *p, u32 *item, u8 sold, u8 loud) { printf(loud ? "loud " : "silent "); }
u64 game_bought(u8 *p, void *m)                                     /* a notice when the watched player is the buyer; 0 = the one of the main view */
{
    int s = 0; u32 item = 7;
    if (mw_override_thread) for (s = 29; s > 0 && pawns[s] != mw_override_pawn; s--) ;
    if (buyer < 0) { u8 *pawn = mw_override_thread ? mw_override_pawn : in_main; if (pawn && pawn[mw_offsets.life_state]) mw_toast(p, &item, 0, 1); }
    else if ((mw_override_thread ? s + 1 : 0) == buyer) mw_toast(p, &item, 0, 1);
    return 0;
}
static int quiet;
void game_crosshair_renew(u8 *p, void *e) { if (!quiet) printf("renew "); }
void game_health_clear(u8 *p, void *e) { if (!quiet) printf(e ? "%s-clear " : "clear ", (char *)e); }
void game_place(u8 *p, float w, float h) { char size[40]; sprintf(size, "%gx%g-", w, h); message_for(0, size); }
void game_place_plain(u8 *p, float w, float h) { printf("%gx%g-plain ", w, h); }
int game_entry(void *m, u32 reason, void *r) { puts("goes on"); return 1; }
void game_hud_update(u8 *h) {}
void game_health_labels(u8 *c) {}
u8 game_camera(u8 *p, float *o, float *a, float *n, float *f, float *v) { return 0; }
u64 game_event(u8 *h, void *e) { return 0; }
void game_souls_target(u8 *p, void *e) { printf("%s-souls ", (char *)e); }
u8 *game_viewed_pawn(u8 f) { static u8 watched; return f == 2 ? &watched : in_main; }
static u8 own[0x200], *own_controller;
u8 *game_local_controller(int s) { return own_controller; }
static float main_view[6] = { 1000, 2000, 300, 10, -90, 0 };        /* place and angles */
const float *game_view_origin(int s) { return main_view; }
const float *game_view_angles(int s) { return main_view + 3; }
void game_listener(void *c, float *ears, int s) { int i; for (i = 0; i < 6; i++) ears[i] = main_view[i]; ((int *)ears)[6] = 7; }
void game_viewport(int s, int *x, int *y, int *w, int *h, int *a, int *b) { *x = *y = 0; *w = 2560; *h = 1440; }
void game_matrices(void *e, void *v, float *a, float *b, float *to_screen, float *c) { int i; for (i = 0; i < 16; i++) to_screen[i] = i % 5 == 0; }
static float looked_up[2];
void game_lookup(void *values, u32 name, float *size) { looked_up[0] = size[0]; looked_up[1] = size[1]; }
float game_widen(float fov, float ratio) { return (float)(atan(ratio * tan(fov * 3.14159265358979 / 360)) * 360 / 3.14159265358979); }
void *(*imp_CreateFileW)(const u16 *, u32, u32, void *, u32, u32, void *);
int (*imp_ReadFile)(void *, void *, u32, u32 *, void *);
int (*imp_WriteFile)(void *, const void *, u32, u32 *, void *);
int (*imp_CloseHandle)(void *);
u32 (*imp_GetModuleFileNameW)(void *, u16 *, u32);

static double seconds;
static double clock_now(void) { return seconds; }
double (*imp_Plat_FloatTime)(void) = clock_now;
static u16 keys_held;                               /* as SDL tells it */
static u16 mod_state(void) { return keys_held; }
static void *module_named(const char *name) { return strcmp(name, "SDL3.dll") && strcmp(name, "kernel32.dll") ? 0 : game_image; }
static u8 keyboard[512]; static float mouse[2]; static u32 mouse_buttons;
static const u8 *key_state(int *n) { return keyboard; }
static event_filter filter_now; static void *filter_data;
static void set_filter(event_filter filter, void *data) { filter_now = filter; filter_data = data; }
static u8 get_filter(event_filter *filter, void **data) { *filter = filter_now; *data = filter_data; return filter_now != 0; }
static u8 other_filter(void *data, u8 *event) { return *(u32 *)event != 0x999; }       /* somebody else's, there before ours */
static u8 happens(u32 type, u32 code, float turn, int repeat)      /* the way SDL tells it; 1: the game hears of it */
{
    u8 event[128] = {0};
    *(u32 *)event = type; *(u32 *)(event + 24) = code; if (type == 0x403) *(float *)(event + 28) = turn; else event[37] = (u8)repeat;
    return !filter_now || filter_now(filter_data, event);
}
static int captured = 1, focused = 1, text_open;    /* no pointer on the screen; the game has the keys; somebody types a text */
static void *focus_state(void) { return focused ? &focused : 0; }
static u8 relative_state(void *window) { return window == &focused && captured; }
static u8 typing_state(void *window) { return window == &focused && text_open; }
static u32 mouse_state(float *x, float *y) { *x = mouse[0]; *y = mouse[1]; mouse[0] = mouse[1] = 0; return mouse_buttons; }
static dock_memory shared; static int same_name;    /* the piece of memory that the dock and the game share */
static void *make_memory(void *file, void *who, u32 how, u32 high, u32 size, const u16 *name)
{
    same_name = !wcscmp((const wchar_t *)name, L"Local\\DeadlockMultiwatch") && size == 32768;
    return shared.unused;
}
static void *map_memory(void *memory, u32 how, u32 high, u32 low, u64 size) { return memory == shared.unused && size == sizeof shared ? &shared : 0; }
static void *function_named(void *module, const char *name)
{
    return !strcmp(name, "SDL_GetModState") ? (void *)mod_state : !strcmp(name, "SDL_GetKeyboardState") ? (void *)key_state : !strcmp(name, "SDL_GetRelativeMouseState") ? (void *)mouse_state
         : !strcmp(name, "SDL_GetKeyboardFocus") ? (void *)focus_state : !strcmp(name, "SDL_GetWindowRelativeMouseMode") ? (void *)relative_state : !strcmp(name, "SDL_TextInputActive") ? (void *)typing_state
        : !strcmp(name, "SDL_SetEventFilter") ? (void *)set_filter : !strcmp(name, "SDL_GetEventFilter") ? (void *)get_filter
        : !strcmp(name, "CreateFileMappingW") ? (void *)make_memory : !strcmp(name, "MapViewOfFile") ? (void *)map_memory : 0;
}
void *(*imp_GetModuleHandleA)(const char *) = module_named;
void *(*imp_GetProcAddress)(void *, const char *) = function_named;
u8 game_cursor(void) { return 0; }

/* A player who turns at a steady speed, seen the way the game delivers it: a new angle only 64 times a second. Prints the turning speed that the
   smoothed camera has from picture to picture: mean, largest deviation. */
static void smoothing(double speed, double fps)
{
    double sum = 0, worst = 0, before = 0, v; const float *s; float angles[3] = { 5, 0, 0 }; int n, counted = 0;
    seconds += 100; windows[1].wanted++;
    v = seconds;
    for (n = 0; n < 600; n++) {
        double turned = speed * floor((seconds - v) * 64) / 64, now;
        angles[1] = half_turn((float)(170 + turned)); s = smooth(&windows[1], angles);
        now = half_turn((float)(s[1] - before)) * fps; before = s[1]; seconds += 1 / fps;
        if (n > 300) { sum += now; counted++; if (fabs(now - speed) > worst) worst = fabs(now - speed); }
    }
    printf("%.1f %.1f\n", sum / counted, worst);
}

/* A map of four places in a row, each 100 wide, and like the game's it answers 0 for everything left of them. From place n one can see n and n + 1. */
static int place_at(u8 *map, const float *at) { return at[0] < 0 ? 0 : (int)(at[0] / 100); }
static void seen_from(u8 *map, int place, visibility *v) { memset(v, 0, sizeof *v); v->places = 4; v->seen[0] = 3ull << place; }

static void visible(double camera, double player, double monitor)
{
    static void *slots[17], *map[1], *world[7]; float at[3] = { (float)monitor, 0, 0 }; visibility *v;
    slots[8] = place_at; slots[16] = seen_from; map[0] = slots; world[6] = map;
    windows[1].wanted = 1; windows[1].camera_at[0] = (float)camera; windows[1].player_at[0] = (float)player;
    v = mw_visible(at, (u8 *)world);
    if (v) printf("%llx\n", v->seen[0]); else printf("everything\n");
    world[6] = 0;                                   /* while a map is being exchanged */
    if (mw_visible(at, (u8 *)world)) puts("asked no map");
}

static void distance(double set)
{
    static u8 variable[0x60];
    game_r_farz = variable; *(float *)(variable + 0x58) = (float)set;
    printf("%g\n", view_distance());
}

/* a made-up HUD: hud > MwRoot > the main view and two windows, each the health panel itself, and the game's own health panel outside of them; players 4 and 9 */
static void *functions[400]; static void *hud_ui = functions, *root_ui = functions, *window_ui[3] = { functions, functions, functions }, *own_ui = functions;
static void *window_health[3][2] = { { vt_health, &window_ui[0] }, { vt_health, &window_ui[1] }, { vt_health, &window_ui[2] } }, *own_health[2] = { vt_health, &own_ui }, *hud_panel[2] = { 0, &hud_ui };
static int want[3], wanted_pane, frame_time, no_hud;
static int which(void *ui)                          { return ui == &window_ui[0] ? 0 : ui == &window_ui[1] ? 1 : ui == &window_ui[2] ? 2 : -1; }
static u64 nothing(void)                            { return 0; }
static const char *no_text(void)                    { return ""; }
static void *object_of(void *ui)                    { return which(ui) < 0 ? 0 : window_health[which(ui)]; }
static const char *id_of(void *ui)                  { return ui == &root_ui ? "MwRoot" : which(ui) == 0 ? "MwWindow1" : which(ui) == 1 ? "MwWindow5" : which(ui) == 2 ? "MwWindow0" : ""; }
static void *parent_of(void *ui)                    { return which(ui) >= 0 ? &root_ui : ui == &hud_ui ? 0 : &hud_ui; }
static int count_of(void *ui)                       { return ui == &hud_ui ? !no_hud : ui == &root_ui ? 3 : 0; }
static void *child_of(void *ui, int i)              { return ui == &hud_ui ? &root_ui : &window_ui[i]; }
static int number_of(void *ui, u16 name, int none)  { return name == s_want && which(ui) >= 0 ? want[which(ui)] : name == s_pane ? wanted_pane : none; }
static void set_number(void *ui, u16 name, int n)   { if (name == s_time && ui == root) frame_time = n; }
static u16 symbol_of(void *ui, int x, const char *name) { static u16 n; return ++n; }

static void show(int first, int second) { want[0] = first; want[1] = second; mw_frame((u8 *)hud_panel); }

static void prepare(void)
{
    static u8 controller[2][32], pawn[2][32], id[2][64]; static void *ui = functions; int i;
    memset(own, 1, sizeof own); own_controller = own;                       /* a spectator, wherever the team is kept */
    for (i = 0; i < 400; i++) functions[i] = nothing;
    functions[0x40 / 8] = object_of; functions[0x50 / 8] = id_of; functions[0xf8 / 8] = parent_of; functions[0x1b8 / 8] = count_of;
    functions[0x1c0 / 8] = child_of; functions[0x920 / 8] = set_number; functions[0x8f0 / 8] = number_of; functions[0x390 / 8] = symbol_of;
    functions[0x8e8 / 8] = no_text;
    game_ui = (u8 *)&ui; imp_GetModuleFileNameW = (void *)nothing;
    for (i = 0; i < 2; i++) {
        int s = i ? 8 : 3;
        controllers[s] = controller[i]; pawns[s] = pawn[i]; *(u8 **)(pawn[i] + 0x10) = id[i];
        *(u32 *)(id[i] + 0x10) = *(u32 *)(controller[i] + mw_offsets.hero_pawn) = 1 << 15 | s;
    }
}

static void numbers(void)
{
    u8 *in_window = (u8 *)window_health[0];
    prepare();
    show(4, 0); mw_message1(in_window, "a"); mw_message1((u8 *)own_health, "b");
    show(4, 0); mw_message2(in_window, "c"); mw_message3(in_window, "t"); mw_message4(in_window, "l");
    mw_health_clear(in_window, "main"); mw_health_clear((u8 *)own_health, "main");         /* somebody else in the main view */
    mw_souls_target(in_window, "main"); mw_souls_target((u8 *)own_health, "main");
    show(9, 0); mw_message0(in_window, "d");
    show(0, 0); mw_message1(in_window, "e"); mw_message0((u8 *)own_health, "f");
    show(9, 0);
    mw_override_thread = 1; mw_message1(in_window, "g"); printf("%u\n", mw_override_thread);  /* another thread was in the middle of it */
}

static u64 one_picture(u8 *panel) { return message_for(0, panel == (u8 *)own_health ? "own" : "small") + 7; }

static u64 picture_in_picture(u8 *panel)     /* a panel of the window makes the game update one outside of it right away */
{
    one_picture(panel); mw_picture((u8 *)own_health, 0, 0, one_picture); mw_message1((u8 *)own_health, "own"); mw_place((u8 *)own_health, 3, 5);
    return one_picture(panel);
}

static void pictures(void)      /* the game's callback for every picture, asked for by a panel in the first window and by one outside */
{
    u8 *in_window = (u8 *)window_health[0];
    prepare();
    show(4, 0); printf("=%d ", (int)mw_picture(in_window, 0, 0, one_picture)); printf("=%d ", (int)mw_picture((u8 *)own_health, 0, 0, one_picture));
    show(9, 0); printf("=%d ", (int)mw_picture(in_window, 0, 0, one_picture));
    show(29, 0); printf("=%d ", (int)mw_picture(in_window, 0, 0, one_picture));       /* nobody has this number */
    show(0, 0); printf("=%d ", (int)mw_picture(in_window, 0, 0, one_picture));
    printf("%u\n", mw_override_thread);
    show(4, 0); mw_picture(in_window, 0, 0, picture_in_picture); printf("%u\n", mw_override_thread);
}

static void two(void)
{
    prepare();
    show(4, 9); mw_message1((u8 *)window_health[0], "a"); mw_message1((u8 *)window_health[1], "b"); mw_message1((u8 *)own_health, "c");
    show(9, 4); mw_message1((u8 *)window_health[0], "d"); mw_message1((u8 *)window_health[1], "e");
    show(0, 4); mw_message1((u8 *)window_health[0], "f"); mw_message1((u8 *)window_health[1], "g");
}

static void placing(void)
{
    u8 *in_window = (u8 *)window_health[0];
    prepare();
    show(4, 0); mw_place(in_window, 3, 5); mw_place((u8 *)own_health, 3, 5);
    show(9, 0); mw_place(in_window, 3, 5);
    show(0, 0); mw_place(in_window, 3, 5);
}

/* what the game asks for when it sets up its main picture on a screen of 2560 x 1440, with a part of width x height for it (in 1/240);
   shape: r_aspectratio, 0 = not set, the game goes by the size of the picture */
static void part(int width, int height, int upscaling, float shape)
{
    static u8 variable[0x60], setting[0x60]; picture p; float to_screen[16], copy[4] = { 1000, 500, 0, 0 }; int a, b;
    game_r_citadel_upscaling = variable; *(int *)(variable + 0x58) = upscaling;
    game_citadel_camera_hero_fov = setting; *(float *)(setting + 0x58) = 90;
    prepare(); wanted_pane = width << 8 | height; show(0, 0);
    mw_viewport(0, &p.x, &p.y, &p.width, &p.height, &a, &b);
    p.scaled_width = p.width / 2; p.scaled_height = p.height / 2; p.aspect = shape ? shape : (float)p.width / p.height;
    p.fov = mw_widen(90, p.aspect * 0.75f);
    mw_matrices(0, 0, 0, 0, to_screen, 0);
    windows[1].part = wanted_pane;
    printf("%d,%d %dx%d scaled %dx%d shape %.4f fov %.2f, window %.2f", p.x, p.y, p.width, p.height, p.scaled_width, p.scaled_height, p.aspect, p.fov, field_of_view(&windows[1]));
    printf(" left %g top %g right %g bottom %g\n", to_screen[3] - to_screen[0], to_screen[7] + to_screen[5], to_screen[3] + to_screen[0], to_screen[7] - to_screen[5]);
    mw_lookup(0, 0, copy); printf("looks up %gx%g\n", looked_up[0], looked_up[1]);
}

/* the game step by step. Every argument is one: <window or r>:<attribute>=<value> what the script writes, ?<...>:<attribute> prints it, everything else see below */
static struct { void *ui; u16 name; int number, there; char text[300]; } attributes[200]; static char names[60][24];
static void need(int ok, const char *what) { if (!ok) { printf("no room for %.60s\n", what); exit(9); } }
static void copy(char *to, size_t room, const char *from) { need(strlen(from) < room, from); strcpy(to, from); }
static u16 symbol_named(void *ui, int x, const char *name) { u16 i = 0; while (names[i][0] && strcmp(names[i], name)) need(++i < 59, name); copy(names[i], sizeof names[i], name); return i + 1; }
static int attribute(void *ui, u16 name) { int i = 0; while (attributes[i].name && (attributes[i].ui != ui || attributes[i].name != name)) need(++i < 199, "attributes"); attributes[i].ui = ui; attributes[i].name = name; return i; }
static int get_number(void *ui, u16 name, int none) { int i = attribute(ui, name); return attributes[i].there ? attributes[i].number : none; }
static void put_number(void *ui, u16 name, int n) { int i = attribute(ui, name); attributes[i].number = n; attributes[i].there = 1; }
static const char *get_text(void *ui, u16 name, const char *none) { return attributes[attribute(ui, name)].text; }
static void put_text(void *ui, u16 name, const char *text) { copy(attributes[attribute(ui, name)].text, sizeof attributes->text, text); }

static void trade(u32 item, int sold)                               /* the game tells of a purchase by the player "buyer" */
{
    static u8 message[0x58];
    *(u32 *)(message + 0x48) = item; message[0x4c] = (u8)sold; *(int *)(message + 0x50) = buyer < 0 ? -1 : buyer ? buyer - 1 : 0;
    mw_bought(0, message); puts(".");
}
static void owns_now(int player, u32 item, int there)               /* a player gets or loses an item */
{
    static u8 items[8][0x400], id[8][0x40]; static u32 lists[2][8]; static int made; u8 *pawn = pawns[player - 1]; int *n = (int *)(pawn + 0x208), i; u32 *list = lists[player > 4];
    *(u32 **)(pawn + 0x210) = list;
    if (there) {
        u8 *e = pawns[20 + made] = items[made];
        *(u8 **)(e + 0x10) = id[made]; *(u32 *)(e + 0x388) = item; *(u32 *)(id[made] + 0x10) = 1 << 15 | (20 + made); list[(*n)++] = 1 << 15 | (20 + made++);
    } else for (i = 0; i < *n; i++) if (*(u32 *)(pawns[list[i] & 0x7fff] + 0x388) == item) { list[i] = list[--*n]; break; }
}
static void steps(int count, char **step)
{
    static u8 heroes[2][0x400], node[2][0x100], settings_of[7][0x60]; int i, x[8]; float at[3], angles[3], z[2], fov, ears[7], turn; char where, name[24], *value; u32 type, code; int repeat;
    prepare(); seconds = 100; quiet = 1;
    functions[0x390 / 8] = symbol_named; functions[0x8f0 / 8] = get_number; functions[0x920 / 8] = put_number; functions[0x8e8 / 8] = get_text; functions[0x918 / 8] = put_text;
    mw_offsets.scene_node = 0x100; mw_offsets.origin = 0x20; mw_offsets.camera_angles = 0x120; mw_offsets.eye_angles = 0x130; mw_offsets.crouch = 0x140; mw_offsets.life_state = 0x150; mw_offsets.team = 0x154;
    mw_offsets.abilities = 0x200; mw_offsets.list = 8; mw_offsets.kind = 0x388;
    for (i = 0; i < 2; i++) {                       /* player 4 stands at 100 200 50 and looks along x, player 9 at 5000 0 0 */
        float *o = (float *)(node[i] + 0x20), *a = (float *)(heroes[i] + 0x120);
        memcpy(heroes[i], pawns[i ? 8 : 3], 32); pawns[i ? 8 : 3] = heroes[i]; *(u8 **)(heroes[i] + 0x100) = node[i];
        o[0] = i ? 5000.f : 100.f; o[1] = i ? 0 : 200.f; o[2] = i ? 0 : 50.f; a[0] = 0; a[1] = 0.001f;
    }
    *(float *)(settings_of[0] + 0x58) = 2; *(float *)(settings_of[1] + 0x58) = 0.05f; *(float *)(settings_of[2] + 0x58) = 1.25f; *(float *)(settings_of[3] + 0x58) = 1200;
    *(float *)(settings_of[6] + 0x58) = 90; game_citadel_camera_hero_fov = settings_of[6];
    game_sensitivity = settings_of[0]; game_m_yaw = settings_of[1]; game_zoom_sensitivity_ratio = settings_of[2];       /* with 90 degrees of view 10 steps of the mouse are 3 degrees */
    game_citadel_observer_roaming_speed = settings_of[3]; game_mouse_inverty = settings_of[4]; game_citadel_camera_pitch_inverted = settings_of[5];
    for (; count--; step++) {
        #define UI (where == 'r' ? (void *)&root_ui : where == '0' ? &window_ui[2] : where == '1' ? &window_ui[0] : &window_ui[1])
        if (sscanf(*step, "?%c:%23[a-z_]", &where, name) == 2) {
            i = attribute(UI, symbol_named(0, 0, name));
            printf(attributes[i].text[0] || !attributes[i].there ? "%s\n" : "%s%d\n", attributes[i].text, attributes[i].number);
        } else if (sscanf(*step, "%c:%23[a-z_]=", &where, name) == 2 && (value = strchr(*step, '=')) != 0) {
            i = symbol_named(0, 0, name);
            if (strspn(value + 1, "-0123456789") == strlen(value + 1)) put_number(UI, (u16)i, atoi(value + 1)); else put_text(UI, (u16)i, value + 1);
        } else if (!strncmp(*step, "key ", 4)) keyboard[atoi(*step + 4)] ^= 1;
        else if (sscanf(*step, "mouse %f %f %u", &mouse[0], &mouse[1], &mouse_buttons) == 3) ;
        else if (sscanf(*step, "sdl %x %u %d", &type, &code, &repeat) == 3) printf("%d\n", happens(type, code, 0, repeat));
        else if (sscanf(*step, "captured %d", &captured) == 1 || sscanf(*step, "focused %d", &focused) == 1 || sscanf(*step, "typing %d", &text_open) == 1) ;
        else if (sscanf(*step, "inverted %d", &i) == 1) settings_of[i][0x58] ^= 1;
        else if (sscanf(*step, "wheel %f", &turn) == 1) printf("%d\n", happens(0x403, 0, turn, 0));
        else if (!strcmp(*step, "filter")) set_filter(other_filter, 0);
        else if (!strcmp(*step, "unload")) { mw_entry(0, 0, 0); printf("%s\n", !filter_now ? "none" : filter_now == other_filter ? "other" : "ours"); }
        else if (sscanf(*step, "run %d %d", &i, &x[7]) == 2) {                  /* pictures, pictures per second */
            int fps = x[7], n;
            for (n = 0; n < i; n++) {
                mw_viewport(0, x, x + 1, x + 2, x + 3, x + 4, x + 5);
                if (get_number(&window_ui[0], symbol_named(0, 0, "drawn"), 1)) mw_camera((u8 *)window_health[0], at, angles, z, z + 1, &fov);
                if (n % 2) mw_frame((u8 *)hud_panel);
                seconds += 1. / fps;
            }
        } else if (sscanf(*step, "camera %c", &where) == 1) {
            i = mw_camera((u8 *)(where == '1' ? window_health[0] : window_health[1]), at, angles, z, z + 1, &fov);
            printf(i ? "%.2f %.2f %.2f %.2f %.2f\n" : "nothing\n", at[0], at[1], at[2], angles[0], angles[1]);
        } else if (!strcmp(*step, "hits")) {
            u8 *pawn = mw_hits(2);
            if (pawn == game_viewed_pawn(2)) puts("as the game does it");
            else printf("%d\n", pawn ? (int)(handle_of(pawn) & 0x7fff) : -1);
        } else if (sscanf(*step, "buys %d", &buyer) == 1) trade(7, 0);
        else if (sscanf(*step, "nobody buys %d", &i) == 1) { buyer = -1; trade(i, 0); }
        else if (sscanf(*step, "nobody sells %d", &i) == 1) { buyer = -1; trade(i, 1); }
        else if (sscanf(*step, "%d gets %d", &i, &x[0]) == 2) owns_now(i, x[0], 1);
        else if (sscanf(*step, "%d loses %d", &i, &x[0]) == 2) owns_now(i, x[0], 0);
        else if (sscanf(*step, "%d dies", &i) == 1) pawns[i - 1][0x150] = 2;
        else if (sscanf(*step, "main %d", &i) == 1) in_main = pawns[i - 1];
        else if (!strcmp(*step, "ears")) { mw_listener(0, ears, 0); printf("%.2f %.2f %.2f %.2f %.2f %d\n", ears[0], ears[1], ears[2], ears[3], ears[4], ((int *)ears)[6]); }
        else if (sscanf(*step, "seat %d", &i) == 1) { own_controller = i < 0 ? 0 : own; own[0x154] = (u8)i; }
        else if (!strcmp(*step, "menu")) { no_hud ^= 1; if (no_hud) memset(attributes, 0, sizeof attributes); }     /* the next match has new panels */
        else if (sscanf(*step, "server %u %u", &shared.port, &shared.network) == 2) ;
        else if (sscanf(*step, "order %u", &shared.orders) == 1) copy(shared.order, sizeof shared.order, strchr(*step + 6, ' ') + 1);
        else if (sscanf(*step, "give up %u", &shared.given_up) == 1) ;
        else if (!strcmp(*step, "effects")) {       /* one event in each of the lists with those that colour the whole picture; what is left after a frame */
            for (i = 0; i < 6; i++) *(int *)(game_effects + 0x20 + i * 0x28) = 1;
            mw_frame((u8 *)hud_panel);
            for (i = 0; i < 6; i++) printf("%d%c", *(int *)(game_effects + 0x20 + i * 0x28), i < 5 ? ' ' : '\n');
        } else if (!strcmp(*step, "order")) printf("claimed %u taken %u refused %u\n", shared.claimed, shared.taken, shared.refused);
        else if (!strcmp(*step, "memory")) printf("%d %x %u %u %u %.*s\n", same_name, shared.magic, shared.beat, shared.taken, shared.states, (int)shared.length, shared.state);
        else { printf("unknown step %s\n", *step); exit(1); }
    }
}

static void frame_times(double fps)
{
    int n, x[8];
    prepare(); seconds = 100;
    for (n = 0; n < 5 * fps; n++) { mw_viewport(0, x, x + 1, x + 2, x + 3, x + 4, x + 5); if (n % 2) show(0, 0); seconds += 1 / fps; }     /* the HUD: every second picture */
    printf("%d\n", frame_time);
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "ctrl")) { keys_held = (u16)strtoul(argv[2], 0, 16); printf("%d\n", ctrl_held()); return 0; }
    if (argc > 2 && !strcmp(argv[1], "steps")) { steps(argc - 2, argv + 2); return 0; }
    if (argc == 2 && !strcmp(argv[1], "placing")) { placing(); return 0; }
    if (argc == 2 && !strcmp(argv[1], "numbers")) { numbers(); return 0; }
    if (argc == 2 && !strcmp(argv[1], "pictures")) { pictures(); return 0; }
    if (argc == 2 && !strcmp(argv[1], "two")) { two(); return 0; }
    if (argc == 6 && !strcmp(argv[1], "pane")) { part(atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), (float)atof(argv[5])); return 0; }
    if (argc == 3 && !strcmp(argv[1], "time")) { frame_times(atof(argv[2])); return 0; }
    if (argc == 4 && !strcmp(argv[1], "smooth")) { smoothing(atof(argv[2]), atof(argv[3])); return 0; }
    if (argc == 5 && !strcmp(argv[1], "visible")) { visible(atof(argv[2]), atof(argv[3]), atof(argv[4])); return 0; }
    if (argc == 3 && !strcmp(argv[1], "distance")) { distance(atof(argv[2])); return 0; }
    return !mw_entry(0, 1, 0);
}
