# Notes

How the extra views work, what was found out about the game, and what was tested.

## Parts

| File | Job |
|---|---|
| `Multiwatch.bat`, `play.py` | look for Python, start Steam, make and renew the second game folder, start the game from it |
| `patcher.py` | patches copies of `client.dll`, `server.dll`, `engine2.dll`; finds every place by itself |
| `native/multiwatch.c` | the code added to `client.dll` (compiled: `native/multiwatch.obj`; rebuild with `native\build.bat`) |
| `ui/multiwatch.js`, `ui/multiwatch.css` | the views: windows and split screen, their buttons, moving, resizing, keys, small HUDs, buttons below the portraits, scenes, saved cameras, notices, our own spectator box; the orders of the dock; the options panel and its line in the Esc menu |
| `ui/menu.js` | the pages after a match (both teams, scoreboard) with the names of the teams; it runs in the main menu, the other scripts in the match |
| `ui/options.js` | the choices, scenes, looks and cameras without any panels: check, change, reset, the saved line; the parts of the split screen (`mwTiles`). The tests run it outside the game |
| `build.py`, `tools/` | put the views into the game's own HUD layout, make the VPK and the console commands. `CHOICES` in `build.py` holds default and possible values of every choice, for `settings.json` and for the options panel |
| `dock/dock.py`, `dock/dock.html`, `dock/art.py` | the page for a second screen, OBS or a Stream Deck: a small web server beside the game, its page, and the pictures and typefaces for it, read from the installed game |
| `dock/games.py`, `dock/games.html`, `dock/seat.py` | without the mod: one page that tells several normal games whom to watch, and the helper on each of their computers that presses the keys. See [Live matches](#live-matches) |
| `Multiwatch Lobby.bat` | custom matches on Valve's servers: `play.py lobby`, only `client.dll` changed, with VAC, folder `game-lobby`. See [Live matches](#live-matches) |
| `Multiwatch Live.bat`, `Multiwatch Seat.bat`, `live/` | live matches on servers with VAC: normal games, whose pictures Windows puts into the main one. See [Multiwatch Live](#multiwatch-live) |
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
  next match. If the game had already claimed it, nothing can take it back: the dock waits another 4 seconds and then says 504. `refused` has the number of an order that was not possible; the reason is in the
  state (`said`, the words of the last notice), which the game writes before the answer. Answers of the server: 200, 409 (not possible), 503 (no match on the screen), 504 (begun, but not
  done yet: the game hangs).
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
- **`-insecure`**: `play.py` adds it for replays and for a match on this PC, and leaves it out for custom matches on Valve's servers. The patched client itself
  starts either way (until 29 December 2026 it refused to start without `-insecure`).
- **Spectators only** (`spectating`, asked in every frame): `mw_blocked` is 0 only while this game's own player is in the spectator team (team 1). On a playing
  team (2, 3), before a team is chosen (0) and without a player there is no extra picture, no sound and no camera of ours. No option changes that, and a new
  kind of seat stays locked out until somebody adds it here. The HUD class `joined_team` is there once a team or the spectator slot has been chosen, and in
  replays; before that the views would cover the choice.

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
- `mw_lookup` corrects what the main picture leaves out. For the main view alone the graphics card decides which parts of the map are hidden behind others
  (`r_citadel_gpu_culling`): it looks them up in a small copy of the depth picture. That copy shows the whole screen, also when the main picture fills only a part of it, but
  the game looks things up as if the main picture filled the screen. So it read the wrong place, took visible walls and floors for hidden, and the sky or black showed. The
  size it hands to the graphics card is now multiplied by the share of the screen the main picture has. The monitor panels do not use this lookup and never had holes, and a main
  picture in full size is not touched. Measured on 30 December 2026 in a paused replay, the same picture each time, with "nothing is left out" as the measure: without
  the correction up to 2.8 % of the main picture was wrong with one large and two small pictures and up to 2.5 % side by side; with it at most 0.4 %,
  no more than between two equal pictures. The same with no scaling, FSR 1, 2, 3 and DLSS and with 40 to 100 % render quality. Not seen in a live match yet. With FSR 1
  `mw_widen` switches the scaling of the main picture off, so there the render quality has to be taken out of the size again (`larger`).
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
- The bars of guardians, walkers and the mid-boss under the clock are hidden in a split screen as delivered (`objectives`, for all scenes or one of them).
- The game's minimap is moved into the last part, or into the main view when that is larger. Its messages stay in the main picture.
- Between the portraits the game shows the bosses and the mid-boss (`hud_team_objective_health`: `BOSS` in the script). The name and the buttons of a view whose middle is
  there go below that display, and the notice below them. Above a view of half the height the display is shown at 75 %, because they would otherwise reach the crosshair.
  Containers without a boss have the height 0, but still a place.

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

Two bytes: two hidden settings start as 1. Without `citadel_always_transmit_abilities` a match tells a spectator the cooldowns of the player in the main view only.
Without `citadel_match_intro_force_enabled` a match without a lobby has no countdown: its clock starts when the first person joins.
Used only when this copy hosts a match.

## engine2.dll

The game keeps the user's settings and keys also in two files that Steam Cloud shares with the normal game (`userdata/<id>/1422450/remote/cfg`). A test copy without this
patch had overwritten them. Four checks "is this a dedicated server?" now always take the way without the cloud. **Never quit a copy without this patch
normally** (an unpatched copy for recording: end the process). The game for lobbies has no patched `engine2.dll`. So `play.py` gives it no settings folder of its
own: it reads and writes the same settings as the normal game, and nothing old can replace something newer. The game still refreshes two small files of its own there, `cached_hero_builds.kv3` and
`voice_ban.dt`, as it does at every normal start.

## Live matches

- **Broadcasts.** The game can play a live match as a broadcast: `playcast "<address>"` reads it from Valve's content servers, about a minute
  behind the match (57 seconds on 29 December 2026; Valve itself holds back about 30 of them).
  No game server is involved, so there is no VAC and `-insecure` can stay on. Tested with two matches of 24 December 2026 (servers on version 6959, this copy on 6957):
  a normal one with all twelve players, and Street Brawl with 20 items per player. When the match ends, the views close by themselves.
  Only open addresses on Valve's own hosts (`*.steamcontent.com`).
- The game's Watch list opens the broadcast too.
- **Servers with VAC**, so also normal custom lobbies, refuse `-insecure`. Tried on 27 December 2026 with untouched program files in a lobby of our own on a
  Valve server: connected, then `NETWORK_DISCONNECT_KICKED_INSECURECLIENT` ("Secure host does not allow insecure connection").
- **`Multiwatch Lobby.bat`** (`play.py lobby`) starts the changed `client.dll` without `-insecure`, openly: nothing hides the file or answers for it. If Valve
  refuses it one day, that is the end of this way; do not look for one around it. Folder `game-lobby`, all other program files are Valve's own.
  Tried on 29 December 2026 with a test account made for this, in a private lobby of our own: a Valve server that calls itself `secure` accepted it, and it stayed
  over five minutes, on a team with twelve bots. No message about signatures, integrity or VAC in the log. Four views at once worked in the same process in a
  replay (43 to 45 frames per second at 4K), the dock too.
  The same evening in the spectator slot of two such matches (one guest and eleven bots as players, 13 minutes together): up to six live views at once, no
  kick, and nothing about signatures, integrity or VAC in the log until the game was closed. Frames per second at 4K: two views 119 (limited to 120), three
  74 to 84, six 51 and 65. Next and previous player, swap, sound, select, add and close did what they should. Not checked: whether the sound really came from
  the other player (only the dock's state was read), a whole match, several guests, and whether a ban comes later.
  Again on 30 December 2026 (one guest, eleven bots, a whole match of 29:47), now with the team names, saved cameras and looks per scene: names in their colours and places, Tab in the split, a
  camera saved, named and switched to, options window, each arrangement; the main view with all its surfaces for six players in turn. Frames per second at 4K: two views 117 to 129,
  one large and two small 110, six 58 to 79. No kick. Four faults showed only there and are corrected: the ping over the name, the sign for muted sound over the name, a saved
  camera that stayed with the player now and then, and the next point. Bad lines ("Cannot process snapshot tick", ping up to 1500) came from Wi-Fi: the way to the router alone took 2 to 152 ms.
  A lobby without a person on a team cannot start ("There are no players in this match"), and who leaves a running match cannot come back into another seat.
  In a [separate test with Multiwatch in the first spectator slot](../tests/panorama_probe/README.md#valve-hosted-spectator-test), the custom lobby accepted the
  spectator and a human player. At match start the client reported the same disconnect immediately after the server challenge. The game stayed open.
- **What colours the whole picture.** The game's `CCitadelGameStatePostProcessingController` fades six effects in and out (`postprocessing/gamestate/`: killed, black, doorman_hotel_victim,
  blinded, drifter_darkness_caster, match_intro), and they lie over every picture of a frame. So all views turned grey when the player in the main view died. While other views are open,
  `mw_frame` empties the first five lists of events (`game_effects`), which means that the main view stays in colour then too; with the main view alone everything is as the game has it.
- **A normal game has no second view of its own** (version 6965). `record` is a cheat command, and only Valve's relay records by itself.
  `client.dll` makes two kinds of extra view: one for menus and portraits, and the world panel `CitadelMonitorPanel`, whose camera is tied to the hero of
  the game itself; a spectator has none. That panel is what this mod points at other players. Split-screen users are limited to one by a constant. The instant replay moves the main view back in time and adds none.
  More models or other values do not change that (looked at twice, independently, on 29 December 2026): a spectator gets all twelve players from the server anyway,
  with their models loaded (`citadel_use_pvs_for_players` is false). What is missing is a second camera with its own picture of the world, and only `client.dll`
  makes one. So neither a `.vpk` nor `gameinfo.gi` can add a view. A `.vpk` can bring the whole interface, choose the seat and change the player.
- **So one normal game per view.** Their observer commands are no cheats: `citadel_spectate_topbar_player 1` to `12` (the portraits from left to right),
  `spec_next`, `spec_prev`, `spec_mode`. With VAC on, the console ports (VConsole, `-netconport`) and `-concommandpipe` stay closed, Valve only opens them with
  `-insecure`. A key list loaded with `+exec` and key presses from another program, as a Stream Deck sends them, do work. The game ignores window messages
  while another window is in front, and needs about 0.7 seconds after it has come to the front.
- **`dock/seat.py`** runs beside such a game. It writes the key list (`citadel/cfg/multiwatch_observer.cfg`; its only change to the installation) and presses one key
  per order, only when the window in front belongs to `deadlock.exe`. The keys type no characters and are free in the game. Every connection starts with a
  fresh number; the order comes back with an HMAC of number and order, so nobody can repeat an overheard order. Its key is made slowly from the common password
  (PBKDF2), against guessing at home. After a wrong password nothing from that computer counts for a second, and all of one order has three seconds. Without a password
  it listens on the own computer only. It knows 15 orders and `hello`; nothing it receives ever becomes a command or a path. Known limits: somebody who can change
  the traffic on the way could send an order to another of the games or fake an answer (the seal does not name the computer, answers have none), and a window
  that comes to the front within the 50 ms of a press gets the rest of that key.
- **`dock/games.py`** asks every seat once a second and has the same web rules as `dock.py`. The page's buttons send POST: for a plain GET a browser does not say
  where it comes from, and then the cookie of a tablet does not count for orders. The green number is the last order from this page. The game does
  not report whom it really shows.
- **A server of our own** (`-dedicated -insecure`): it refuses guests without a lobby (`NETWORK_DISCONNECT_REJECT_NOLOBBY`) unless `-allow_no_lobby_connect` is set.
  Tried on 27 December 2026 (version 6965, untouched server files, `sv_lan 1`, twelve bots) with this copy and with a normal game, each in a spectator slot: no delay,
  windows, split screen, buttons, options and free camera work. Before a seat is chosen there are no extra views.
- **`match.py`** (`Multiwatch Match.bat`) starts such a server from the second folder, with a new password each time, and then the observer's game. It ends the server when it
  ends itself. The interface takes the seat with the game's own **Spectate** button, only while no team is chosen. Measured on 29 December 2026 with twelve bots:
  - Phases after the first guest: 5 seconds of intro, 60 of `PreGameWait` (`citadel_pregame_wait_duration`), then the clock starts.
    A connected player without a team holds it back: once until the choice after 2:19 minutes, once without any choice for 3:01.
  - `changelevel` through the remote console begins again within two seconds. Everybody stays connected. The observer's seat and views come back
    by themselves, a player chooses team and hero again. Checked with an untouched Deadlock as player: 120 frames per second, 0 ping.
  - The remote console answers on one of the computer's own addresses, not on 127.0.0.1.
  - The server drops a guest for whom too much data waits (`k_EResultLimitExceeded`, `NETWORK_DISCONNECT_OVERFLOW`). It happened once with Deadlock's own limit of 512 KB, when
    the computer had almost no memory left. Repeated on purpose, with a restart and the observer's game frozen for four seconds: out with 64 KB, connected with the 16 MB that
    `match.py` sets (`net_option SendBufferSize`).
  - Frames per second at 2560×1440 on an RTX 5070, server on the same computer: two views side by side 95, one large and two small 78, six views 31.
- **What a server keeps back.** Only the main view's player has `m_ResourceStamina`, `m_ResourceAbility`, `m_vecConsumedComponents`, `m_nCurrencies` (unspent
  souls) and `m_flPostCastDelayEndTime`. Abilities, and with them crosshair and ammunition, come for the others only with
  `citadel_always_transmit_abilities 1` (allowed without cheats). Even then the icons of a player stay empty until the main view has been on that player
  once.
  On Valve's servers a client cannot switch that on. Measured there on 29 December 2026: the icons of an extra view are white circles until the main view has been on
  that player (0.8 seconds were enough, 0.4 not always). After that, running cooldowns go on counting, but new casts and newly learned abilities mostly show
  only after the next visit (one of Kelvin's came without, unexplained). Making the panels anew does not help. The rule, read in `server.dll` (0x83b050): an ability
  goes to its owner and to whoever has the owner in the main view, to everybody else only with that setting.
- Without `-novconsole` a game or server started with `-insecure` opens TCP port 29000 (VConsole) on every network interface, without a password.
- Bots of a local match stand still until `citadel_solo_bot_match 1` is given again after the map has loaded (`mw_bots`).

### Multiwatch Live

Normal games, with Valve's own program files, with VAC and without `-insecure`. Only `citadel/addons/pak01_dir.vpk` is ours. The extra views are pictures of other
games, which Windows puts on top.

- **Parts.** `live/live.py` runs on the main PC, `live/second.py` on every other one. Both use `game.py` (own folder `<folder>-main` or `<folder>-seat`, start),
  `link.py` (between game and program), `wire.py` (between the PCs), `browser.py` with `page/` (sending and receiving the picture) and `picture.py` (windows).
  In the game `main.js` or `seat.js` stands behind `ui/multiwatch.js` and does what `multiwatch.c` does in the changed client. `build.py` leaves everything out
  that only the changed client can do (`windows_only`).
- **From the game to the program.** The game runs with `-condebug`, and our script prints `[mwl] {...}`: the frames, the players and what lies on top, after every
  change and once a second. A line counts only if it begins like that, so nobody can fake one in the chat. Player and hero names leave the game only as hashes.
- **From the program to the game.** The script of a seat runs `exec multiwatch_order` ten times a second, and the program replaces that file
  (`citadel_spectate_topbar_player` and a number). This also works while another window is in front, and takes 0.1 to 0.2 seconds. The seat presses the game's own
  **Spectate** button when it is there.
- **The picture.** Edge or Chrome, as a window of its own with an empty profile, captures the window of the game (`getDisplayMedia`, chosen by title and then checked
  against the window's handle) and sends it with WebRTC (H264, 60 per second, 40 Mbit/s at most, only inside the network) to one page on the main PC. DWM thumbnails of
  parts of that page lie over the frames, in windows that let the mouse through. Both pages open before the game, because they take the focus.
- **A picture shows only if** the other game is in the same match (hashes of heroes and names), shows the wanted player since 0.25 seconds, sent a report within 3
  seconds and a new picture within one second, and if no other window and no menu lies over the frame.
- **Between the PCs.** The main PC listens on port 29170, the others connect. Every message in both directions carries an HMAC-SHA256 made with the code (60 bits),
  a fresh number and a counter. Messages are not encrypted: in the network one can see the numbers of the chosen portraits and the hashes. Pictures are encrypted.
- **Measured** on 29 December 2026 on one PC (RTX 5070) with two games and two servers of our own: 0.056 seconds from window to window (95 % below 0.066), 57
  pictures per second at 1752×1080; the right picture 0.46 to 0.59 seconds after choosing another player; the main game at 118 to 120 frames per second. Cable
  pulled: picture gone after 1.1 seconds, back 0.1 to 0.7 seconds after the connection. Other game frozen: gone within 3 seconds, back after 0.6.
- **VAC.** Before the test all 110 program files of both folders were the same as Valve's. A game with this interface played four minutes on a Valve server (private lobby of
  our own, one player and bots): no kick, 119 frames per second. Not tested: a spectator slot in a match there, two PCs, more than one seat with real games, OBS.
- **Two games on one PC.** Deadlock's lock (`citadel_singleton_mutex`) counts per Windows session, and `-allowmultiple` works only with `-insecure`, so for tests the second game
  ran like that on another server of our own. Not tried: a second Windows session ("child session"). It would need a second Windows user, because Steam runs once per user, and
  a second Steam account. TcNo Account Switcher closes Steam and signs in with another account, so there is never more than one.
- One Steam account can have one connection to a server. That is why one account cannot watch the same match twice.
- Windows cannot put a picture over a game in exclusive full screen, so `game.py` turns that off in the copy of the settings.
- `live.json` keeps address and code, `citadel/cfg/multiwatch_window.txt` the choices of the last session, as in the other version.
- Tests: `tests/test_live.py`, without the game.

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

## Scenes, looks, cameras and orders

- What the user calls a **scene** is a `setup` in the code: an entry of the list `setups` in `settings.json` and, as soon as somebody changes one in the game, of the saved line in
  `cfg/multiwatch_window.txt`: `name`, `key`, `split`, `tiles`, `sound`, `look`, and one entry in `views` for every picture, the main view first, with `player` (portrait from the left,
  0 = whoever is there), `place` (`"x y width"`), `camera` (`"#3"` = saved camera 3, or `"x y z pitch yaw"`) and `look`. `SETUPS` in `build.py` holds the possible values.
- A **look** is 20 names: everything in `show`, and `hud`, `border`, `border_color`, `shadow` and `box`. It has three levels: all scenes (`window` and `show`), the scene, the view. A scene
  and a view hold only what was chosen for them. That stays their own whatever is chosen for the level above; choosing the value of the level above gives it up. `options.seen(view, name)` gives
  the value that counts, `options.valueAt(scope, name)` what a page shows for a level, `options.owns(scope, name)` whether it has one of its own there (the marks),
  `options.decide(scope, name, value)` changes it there, and `options.resetLook(scope)` gives up everything of its own.
- A **saved camera** is an entry of `cameras`: `number`, `name`, `key`, `at`. Every way to put a camera somewhere goes through one function in `ui/multiwatch.js`, which sets the attributes
  `mw_free` and `mw_goto` of a view (in this order: a picture drawn in between would put the camera back to the player), or `spec_mode 4` and `spec_goto` for the main view. The native part takes a new place in every frame if it gets one. So a **camera path** later only has to
  call that function over and over with places between its points; a path would be a second kind of source next to `#3`.
- Keys, console commands, buttons and the dock all end in `obey(text)` or in the same functions behind it. K is the view (0 = main view; without K the active one), and people see it as K + 1.
  N is the portrait from the left (1 to 12), the scene or the camera. An order has at most four words. As an address: `/do/player/7/2`.
  - Scenes: `setup N`, `setup next`, `setup previous`, `setup save`, `setup update [N]` (without N the one in use), `setup delete N`,
    `setupname N [HEX]`.
  - Layout: `windows`, `split`, `tiles`, `layout windows|equal|main`, `views 0-5`, `add`, `close K`, `main K`, `select K`.
  - What a view shows: `source K 0-12|c1-c24`, `player N K`, `next`, `previous`, `free K`, `camera N K`, `camera next|previous K`, `camera save K`, `camera update N K`, `camera delete N`,
    `cameraname N [HEX]`. Without HEX a scene or a camera has no name of its own, and people see "Scene 2" or "Camera 3".
  - Looks: `look all|scene|0-5 NAME VALUE`, `style N|NAME all|scene|0-5`, `reset scene|0-5`.
  - The rest: `sound K`, `sound active`, `hud`, `clean`, `messages`, `set OPTION VALUE`, and those of the teams below.
- `look` keeps a change (`look scene items off`, `look 2 border 4`, `look all bordercolor 69e799`). `set` changes the same options quickly, for all views and only for now, as a key does.
  An order has only a to z, 0 to 9 and spaces, so names and values are written without `_` and `#`, and names that people type as UTF-8 in hexadecimal digits. Without a value a switch changes over, a
  choice goes to its next value, and a number goes to 0 or back to the last one. Views, split screen, sound and places are not among them; they have orders of
  their own. The state for the page lists all of them with their values under `options`.
- **The tab Overlay** of the page draws a small window with the same parts as the real ones (`data-part`). Every control only names its option (`data-option`,
  `data-range`, `data-pick`); the order, the address for a Stream Deck and the drawing follow from that. Border and shadow are only around windows, so the page says so while the
  screen is split.
- **The same settings are in two places on purpose** (decided on 26 December 2026): the options window in the game needs no second screen and no browser, and
  the page changes them without covering the picture. Both use the same `look`. So a new option needs an entry in `CHOICES` (`build.py`), and a control in both, in `ui/multiwatch.js` and in `dock/dock.html`. `tests/test_dock.py` compares the page with `CHOICES` and fails when a control is missing there.
- **Ready-made looks** are the list `styles` in `settings.json`: a name, and in `look` what differs from `window` and `show` there. Putting one on writes all its values into the scene (or all
  scenes, or one view), so it stays as it is; nothing is written if the level above looks like that anyway. A ready-made look is not a state of its own: the pages compare the values with each one and light the one that fits.
- **The page Start here** of the options opens by itself as soon as there is somebody to show, and `guide` is then set to off. It is behind the picture that
  the game shows at the beginning of a replay, and there when that ends. It shows the first six scenes that exist, so it follows
  changes to them.
- `obey()` gives `false` for an order with a mistake or one that is not possible, and then nothing has changed.
- A scene for certain players waits up to 5 seconds until their portraits are there. A dead player cannot be put into the main view: the scene says who it
  waits for, and stops waiting as soon as somebody chooses another player. With the sound always from the active view (`sound` -1) nothing else has to follow it.
- While the views are away (Esc menu, hidden HUD, results) keys, steering and orders rest.

## Open issues

- **White ability icons in live matches** (see "What a server keeps back"). Idea: at the start of a live match the main view goes once through all players and back, with a
  switch in the options and on the dock.
- **`mw_mainN` and `mw_insetN` in live matches.** N is the game's own player number there, not the seat in the top bar and on the dock: with the observer as
  number 1, `mw_main8` showed seat 7. It should be the seat.
- **To look at in the next live match**, because a replay does not show them: the line with the ping beside the name of the player, the sign for muted sound at its new
  place, and the name of the winner on the end screen. All three have offline tests only.

## Team names and logos

Asked for on 29 December 2026, for the options in the game and for the dock alike, and looked at in replays on 30 December. How to use it is in the README.

- Settings: group `teams`. Team 1 is amber, The Hidden King, `mw_team` 2, at the left; team 2 is sapphire, The Archmother, `mw_team` 3, at the right.
- **Where the names stand** was chosen after 144 samples of the HUD over a whole match. Above the abilities of the main view the game writes its own messages, so there the name
  stands left of the abilities (x 590 to 776, y 850 to 1015 on a screen 1080 high: never anything else there). Above the bars with the souls lies the clock, so the names stand under
  them (`MwUnderBar`), and `RejuvenatorFriendly`/`Enemy` move 16 points down. In the small HUD of an extra view the strip right above the abilities is always free.
- Our stylesheet does not reach into the game's own panels, so all names are panels of our own in `#MwFront`, placed by measuring (`placeTeams`, `showTeams`), and what changes in
  the game's panels are inline styles, given back with `null`. A logo takes the place of the game's symbol in the bar (`TeamIcon`). The game tints symbol and souls of the amber bar
  dark together (`wash-color` of their container), so with a logo the tint moves to the souls alone.
- Names use the game's `VALVEOracle`, bold, in mixed case, as the scoreboard does.
- Player and team by the abilities (`show.name_above`, off as delivered): `.MwAbove` in every extra view, `#MwAboveMain` for the main view. Logo and team beside a player's name
  (`show.team`): `.MwOfTeam`.
- In the fight for a base the title over the health bar is a picture (`patron_logo` in `objective_<n>`): `MwPatron` is laid over it, and the picture is hidden or made smaller.
- The scoreboard: nothing changes but the order, our panels go under it (`MwBoard`), and buttons and strips hide meanwhile.
- Colours: amber `#D4870C` and sapphire `#4E76C4`, as the game has them (`border_color` of a view can follow them with `team`).
- **The upper corners.** Name and team stand at the top left of the main view and at the top right of the view at the right edge (`MwRight`), where the game has its number of
  spectators (`spectator_count`, hidden meanwhile). With frame rate and ping switched on the game writes `frame_time_label` and, in live matches only, `net_basic_ping` into the right
  corner. `rates()` measures how far they reach down, and the names in both corners go below them.
- End of a match: `nameWinner` changes the variable `team_name` of `CitadelHudMatchEnd` (`TeamResultsTop`), and only if the text there is the game's name for that team.
- An order from the dock can only have a to z, digits and spaces. So `/do/team/1/<name>` has the name as UTF-8 in hexadecimal digits, and `/do/logo/1/<number>` the number
  of the picture (`logos.number`). Without the third word the name or the logo is taken away.
- Logos: `tools/logos.py` takes PNG files with 8 bits each for red, green, blue and transparency, up to 512 pixels, keeps only the picture, and puts the header of one
  of the game's own pictures in front of it. `build()` packs them at every start, and the script gets the list as `about.logos`. The dock page makes other pictures fit, and new ones
  are dimmed there until the next start.

Seen after the live match of 30 December 2026: both team pages and the scoreboard with the names of the teams. Not seen yet: the name of the winner on the end screen of a live match.
A replay always says "Victory", also with a free camera. There a view in a window can cover a part of that word (scene "One window").
- **The main menu and the pages after a match** are a window of the game of their own (`dashboard.vxml`), which the script of the views cannot reach. `menu()` in `build.py` adds a second
  small script to that layout, `ui/menu.js`. It lies in wait for `Team1Screen`, `Team2Screen` and `ScoreboardScreen` and puts name and logo where the game has "The Hidden King" or "The
  Archmother", in the colour of the team. It starts with the names of `settings.json`. A console command is heard in all windows of the interface, so new names reach it that way.
- **The notice that this is the observer version** stands beside the logo of the game, in the main menu and in the Esc menu: `notice()` in `build.py`, in the layout `citadel_client_status`.
  That is a third window, above game and menu, and `muted()` gives the game's sign for muted sound a place below the names there (`#MutedPanel`). The game shows it at the top left
  as long as its window is not in front, which is normal while somebody works on the dock page.
- If an update of the game changes one of these layouts, the start script names the part that is missing, and everything else works.
- For development: `MW_DEV_MENU=<script file>` is for `ui/menu.js` what `MW_DEV` is for the other scripts.

Not done: the page of a custom match before it starts (`#Citadel_Team1_Name`, `#Citadel_Team2_Name`); the names of the patrons in kill messages and captions stay, because there they are the
units. Idea: a new logo without a restart, if the game loads a loose file.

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
