# Notes

How the second view works, what was found out about the game, and what was tested.

## Parts

| File | Job |
|---|---|
| `Multiwatch.bat`, `play.py` | make and renew the second game folder, start the game from it |
| `patcher.py` | patches copies of `client.dll`, `server.dll`, `engine2.dll`; finds every place by itself |
| `native/multiwatch.c` | the code added to `client.dll` (compiled: `native/multiwatch.obj`; rebuild with `native\build.bat`) |
| `ui/multiwatch.js`, `ui/multiwatch.css` | the window: title bar, moving, resizing, keys, small HUD, buttons below the portraits; the options panel and its line in the Esc menu |
| `ui/options.js` | the choices without any panels: check, change, reset, the saved line. The tests run it outside the game |
| `build.py`, `tools/` | put the window into the game's own HUD layout, make the VPK and the console commands. `CHOICES` in `build.py` holds default and possible values of every choice, for `settings.json` and for the options panel |
| `install.py` | the same patches inside a complete separate copy of the game |
| `tests/` | offline tests (Python) and tests of the C code (`native_test.c`) |

## The second game folder

- Only the programs (`bin/win64`, `citadel/bin/win64`), `gameinfo.gi`, `steam.inf` and our files are in it. In `gameinfo.gi` its own folders come first,
  then every folder of the normal installation. The game puts its own folder before each of these paths, so they must be relative: same drive.
- `USRLOCALCITADEL=<folder>` (environment) makes the game keep its local settings in `<folder>/cfg`: here `settings/cfg`, copied once from the user's.
- `multiwatch.json` holds a checksum of the game's files, our files and the settings, and size and time of every file that was put into the folder. If
  anything differs at the start, for example because a virus scanner has removed a DLL, the folder is renewed.
- Nothing is written or deleted through links: a second folder with a linked folder in it is refused at every start, and `play.py` makes files new
  instead of writing into them. Only `multiwatch_window.txt` is written in place, by the DLL. `remove` refuses a folder that contains anything else,
  and a complete game always.
- What was chosen in the game is in `citadel/cfg/multiwatch_window.txt`: one line of JSON with only what differs from `settings.json`, for example
  `{"window":{"y":234}}`. So a change in `settings.json` still counts for everything else. The line from before there were options (`1 x y width hud open`)
  is still read. Anything unknown or impossible in the line is ignored. The script hands a change over once a second and the DLL writes it every 32
  frames, so one made just before the game closes can get lost.

## client.dll

`python patcher.py <client.dll>` lists every place it found. It looks for class names, strings, field names and a few byte patterns, and refuses a
file in which anything is missing or found twice. Fits versions 6763 and 6957. New sections: `.mwtext`, `.mwdata`, `.mwpdata`.

- **Picture**: `CitadelMonitorPanel` always shows this game's own player. Its camera function is replaced (`mw_camera`): behind the shoulder of the player
  in the window. Turning is smoothed to about 0.03 s, because the game knows the view angles of others only in steps.
- **HUD**: the script creates the game's own HUD panels a second time below `#MwRoot`. They ask one of two functions for "the pawn being watched"; while
  a panel below `#MwRoot` is updated or gets an event, these functions return the player in the window (`mw_override_pawn`, for one thread only).
  Panels that keep a player of their own (abilities, items, souls, level) get that player set (`bind`). The level badge otherwise only follows
  events; it is refreshed every 32 frames, because a jump in a replay or a new match sends none.
  Three messages of the server reach a panel directly, not as an event: damage and "new hero" the health panel, "new hero" the souls panel. Their
  handlers go through `mw_message0` to `2`, otherwise the window shows the damage numbers of the player in the main view. The health panel forgets
  these numbers only when the main view changes; that event no longer empties the window's panel (`mw_health_clear`), and `bind` calls the same
  function when the window's player changes.
  The slanted health bar also asks for the watched pawn when it puts its parts in place, and skips that when there is none (free camera). It goes
  through `mw_place`; without it the window had no bar until the health of a player in the main view changed.
- **Script and game** talk through attributes of `#MwRoot`; the list is at the top of `ui/multiwatch.js`. The script decides who is shown.
- **Keys**: the script registers them with `$.RegisterKeyBind('', 'key_x', fn)`. There is no way to give a key back, and the last one to register a key gets it, so
  every key has one function that looks up what the key means now. The game takes its own keys first. Measured while watching: `a b c d j k m p s w`,
  `0` to `9`, `f1 f2 f3 f4 f7`, `semicolon equal minus apostrophe` and the arrows never reach the script, in the spectator slot also not `u`. On top of the
  Esc menu in the hideout everything arrives except `m` and `f7`; the hint on the page "Keys" says so. Mouse buttons cannot be registered.
- **Mouse pointer**: the game's key J switches `hud_free_cursor`, but the game never shows a pointer with the free camera (observer mode 4) and hides its line
  "Enable Cursor" then. One jump in that check is changed (`cursor` in `patcher.py`), and the script shows the line again (`showHelp`).
- **Ctrl** ("Hold Ctrl"): asked from the game's own `SDL3.dll` in every frame (`ctrl_held`). SDL lets go of all keys when the game loses the focus.
- **Esc menu**: the line "SECOND VIEW" is a copy of the row "SETTINGS", put behind it in `SubOptions`. When there is somebody to show, it closes the menu
  (`CitadelResumePlaying`) and the options open beside the picture; in the hideout they open on top of the menu.
- **Console**: `spec_track -N` is request N. The variable is hidden in the normal game ("development only"); two checks are switched off for that.
- **`-insecure` only**: the patched client checks its start options the moment it is loaded (`mw_entry`). Without `-insecure` it says so and ends the
  game, so it can never reach a protected server by accident.
- **Teams**: while the player is on a playing team everything stays off (`mw_blocked`). The HUD class `joined_team` is there once a team or the spectator
  slot has been chosen, and in replays; before that the window would cover the choice.

### Good to know when changing the window or the options

- A handler for `onmouseup` on a panel, or on a panel around it, swallows `onactivate` and `oncontextmenu`.
- A panel made with `$.CreatePanel` needs `horizontal-align: left; vertical-align: top;` before `position` means the place on the screen. The layout is always
  1080 units high.
- The game's `Button` has a grey background and gets a white border of 4 px under the mouse. Set both where a button should look different.
- Our stylesheet does not reach the cards of the top bar and the Esc menu. There the game's own classes and inline styles do the job.
- `$.DispatchEvent('CitadelResumePlaying', panel)` needs a panel; without one nothing happens.
- The picture in the preview is put together from pictures that are in the game; no file of the game is in this repository.

### Two faults of the game that are fixed in this copy

Both crash the untouched game too, when the player being watched changes quickly.

1. **Minimap.** It asks the watched pawn for a modifier without checking that it has any. During a change the game can take the free camera, which has none, for
   that pawn. Untouched 6916: crash after 28 changes (20 s) with the game's own commands. With the check: about 1,020 changes in 600 s without a crash.
2. **List of models to update.** Three pieces of code add to and remove from it, on several threads, without a lock. Two threads can take the same place; the hole keeps
   an old pointer and a worker thread crashes later. Untouched client (only with fault 1 fixed), critical moment stretched: 17 damaged entries within 18,101 frames.
   With one lock around the three places, also stretched: none in 44,305 frames, 355 collisions caught. Finished client: 989 changes in 521 s in a replay
   (224 collisions caught) and 923 changes in 420 s live (75 caught), no crash.

## server.dll

One byte: `citadel_always_transmit_abilities` starts as 1. Otherwise a match tells a spectator the cooldowns of the player in the main view only.
Used only when this copy hosts a match.

## engine2.dll

The game keeps the user's settings and keys also in two files that Steam Cloud shares with the normal game (`userdata/<id>/1422450/remote/cfg`). A test copy without this
patch had overwritten them. Four checks "is this a dedicated server?" now always take the way without the cloud. **Never quit a copy without this patch
normally** (an unpatched copy for recording: end the process). The game still refreshes two small files of its own there, `cached_hero_builds.kv3` and
`voice_ban.dt`, as it does at every normal start.

## Live matches

- Tested on a match hosted by this copy (version 6916): choose "Spectate", the window, all buttons and keys, 923 random changes.
- Not sent for a player outside the main view: unspent souls, "to next level", regeneration.
- A server with VAC refuses `-insecure` ("Secure host does not allow insecure connection"). There is no version of the picture without a changed `client.dll`.
- Bots of a local match stand still until `citadel_solo_bot_match 1` is given again after the map has loaded (`mw_bots`).

## Performance

The window counts as one more picture of the world. Version 6916, 2560×1440, window 640 wide, `r_farz 7000`, a PC busy with other programs, states taken
in turn:

| | closed | open |
|---|---|---|
| replay running, mean of 9 rounds | 70 fps | 52 fps |
| the same before the two changes below | 68 fps | 41 fps |
| replay paused, mean of three places | 8.3 ms | 14.7 ms |

Measured once more with the finished 6916 build, again in a running replay with the states in turn: 76 fps closed, 54 open. These are the numbers in the README.

Two things had made the window expensive:

- **It also drew what is behind walls.** The game creates the view of a monitor without visibility data (`client.dll` 6916 `0x9dc759`, 6763 `0x99817a`: the
  argument is always 0). `mw_visible` now fills that structure: `int` number of clusters, `int` unused, 0x200 bytes with one bit per cluster. The bits come from
  the map (`[scene world + 0x30]`; slot 8: position to cluster, slot 16: cluster to bits), for the place of the camera and that of the player. Outside
  of the map the answer is cluster 0, for the game's own picture too.
- **It reached further than the main picture.** The main picture ends at `r_farz` where that is set, the window always at 30000. `mw_camera` now uses the
  same number. At two paused places: 28.0 → 13.0 ms and 25.2 → 15.7 ms.

No measurable effect, so left on: shadows, decals and portals of the window (15.2, 14.9 and 14.9 ms without them, against 14.7), `r_size_cull_threshold`,
the small HUD.

Before these changes, 6763, 1080p60 recording on a quiet PC: no window 122 fps, one 640 × 360 window 87–96, four 49, eight 28.5, twelve crashed.

Seasonal snow (`r_citadel_snow`) belongs to the drawing path of the main picture; monitors have a simpler path of their own without it.

## A new game version

1. `python patcher.py "<Deadlock>/game/citadel/bin/win64/client.dll"` lists every place, or names the first one that no longer fits.
2. Correct its search in `patcher.py` so that it has exactly one hit in the old and in the new version. No fixed addresses.
3. `python -m pytest -q tests` for both versions; `MW_GAME=<game folder>` chooses another one than the installed.
4. A short look at a downloaded replay: window, small HUD, changing the player, options. It does not take a match.

Example: update 6957 (24 December 2026) had changed the code around one call, the one for the numbers beside the health bar. The search now looks at which
function is called and no longer at the bytes around it.

## Tested with version 6957 (24 December 2026)

- Offline: all tests, with 6957 and with 6763.
- Replay: window, keys, options on all pages, looks, sign with the respawn time, line in the Esc menu, keys while typing a chat message, everything kept after a
  restart.
- Hideout: options from the Esc menu, on top of it; what was chosen there counts later.
- Spectator slot of a match with bots on this computer: everything above, with the free camera and with a player; 107 random changes in 45 s without a crash.
- Not measured again: the frame rate. The numbers above are from 6916.
