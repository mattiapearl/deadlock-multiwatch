# Notes

How the extra views work, what was found out about the game, and what was tested.

## Parts

| File | Job |
|---|---|
| `Multiwatch.bat`, `play.py` | look for Python, start Steam, make and renew the second game folder, start the game from it |
| `patcher.py` | patches copies of `client.dll`, `server.dll`, `engine2.dll`; finds every place by itself |
| `native/multiwatch.c` | the code added to `client.dll` (compiled: `native/multiwatch.obj`; rebuild with `native\build.bat`) |
| `ui/multiwatch.js`, `ui/multiwatch.css` | the views: windows and split screen, title bars, moving, resizing, keys, small HUDs, buttons below the portraits, setups, notices, our own spectator box; the orders of the dock; the options panel and its line in the Esc menu |
| `ui/options.js` | the choices and setups without any panels: check, change, reset, the saved line; the parts of the split screen (`mwTiles`). The tests run it outside the game |
| `build.py`, `tools/` | put the views into the game's own HUD layout, make the VPK and the console commands. `CHOICES` in `build.py` holds default and possible values of every choice, for `settings.json` and for the options panel |
| `dock/dock.py`, `dock/dock.html`, `dock/art.py` | the page for a second screen, OBS or a Stream Deck: a small web server beside the game, its page, and the pictures and typefaces for it, read from the installed game |
| `install.py` | the same patches inside a complete separate copy of the game |
| `tests/` | offline tests (Python), tests of the C code (`native_test.c`), `panorama.js`, a stand-in for the game's UI on which the tests run the real `ui/multiwatch.js` in Node.js, and `fake_game.py`, a stand-in for the game's side of the dock |

## The second game folder

- Only the programs (`bin/win64`, `citadel/bin/win64`), `gameinfo.gi`, `steam.inf` and our files are in it. In `gameinfo.gi` its own folders come first,
  then every folder of the normal installation. The game puts its own folder before each of these paths, so they must be relative: same drive.
  With the mod on another drive the folder is therefore `deadlock-multiwatch` on the game's drive, unless `settings.json` names a place.
- `play.py` waits until somebody is signed in to Steam (`ActiveUser` in the registry is not 0) and starts Steam for that if it has to. For a minute after
  the start it looks whether the game ends with an error, so that nobody is left without an explanation.
- `Multiwatch.bat` explains two things itself, because `play.py` cannot run then: no Python, and a double-click inside a ZIP file that is not unpacked.
- `USRLOCALCITADEL=<folder>` (environment) makes the game keep its local settings in `<folder>/cfg`: here `settings/cfg`, copied once from the user's.
- `multiwatch.json` holds a checksum of the game's files, our files and the settings, and size and time of every file that was put into the folder. If
  anything differs at the start, for example because a virus scanner has removed a DLL, the folder is renewed. Everything is built first, in a temporary
  folder: if the mod does not fit the game's version, the second folder stays as it was.
- Nothing is written or deleted through links: a second folder with a linked folder in it is refused at every start, and `play.py` makes files new
  instead of writing into them. Only `multiwatch_window.txt` is written in place, by the DLL. `remove` refuses a folder that contains anything else,
  and a complete game always.
- What was chosen in the game is in `citadel/cfg/multiwatch_window.txt`: one line of JSON with only what differs from `settings.json`, for example
  `{"window":{"y":234},"places":{"window_2":"20 200 640"}}`. So a change in `settings.json` still counts for everything else. The line from before there were options (`1 x y width hud open`)
  is still read. Anything unknown or impossible in the line is ignored. The script hands a change over once a second and the DLL writes it every 32
  frames, so one made just before the game closes can get lost.

## client.dll

`python patcher.py <client.dll>` lists every place it found. It looks for class names, strings, field names and a few byte patterns, and refuses a
file in which anything is missing or found twice. Fits versions 6763 and 6965. New sections: `.mwtext`, `.mwdata`, `.mwpdata`.

- **Picture**: `CitadelMonitorPanel` always shows this game's own player. Its camera function is replaced (`mw_camera`): behind the shoulder of the player
  in the view. A window uses a field of view of 90° and so shows its player from nearer than the main picture; the parts of a split screen: see below. Turning is smoothed to about 0.03 s, because the game knows the view angles of others only in steps.
- **HUD**: the script creates the game's own HUD panels a second time below `#MwRoot`. They ask one of two functions for "the pawn being watched"; while
  a panel below `#MwRoot` is updated, these functions return the player in the window (`mw_override_pawn`, for one thread only). A panel can be updated in
  four ways, and each one goes through the mod:

  | Way | Function | Example |
  |---|---|---|
  | once per frame of the interface | `mw_tick` | health, abilities |
  | game events: all handlers go through one function of `CCitadelHudUtils` | `mw_event` | level badge |
  | a callback for every picture, registered in 37 places | `mw_picture` | crosshair, stamina, cast bars |
  | five messages of the server that are handed straight to a panel | `mw_message0` to `4` | damage numbers, souls, centre text, list of effects |

  Without the last two, a window showed the crosshair, stamina and effect texts of the player in the main view, or nothing at all.
  Panels that keep a player of their own (abilities, items, souls, level, effects) get that player set (`bind`). The level badge otherwise only follows
  events; it is refreshed every 32 frames, because a jump in a replay or a new match sends none. The crosshair is built for one hero and weapon; when
  the window's player changes, `bind` lets the game build it again (`game_crosshair_renew`).
  The souls panel keeps the number of the player it shows and compares it with the main view's; `mw_souls_target` gives it the player in the view instead.
  The health panel forgets its damage numbers only when the main view changes; that event no longer empties the window's panel (`mw_health_clear`), and
  `bind` calls the same function when the window's player changes.
  The slanted health bar also asks for the watched pawn when it puts its parts in place, and skips that when there is none (free camera). It goes
  through `mw_place`; without it the window had no bar until the health of a player in the main view changed.
- **Stamina**: the server sends only "so much at that time". What has come back since then is worked out by the game itself at the end of every player's own
  update, but only for the watched player; for all others it stayed 0. Two bytes in that check are changed (`stamina` in `patcher.py`), so the game does it for everybody.
- **Not in the views**: hit markers (the game shows them only to the shooter himself), and the warnings "low health", "out of ammo" and so on in the
  middle of the main picture. In replays recorded before the fifth active slot (24 December 2026) the game hides crosshair, stamina and cast bars in its own HUD
  too: it looks for the weapon in a slot that did not exist then. Test these with a newer replay or a broadcast.
- **Free camera**: the main view uses the game's own observer mode. A window has a camera of its own (`struct window`: place, angles, `steered`). While one is
  steered, a filter in the game's `SDL3.dll` keeps W A S D, Space, Ctrl, Shift, mouse and wheel from the game (`keep_back`); a filter that was there before is
  asked first and put back at the end. It flies like the game's own, measured with real keys and mouse:
  - W A S D stay level however far the camera looks up or down, Shift goes up, Ctrl down, all at `citadel_observer_roaming_speed`, diagonally no faster.
    Space goes to the next player (request 3). The wheel, which does nothing in the game's own free camera, changes the speed of ours.
  - Degrees = counts of the mouse × `sensitivity` × `m_yaw` × `zoom_sensitivity_ratio` × `citadel_camera_hero_fov` / 75 × 2, up and down as well (`m_pitch` and
    `citadel_camera_sensitivity` change nothing). `mouse_inverty` and `citadel_camera_pitch_inverted` each turn up and down around; both together cancel out.
  - It turns only while the window with the keyboard is in SDL's relative mode, now and in the picture before, or with the right button held beside a
    pointer. SDL otherwise also adds the way of a pointer that jumps into the middle when it appears, or that only passes over the game.
  - While text is typed (chat, console: `SDL_TextInputActive`) the camera stands still and the keys belong to the text.
- **Sound**: the game asks one function of `client.dll` every frame where the listener stands and whose ears he has. For another view than the main one,
  `mw_listener` fills in that view's camera and its player's entity number. Without the entity the sounds that only the player himself hears (his
  own steps, reloading, cooldowns) stay those of the main view's player. Sounds without a place, such as hits given and taken, are made for the watched
  player only, so nine places that ask for him ask `mw_hits` instead. Hits given: the handler of the message `Damage` (is he the one who hit?), the
  function that picks the sound, the one for shots that arrive, and `CCitadelAudioLimiter::PlayAllSounds`, which plays what was collected. Hits taken: five
  handlers of `ParticipantStartSoundEvent` and its relatives, for what the server sends for certain players. Other questions for the watched player in the
  handlers of damage messages must stay as they are: some do not expect the answer "nobody", which a free camera gives, and the game crashes.
- **Dock**: `mw_frame` opens a shared memory block (`Local\DeadlockMultiwatch`, 32 KB) with one order for the script and the state from the script. `dock/dock.py`,
  started by `play.py`, is the web server on the other side; it ends with the game. The game itself opens no port. The server only answers to its own
  address, refuses requests that come from other web pages, and listens to the network only with a password. `play.py` hands the password over in the
  environment, because every program can read command lines; on the network it travels unencrypted.
- **Pictures of the dock**: `play.py` tells `dock.py` where the installed game is (`--game`). `dock/art.py` reads portraits, hero cards, name signs, buttons and
  typefaces from there when the page asks for them (`/art/…`), and turns the game's pictures into PNG. None of these files is in the repository. An address is
  looked up in a list (`PARTS`, `FONTS`, the heroes) and never becomes a path. `scripts/heroes.vdata_c` names the pictures and the color of every hero, so a new
  hero needs no change here. The game sends a hero's name as it stands on the screen, in its own language and in capitals (`MO & KRILL`). So `art.py` lists the
  names in all languages, without the grammar marks that some begin with (`#|mp|#`), and the page compares them without capitals and accents. Where a picture is
  missing, the page shows words. With version 6763 that is so for all heroes: it packs `heroes.vdata_c` with Zstandard, which Python's standard library cannot open.
- **An order** has a number. The game writes it to `claimed` before it looks at the order, and to `taken` once it is done; the dock writes `given_up` before it
  withdraws an order after 1.5 seconds. So an order is either carried out or reported as failed, never both, and none is carried out minutes later in the
  next match. `refused` has the number of an order that was not possible; the reason is in the
  state (`said`, the words of the last notice), which the game writes before the answer. Answers of the server: 200, 409 (not possible), 503 (no match on the screen).
- **Spectator box**: the game's box is `SpectateTopBar`, the parent of `#spectate_target`; the script hides it and fills `#MwBox`, which `build.py` puts into the layout
  in front of `#MwRoot`. The key names in ours come from the game's own `{g:citadel_binding:…}`. What the game and the mod have at the right edge, the damage
  report (`CitadelHudDamageReport`) and our buttons, goes below our box while that stands there.
- **Script and game** talk through attributes of `#MwRoot` and of the views `#MwWindow0` to `5`; the list is at the top of `ui/multiwatch.js`. The script decides who is shown.
- **Keys**: the script registers them with `$.RegisterKeyBind('', 'key_x', fn)`. There is no way to give a key back, and the last one to register a key gets it, so
  every key has one function that looks up what the key means now. The game takes its own keys first. Measured while watching: `a b c d j k m p s w`,
  `0` to `9`, `f1 f2 f3 f4 f7`, `semicolon equal minus apostrophe` and the arrows never reach the script, in the spectator slot also not `u`. On top of the
  Esc menu in the hideout everything arrives except `m` and `f7`; the hint on the page "Keys" says so. Mouse buttons cannot be registered.
- **Mouse pointer**: the game's key J switches `hud_free_cursor`, but the game never shows a pointer with the free camera (observer mode 4) and hides its line
  "Enable Cursor" then. One jump in that check is changed (`cursor` in `patcher.py`), and the script shows the line again (`showHelp`).
- **Ctrl** ("Hold Ctrl"): asked from the game's own `SDL3.dll` in every frame (`ctrl_held`). SDL lets go of all keys when the game loses the focus.
- **Esc menu**: the line "MORE VIEWS" is a copy of the row "SETTINGS", put behind it in `SubOptions`. When there is somebody to show, it closes the menu
  (`CitadelResumePlaying`) and the options open beside the picture; in the hideout they open on top of the menu.
- **Console**: `spec_track -N` is request N. The variable is hidden in the normal game ("development only"); two checks are switched off for that.
- **`-insecure` only**: the patched client checks its start options the moment it is loaded (`mw_entry`). Without `-insecure` it says so and ends the
  game, so it can never reach a protected server by accident.
- **Teams**: while the player is on a playing team everything stays off (`mw_blocked`). The HUD class `joined_team` is there once a team or the spectator
  slot has been chosen, and in replays; before that the views would cover the choice.

### Several views

The game draws as many `CitadelMonitorPanel`s as there are, each with a player, camera and visibility of its own (`windows[]` in `multiwatch.c`). Five is
our limit: `WINDOWS` in `build.py` and in `multiwatch.c`, one place for each in `settings.json`, and the frame rate (see [Performance](#performance)). A new
window takes the first free place and keeps it. Places are kept for the windows 1 to n in the order in which they were opened: when one is closed, those
behind it move up a number with their places, and its own place is the next one to be used. So the next start finds the windows where they were. What is
kept changes only when somebody moves or resizes a window; a smaller screen shows the window further in and leaves the kept place alone.

### Split screen

The game has only one main picture. A split screen is this picture made smaller, with monitor panels in the other parts (`mwTiles` in `ui/options.js`, in 1/240
of the screen). It works only in the upper left corner: anywhere else the game draws the main picture wrongly. So the player in the main view is always there.

- `mw_viewport` changes the size of the main picture, `mw_widen` its field of view, `mw_matrices` the matrix by which health bars, names and pings find their
  place on the screen. With FSR 1 the game would stretch the picture over the whole width; `mw_widen` then switches the scaling off for it.
- **Field of view.** All parts follow one rule, so that nobody sees more than another: the game's factor for the whole screen, times (width / height of the
  part, compared with the screen) to the power of 3/4. A part with the shape of the screen shows exactly what the whole screen would. With the full
  height kept, the hero stands at the edge of a half; with the full width kept, he is tiny. The factor for the whole screen is 3/4 of its shape or of
  `r_aspectratio`, and the angle is the user's `citadel_camera_hero_fov`. Without `r_aspectratio` the game works the factor out from the size it gets,
  which is the reduced one by then: `mw_viewport` keeps the shape of the whole picture for `mw_widen` (`screen_shape`). Across, in degrees:

  | part | normal | with `r_aspectratio 2.30` |
  |---|---|---|
  | shape of the screen (2 × 2, 3 × 3) | 106 | 120 |
  | two thirds of the width; one of six (3 × 2) | 89 | 104 |
  | half | 77 | 91 |
  | one third of the width | 61 | 74 |

- The main player gets a small HUD like the others (`MwWindow0`); the game's own large panels are hidden meanwhile (`.MwSplit` in the stylesheet), also
  its crosshair, effect texts and spectator box. `HudEventIndicatorsPanel` lies over the whole screen and would take the clicks; it lets them through while the screen is split.
- Nobody is there twice: a view whose player is in the main view or in an earlier view gets a free one, as long as there is one. The game takes some pictures
  to change its main view; until then the player who was asked for counts (`asked`), otherwise a swap would look like the same player twice.
- The game's minimap is moved into the last part, or into the main view when that is larger. Its messages stay in the main picture.
- Between the portraits the game shows the bosses and the mid-boss (`hud_team_objective_health`: `BOSS` in the script). The title bar of a view whose middle is
  there goes below that display, and the notice below the title bar. Above a view of half the height the display is shown at 75 %, because the title bar
  would otherwise reach the crosshair. Containers without a boss have the height 0, but still a place.

### Any number of items

`build.py` copies the panels for abilities, active items and all items from the game's own HUD layout (`COPIED`), so the small HUD has the same places as the
large one, also after an update: with the Christmas items of 2026 four places for "Broker" items and a fifth active item, in Street Brawl a block
of 20. `makeRoom` in `multiwatch.js` measures which blocks are in use and fits the abilities between them and the active items (or the minimap); only when
there is no room left they get smaller. In a high, narrow part the health bar also moves aside, because the hero is larger there.

In 1,000 matches of 24 December 2026 (public statistics), counted per player: normal matches up to 16 items at once (12 bought, rarely more, and 4 from the Broker)
and 5 active ones; Street Brawl up to 20 (15 and 5; ten players had 21) and 5 active ones, seven players 6.

### Good to know when changing the window or the options

- A handler for `onmouseup` on a panel, or on a panel around it, swallows `onactivate` and `oncontextmenu`.
- A panel made with `$.CreatePanel` needs `horizontal-align: left; vertical-align: top;` before `position` means the place on the screen. The layout is always
  1080 units high.
- `panel.style.<name> = null` takes a style back, but throws an error for `marginLeft`, `marginRight`, `marginTop`, `marginBottom`, `uiScaleX` and `uiScaleY`. Set
  `margin` and `uiScale` instead. For `visibility` it does not undo an earlier `collapse`; use `panel.visible`. After `position` was set and taken back, the
  panel's place is wrong until the game is started again.
- The game's own stylesheet centres every `ToggleButton` vertically. The last one in a column then stands in the middle of the space that is left:
  `vertical-align: top`.
- A hidden panel keeps the size it had (`actuallayoutwidth`); the place of a panel that was never shown is not a usable number.
- The game brings its HUD up to date only for every second picture or so, and the scripts with it. `mw_time` counts the pictures themselves.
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

- **Broadcasts.** The game can play a live match as a broadcast: `playcast "<address>"` reads it from Valve's content servers, about 20 to 25 seconds behind the match.
  No game server is involved, so there is no VAC and `-insecure` can stay on. Tested with two matches of 24 December 2026 (servers on version 6959, this copy on 6957):
  a normal one with all twelve players, and Street Brawl with 20 items per player. When the match ends, the views close by themselves.
  Only open addresses on Valve's own hosts (`*.steamcontent.com`).
- Not tested: whether the game's Watch list opens the broadcast in this copy. If it tries to join the server instead, the server refuses.
- Tested on a match hosted by this copy (version 6916): choose "Spectate", the window, all buttons and keys, 923 random changes.
- Not sent by a server for a player outside the main view: unspent souls, "to next level", regeneration.
- **Joining a server.** A server with VAC refuses `-insecure` ("Secure host does not allow insecure connection"). There is no version of the extra views without a changed `client.dll`,
  so the spectator slot on Valve's servers stays out of reach.
- Bots of a local match stand still until `citadel_solo_bot_match 1` is given again after the map has loaded (`mw_bots`).

## Performance

Every view counts as one more picture of the world. Version 6957, 2560×1440, RTX 5070, `fps_max 0`, a running replay, 5 s each in the same two parts of it
(a street / the fight at the mid-boss), frames per second from `mw_time`, in brackets how busy the graphics card was. The README has the means.

| Pictures | Windows, 640 wide | Split screen, equal parts | Split screen, main view larger |
|---|---|---|---|
| 1 | 154 / 145 (55, 52 %), at the end 138 / 141 | | |
| 2 | 112 / 115 (76, 66 %) | 113 / 114 (76, 75 %) | 115 / 114 (74, 69 %) |
| 3 | 98 / 100 (88, 78 %) | 86 / 90 (93, 93 %) | 93 / 94 (94, 88 %) |
| 4 | 89 / 91 (91, 89 %) | 75 / 71 (95, 98 %), later 71 / 67 | 73 / 68 (92, 94 %) |
| 5 | 80 / 79 (94, 96 %) | 64 / 61 (98, 97 %) | 59 / 63 (97, 96 %) |
| 6 | 61 / 64 (93, 96 %) | 54 / 53 (98, 98 %) | 49 / 49 (99, 99 %) |

The buffs, crosshair, stamina, cast bars and effect texts came later. With six equal parts in version 6962, the same 7 s of a replay in turn: 66.7 and
68.1 frames per second with them, 68.2 and 68.2 without.

The game uses about 8 GB of graphics memory with six pictures of this size. Measure with `mw_time` or `cl_printfps`: with a limit from `fps_max` the game's own
green display showed exactly twice the limit.

The cost of one window with version 6916, `r_farz 7000`, on a PC busy with other programs, states taken in turn:

| | closed | open |
|---|---|---|
| replay running, mean of 9 rounds | 70 fps | 52 fps |
| the same before the two changes below | 68 fps | 41 fps |
| replay paused, mean of three places | 8.3 ms | 14.7 ms |

Measured once more with the finished 6916 build, again in a running replay with the states in turn: 76 fps closed, 54 open.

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

## Setups and orders

- A setup is an entry of the list `setups` in `settings.json` and, as soon as somebody changes one in the game, of the saved line in `cfg/multiwatch_window.txt`:
  `name`, `key`, `split`, `tiles`, `hud`, `sound`, and one entry in `views` for every picture, the main view first, with `player` (portrait from the left, 0 = whoever is
  there), `place` (`"x y width"`) and `camera` (`"x y z pitch yaw"`, a free camera that stands there). `SETUPS` in `build.py` holds the possible values.
- Keys, console commands, buttons and the dock all end in `obey(text)` or in the same functions behind it. The orders: `setup N`, `setup next`, `setup previous`,
  `setup save`, `setup update N`, `windows`, `split`, `tiles`, `add`, `close K`, `select K`, `next`, `previous`, `player N K`, `main K`, `sound K`, `free K`, `hud`, `clean`,
  `messages`, `style N`, `set OPTION VALUE`. N is the portrait from the left (1 to 12) or the setup, K the view (0 = main view; without K the active one). As an
  address: `/do/player/7/2`.
- `set` changes one of the options in `window` or `show`: `set items off`, `set bar inside`, `set border 4`, `set bordercolor 69e799`. An order has only a to z,
  0 to 9 and spaces, so names and values are written without `_` and `#` (`looks` in `ui/options.js` translates). Without a value a switch changes over, a
  choice goes to its next value, and a number goes to 0 or back to the last one. Views, split screen, sound and places are not among them; they have orders of
  their own. The state for the page lists all of them with their values under `options`.
- **The tab Overlay** of the page draws a small window with the same parts as the real ones (`data-part`). Every control only names its option (`data-option`,
  `data-range`, `data-pick`); the order, the address for a Stream Deck and the drawing follow from that. Border, corners and
  shadow are only around windows, so the page says so while the screen is split.
- **The same settings are in two places on purpose** (decided on 26 December 2026): the options window in the game needs no second screen and no browser, and
  the page changes them without covering the picture. Both use the same `set`. So a new option needs an entry in `CHOICES` (`build.py`) and in `looks`, and a
  control in both, in `ui/multiwatch.js` and in `dock/dock.html`. `tests/test_dock.py` compares the page with `CHOICES` and fails when a control is missing there.
- **Ready-made looks** are the list `styles` in `settings.json`: a name, and what differs from `window` and `show` there. `STYLED` in `build.py` says which
  options a look may hold; it leaves out places, views, sound, the clean picture and the start page. `style N` or `style NAME` puts one on. A look is not
  a state of its own: the page and the dock compare the options with each look and light the one that fits. What somebody has set by hand is kept beside
  them, and `style 0` or `style own` brings it back.
- **The page Start here** of the options opens by itself as soon as there is somebody to show, and `guide` is then set to off. It is behind the picture that
  the game shows at the beginning of a replay, and there when that ends. The page's arrangements are the first six setups that exist, so it follows
  changes to them.
- `obey()` gives `false` for an order with a mistake or one that is not possible, and then nothing has changed.
- A setup for certain players waits up to 5 seconds until their portraits are there. A dead player cannot be put into the main view: the setup says who it
  waits for, and stops waiting as soon as somebody chooses another player. With *sound follows the active view* the view that a setup hears becomes the active one.
- While the views are away (Esc menu, hidden HUD, results) keys, steering and orders rest.

## A new game version

1. `python patcher.py "<Deadlock>/game/citadel/bin/win64/client.dll"` lists every place, or names the first one that no longer fits.
2. Correct its search in `patcher.py` so that it has exactly one hit in the old and in the new version. No fixed addresses.
3. `python -m pytest -q tests` for both versions; `MW_GAME=<game folder>` chooses another one than the installed.
4. A short look at a downloaded replay: window, small HUD, changing the player, options. It does not take a match.

Example: update 6957 (24 December 2026) had changed the code around one call, the one for the numbers beside the health bar. The search now looks at which
function is called and no longer at the bytes around it.

## Tested with versions 6957, 6960, 6962 and 6965 (24 to 26 December 2026)

- Offline: all tests, with each of these versions and with 6763. In between Steam updated the installed game twice; `play.py` noticed it at the next
  start and renewed the second folder, and the mod ran without a change.
- Effects in every view: "STUNNED Singularity" and "PETRIFIED Petrifying Bola" in the views of the players who were hit, and nowhere else (replay, six views; the first
  also with 6962); buffs, debuffs and the list at the left; that texts do not pile up; each of the four switches off and on again.
- Crosshair with its spread, ammunition, stamina, cooldowns and cast bars: live broadcasts of normal matches, up to six views, with 6960 and 6962. The
  spread is the same as in the game's own crosshair for the same player.
- Setups by key, from the options and from the dock; saving and naming one; every order of the dock, also what it answers when something is not
  possible; the dock's page in Edge beside a running replay, with the pictures of all twelve heroes. An order takes 24 to 63 ms.
- The tab Overlay in Edge with 6965, beside a replay and a live broadcast: parts of the small HUD, border, corners, shadow and their colors, title bar, name
  inside the picture, buttons below the portraits, spectator box. The crosshair, the ammunition and the stamina are drawn there as the game shows them.
- Free camera of a view with real keys and mouse, beside the game's own: same turning, same speed, same directions; pointer, right button, Space, chat,
  console, Esc menu.
- Sound from another view, also hits given and taken, and back. Spectator box: the game's, ours in both corners, none.
- Warnings: switched off in the options, and with the button in the warning itself (Ctrl + click).
- Replay: one to five windows; split screens with two to six pictures, equal and with a larger main view, and back to windows; title bars, name and controls
  inside the picture, also in a very small window; map, mid-boss bar, health bars beside the heroes; notices; all options pages; closing, moving and
  resizing with the mouse; line in the Esc menu.
- Live broadcasts of a normal match and of a Street Brawl match (20 items, 5 active): one window, split screens with two, four and six pictures.
- The start for newcomers, in version 6965 from `Multiwatch.bat` on with untouched settings: Steam closed and Steam running, the page Start here by itself, its
  arrangements, looks and switch with the mouse, the same page in the hideout, the look and the arrangement kept after a restart. Not tried: a computer
  without Python, and the ZIP file from GitHub (both only offline, with stand-ins).
- With one window only, before there were several views: keys while typing a chat message, everything kept after a restart, options in the hideout, the spectator
  slot of a match with bots on this computer (107 random changes in 45 s without a crash). The changed parts were not looked at there again.
- Field of view of a split screen without `r_aspectratio` (the `gameinfo.gi` used here has 2.30): how large the picture is in the main view and in the first
  other view, compared with the undivided picture and with a window at the same paused place. With two to six pictures within about 1 % of the table above.
- Not checked in the game: other screen shapes than 16:9 (offline only); whether the game's own **Watch** list opens a live match in this copy; several views
  in the spectator slot of a hosted match; Ctrl with the keys of the number pad. The dock was not tried with OBS, a real Stream Deck, a tablet or
  Firefox, only with Edge and with plain web requests like theirs.
