/* Runs parts of multiwatch.c outside the game: with "smooth" the camera smoothing against a made-up clock, with "visible" what the second view
   shows of a made-up map, with "distance" how far it reaches, with "numbers" whose damage numbers the window collects, with "placing" whose health bar it draws, with "ctrl" whether Ctrl is held, otherwise the check for -insecure (against this program's own command line).
   test_offline.py compiles and calls it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "../native/multiwatch.c"

__declspec(dllimport) const u16 *__stdcall GetCommandLineW(void);
u8 *game_entities, *game_spec_track, *game_r_farz, *game_ui, game_image[1];
u8 vt_health[1], vt_abilities[1], vt_passives[1], vt_icon[1], vt_actives[1], vt_active_icon[1], vt_items[1], vt_item_icon[1], vt_souls[1], vt_level[1], vt_card[1];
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
void game_health_clear(u8 *p, void *e) { printf(e ? "%s-clear " : "clear ", (char *)e); }
void game_place(u8 *p, float w, float h) { char size[40]; sprintf(size, "%gx%g-", w, h); message_for(0, size); }
void game_place_plain(u8 *p, float w, float h) { printf("%gx%g-plain ", w, h); }
int game_entry(void *m, u32 reason, void *r) { puts("goes on"); return 1; }
void game_hud_update(u8 *h) {}
void game_health_labels(u8 *c) {}
u8 game_camera(u8 *p, float *o, float *a, float *n, float *f, float *v) { return 0; }
u64 game_event(u8 *h, void *e) { return 0; }
void game_souls_target(u8 *p, void *e) {}
u8 *game_viewed_pawn(u8 f) { return 0; }
u8 *game_local_controller(int s) { return 0; }
void *(*imp_CreateFileW)(const u16 *, u32, u32, void *, u32, u32, void *);
int (*imp_ReadFile)(void *, void *, u32, u32 *, void *);
int (*imp_WriteFile)(void *, const void *, u32, u32 *, void *);
int (*imp_CloseHandle)(void *);
u32 (*imp_GetModuleFileNameW)(void *, u16 *, u32);

static double seconds;
static double clock_now(void) { return seconds; }
double (*imp_Plat_FloatTime)(void) = clock_now;
static int message(void *w, const u16 *text, const u16 *title, u32 kind) { puts("message"); return 1; }
static int leave(void *process, u32 code) { exit((int)code); }
const u16 *(*imp_GetCommandLineW)(void) = GetCommandLineW;
int (*imp_MessageBoxW)(void *, const u16 *, const u16 *, u32) = message;
int (*imp_TerminateProcess)(void *, u32) = leave;
static u16 keys_held;                               /* as SDL tells it */
static u16 mod_state(void) { return keys_held; }
static void *module_named(const char *name) { return strcmp(name, "SDL3.dll") ? 0 : game_image; }
static void *function_named(void *module, const char *name) { return strcmp(name, "SDL_GetModState") ? 0 : (void *)mod_state; }
void *(*imp_GetModuleHandleA)(const char *) = module_named;
void *(*imp_GetProcAddress)(void *, const char *) = function_named;
u8 game_cursor(void) { return 0; }

/* A player who turns at a steady speed, seen the way the game delivers it: a new angle only 64 times a second. Prints the turning speed that the
   smoothed camera has from picture to picture: mean, largest deviation. */
static void smoothing(double speed, double fps)
{
    double sum = 0, worst = 0, before = 0, v; const float *s; float angles[3] = { 5, 0, 0 }; int n, counted = 0;
    seconds += 100; wanted++;
    v = seconds;
    for (n = 0; n < 600; n++) {
        double turned = speed * floor((seconds - v) * 64) / 64, now;
        angles[1] = half_turn((float)(170 + turned)); s = smooth(angles);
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
    camera_at[0] = (float)camera; player_at[0] = (float)player;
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

/* a made-up HUD: hud > MwRoot > health panel of the window, and the game's own health panel outside of it; players 4 and 9 */
static void *functions[400]; static void *hud_ui = functions, *root_ui = functions, *window_ui = functions, *own_ui = functions;
static void *window_health[2] = { vt_health, &window_ui }, *own_health[2] = { vt_health, &own_ui }, *hud_panel[2] = { 0, &hud_ui };
static int want;
static u64 nothing(void)                            { return 0; }
static void *object_of(void *ui)                    { return ui == &window_ui ? window_health : 0; }
static const char *id_of(void *ui)                  { return ui == &root_ui ? "MwRoot" : ""; }
static void *parent_of(void *ui)                    { return ui == &window_ui ? &root_ui : ui == &hud_ui ? 0 : &hud_ui; }
static int count_of(void *ui)                       { return ui == &hud_ui || ui == &root_ui; }
static void *child_of(void *ui, int i)              { return ui == &hud_ui ? &root_ui : &window_ui; }
static int number_of(void *ui, u16 name, int none)  { return name == s_want ? want : none; }
static u16 symbol_of(void *ui, int x, const char *name) { static u16 n; return ++n; }

static void show(int player) { want = player; mw_frame((u8 *)hud_panel); }

static void prepare(void)
{
    static u8 controller[2][32], pawn[2][32], id[2][64]; static void *ui = functions; int i;
    for (i = 0; i < 400; i++) functions[i] = nothing;
    functions[0x40 / 8] = object_of; functions[0x50 / 8] = id_of; functions[0xf8 / 8] = parent_of; functions[0x1b8 / 8] = count_of;
    functions[0x1c0 / 8] = child_of; functions[0x8f0 / 8] = number_of; functions[0x390 / 8] = symbol_of;
    game_ui = (u8 *)&ui; imp_GetModuleFileNameW = (void *)nothing;
    for (i = 0; i < 2; i++) {
        int s = i ? 8 : 3;
        controllers[s] = controller[i]; pawns[s] = pawn[i]; *(u8 **)(pawn[i] + 0x10) = id[i];
        *(u32 *)(id[i] + 0x10) = *(u32 *)(controller[i] + mw_offsets.hero_pawn) = 1 << 15 | s;
    }
}

static void numbers(void)
{
    prepare();
    show(4); mw_message1((u8 *)window_health, "a"); mw_message1((u8 *)own_health, "b");
    show(4); mw_message2((u8 *)window_health, "c");
    mw_health_clear((u8 *)window_health, "main"); mw_health_clear((u8 *)own_health, "main");         /* somebody else in the main view */
    show(9); mw_message0((u8 *)window_health, "d");
    show(0); mw_message1((u8 *)window_health, "e"); mw_message0((u8 *)own_health, "f");
    show(9);
    mw_override_thread = 1; mw_message1((u8 *)window_health, "g"); printf("%u\n", mw_override_thread);  /* another thread was in the middle of it */
}

static void placing(void)
{
    prepare();
    show(4); mw_place((u8 *)window_health, 3, 5); mw_place((u8 *)own_health, 3, 5);
    show(9); mw_place((u8 *)window_health, 3, 5);
    show(0); mw_place((u8 *)window_health, 3, 5);
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "ctrl")) { keys_held = (u16)strtoul(argv[2], 0, 16); printf("%d\n", ctrl_held()); return 0; }
    if (argc == 2 && !strcmp(argv[1], "placing")) { placing(); return 0; }
    if (argc == 2 && !strcmp(argv[1], "numbers")) { numbers(); return 0; }
    if (argc == 4 && !strcmp(argv[1], "smooth")) { smoothing(atof(argv[2]), atof(argv[3])); return 0; }
    if (argc == 5 && !strcmp(argv[1], "visible")) { visible(atof(argv[2]), atof(argv[3]), atof(argv[4])); return 0; }
    if (argc == 3 && !strcmp(argv[1], "distance")) { distance(atof(argv[2])); return 0; }
    return !mw_entry(0, 1, 0);
}
