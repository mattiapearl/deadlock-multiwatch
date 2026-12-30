# Live spectator camera tests on Deadlock 6965

**One live spectator slot rendered two independent cameras in a private local match with twelve bots.** The Multiwatch HUD and modified `client.dll` worked with the original engine and server. A [separate hosted test](#valve-hosted-spectator-test) ended during connection, before any match view opened.

![Multiwatch in a live local observer slot](multiwatch-seat.png)

## Valve-hosted spectator test

On 27 December 2026 the full Multiwatch build ran in a separate folder with `-insecure -novconsole`. The process loaded the Multiwatch copies of `client.dll`, `engine2.dll` and `server.dll`. The custom match used France, Normal mode, Easy Bots, Visible Only to Players and Cheats Disabled. One human player joined The Hidden King. The Multiwatch account occupied the first Spectators slot. Both accounts readied up and the host selected Start Match.

The UI showed Connecting to Server and then Match in Progress with a rejoin option. The game stayed open. The following entries are from the `[Client]` channel. The server identifier and two localization messages are omitted.

```text
12/27 18:58:27 [Client] Received S2C_CHALLENGE [0 auth 3] from [redacted]
12/27 18:58:27 [Client] Disconnected from server: NETWORK_DISCONNECT_KICKED_INSECURECLIENT (Secure host does not allow insecure connection.)
```

The spectator slot worked in the pre-match lobby. The connection ended before the observer could enter the live world, so the hosted run yielded no PiP frames. The client reported the connection mode as the reason. This test cannot establish how the host would handle the modified DLL independently of that mode. The later full sign-on in the log belongs to the local hideout.

The Multiwatch launcher supplies `-insecure`. The current native build separately requires it on startup. The eight offline startup cases exercise this decision without launching Deadlock. The camera tests exercise target selection and transforms in a stand-in game world. They do not test server admission.

## What changed the local result?

All runs used the actual Spectate choice, one client, the same video settings and a private local server. The game used isolated asset search paths. The original Valve and customized rendering settings were tested separately. The two stock runs used the Panorama diagnostic HUD. The three modified runs used the Multiwatch HUD with a small test driver, one inset and the opening guide disabled.

| Programs and rendering configuration | Result |
|---|---|
| Stock binaries, customized gameinfo | All four monitors showed only their backing colors |
| Stock binaries, Valve gameinfo defaults | Same result in [the captured slot](stock-seat.png) |
| Existing Multiwatch build, customized gameinfo | Two live views with independent targets |
| Only client.dll modified, Valve gameinfo defaults | Two live views with independent targets |
| Same client-only test with an additional local ability setting requested | Two live views. Inset ability icons still had gaps |

The client-only test used the same isolated gameinfo file as the second stock test. Engine and server binaries matched Steam. All modified runs completed the test sequence before the harness ended the client. No fatal error, uncaught script exception or assertion appeared in their logs. These are brief functional checks. They do not measure extended stability, verify cooldown accuracy or establish secure lobby compatibility.

## Changing one view at a time

The first two columns are positions on the top bar. The last two columns are controller slots reported in the client-only run. The spectator occupies a slot too.

| Main portrait | Inset portrait | Main slot | Inset slot | Check |
|---|---|---|---|---|
| 1 | 7 | 4 | 9 | [A, McGinnis in the inset](client-A.png) |
| 1 | 8 | 4 | 12 | [B, only the inset changes to Seven](client-B.png) |
| 6 | 8 | 7 | 12 | [C, only the main view changes](client-C.png) |
| 8 | 8 | 12 | 12 | Same hero in both views as a visual reference |
| 8 | 7 | 12 | 9 | Move the inset back to McGinnis |

The modified client supplies the camera for each panel. The UI submits its selected player through `mw_want`. Stock Panorama can draw the layout but the tested attributes did not attach a second player camera. Being able to switch the main view gives no control over which world view a particular panel draws.

The stock-server test showed white circles for some ability slots until the main camera visited the hero. A separate local run requested `citadel_always_transmit_abilities 1` through the server config. It did not reliably resolve those blanks. There was no readback confirming whether that setting took effect. World rendering and availability of specific HUD data are separate checks.

For the local modified build, `modified-seat.js` is a test-only script appended through the existing `MW_DEV` build option. It waits for the joined spectator state, reads controller slots from portraits and exercises the UI's regular request handler. It never writes the observed camera identity. `python tests/panorama_probe/verify_seat.py <run-folder>` checks the driver trace in `local.log` and full-window captures `A.png` through `E.png` for correct targets, viewport bounds and changing pixels. It does not replace visually checking the hero identities.

## Earlier replay check

Both monitor panels showed only their backing colors in a stock-client replay. Switching the main observer target worked.

![Player 1 selected, requesting 1 and 7](sample-A.png)
![Player 7 selected, requesting 1 and 7](sample-B.png)
![Player 7 selected, requesting 7 and 1 while testing the teammate control](sample-D.png)

The center is the main game view. The labels show requested players. The blue and purple backgrounds are part of the test container. Each image is a direct window capture of the first row, without the scoreboard or replay controls.

### Replay evidence

I read 452 Citadel and 24 Core Panorama layouts from the installed game. The stock `hud_player_cam` layout contains `HudPlayerCam` and `HudPlayerCamMonitor`. Its attributes describe drawing options. None identifies a player. The six shipped Panorama scripts in the main Citadel and Core packages cover asynchronous helpers and postgame UI. I found no observer binding there.

I ran a short local replay in a separate folder with a diagnostic HUD. SHA-256 hashes for `deadlock.exe`, `engine2.dll` and `client.dll` matched the Steam installation. The regular Multiwatch renderer was absent.

| Interface | Observation |
| --- | --- |
| `CitadelMonitorPanel` | Two instances created with `$.CreatePanel` and two with `$.CreatePanelWithProperties` reported visible and ready at 320 × 180. Their exposed JavaScript properties matched a generic panel. There was no visible player or entity setter. |
| `HudPlayerCam` and `HudPlayerCamMonitor` | Panorama rejected both names through the JS factory. A separate menu check also rejected both as unrecognized panel types in HUD markup. |
| `GameMonitorPanel` | Panel creation failed. |
| `CitadelScenePanel` | Panorama created the panel and exposed six additional methods, including `LerpToCameraEntity`. All ten uses in the shipped layouts reference a menu scene and its named camera. I found no documented binding to an active match player. |
| `citadel_spectate_topbar_player` | The top bar's `SpectatorTarget` followed the main selection. The command accepts a portrait number. I found no parameter for a second viewport. |

The probe changed the main target, then reversed the two panels' experimental player attributes while keeping the main target fixed. These attributes are guesses. Storing an attribute says nothing about whether the renderer consumes it.

| Sample | Intended left / right | Main target reported by the HUD | Pixels different from the backing across all four panels |
| --- | --- | --- | --- |
| A | 1 / 7 | 1 of 12 | 0 / 230,400 |
| B | 1 / 7 | 7 of 12 | 0 / 230,400 |
| C | 7 / 1 | 7 of 12 | 0 / 230,400 |
| D, teammate key 2 held | 7 / 1 | 7 of 12 | 0 / 230,400 |
| E, free camera | 7 / 1 | No target | 0 / 230,400 |

The first two samples occurred during the match intro. Later samples included normal observer HUD and free camera. The teammate command was dispatched during D and released before E. The HUD did not report a separate teammate target. The menu scene control showed a mostly solid background with some dark marks, so it did not establish a working second world camera.

The first capture attempt with ImageGrab returned an entirely black window. The [Windows Graphics Capture helper](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow) checks the window owner, captures in physical pixels and rejects nearly uniform frames. A two-color calibration window matched the expected RGB values on a 150% display. For the 1440 × 810 replay, the monitor origins reported by Panorama were (20, 159), (1100, 159), (20, 390) and (1100, 390). Each full frame was checked against a point three pixels left of each monitor, 12 pixels down. Samples A, B and D above are additional captures taken during the same phases. The offline test rechecks both top-row monitors in each saved image.

The installed `cfg/citadel_keys.lst` has five teammate-camera bindings and twelve separate top-bar bindings. Valve documents [the teammate keys](https://forums.playdeadlock.com/threads/11-21-2025-update.90383/) and [spectator controls](https://www.playdeadlock.com/cityneversleeps/). The local console log omitted the output of `find`, so I also reviewed the published [command list](https://github.com/SteamTracking/GameTracking-Deadlock/blob/master/DumpSource2/commands.txt) and [console variables](https://github.com/SteamTracking/GameTracking-Deadlock/blob/master/DumpSource2/convars.txt). Those lists can differ from the installed version. I found no supported command for selecting a target **per monitor**.

On build 6965, I also ran `dump_panorama_events` and `dump_panorama_css_properties` at startup in the isolated copy. All 110 program files matched Steam. The commands printed 93 events and 139 CSS properties. The slot-specific events in the list show tooltips or mod bonuses. The CSS property `perspective-origin` controls transforms of child panels. Neither list contained a player-to-camera binding. The event dump also omitted the working `CitadelConCommand` event, so absence from these lists cannot rule out other interfaces.

## Checking a real local spectator slot

The default package runs in replay playback only. The optional `--local-seat` package is for the isolated local bot fixture. In the two stock slot runs, every panel was visible and ready at 320 × 180. Across five full captures per run, all 1,152,000 monitored pixels per run matched their backing colors.

Select **Spectate** on the team screen. The first version dispatched the join event but the client stayed on team selection until the button was clicked. The current diagnostic waits for that choice. `TeamSpectator` appeared even before joining, so the test also requires `joined_team` and `spec_mode`. It excludes playback, playing-team markers and a local player card. A previously joined session cannot arm it. These are UI observations and do not authenticate a server or grant access.

The top row creates two monitors at runtime. The bottom row uses the same `MwView` and `CitadelMonitorPanel` nesting as the working Multiwatch layout, loaded before the team choice. This comparison checks whether loading the monitor alongside the rest of the HUD changes the result. The blue and purple backgrounds, requested targets and main camera sequence match the replay check.

Keep the local package out of Steam and other sessions. It activates local bots and changes the camera automatically after the spectator joins. Building it alone neither starts a match nor installs anything.

## Rechecking another build

Run from the repository root with a new output directory. This only builds a diagnostic VPK. It does not install it or launch the game.

```powershell
python tests/panorama_probe/package.py "C:\Program Files (x86)\Steam\steamapps\common\Deadlock\game" build\panorama-check
python -m pytest -q tests/test_panorama_probe.py
```

Use the diagnostic only in a separate local replay test folder with unchanged programs and `-insecure -novconsole`. The script logs `[MW-Panorama]` messages, tests the main camera, teammate key and free camera during replay playback, and hides its panels after about 14 seconds.

For capture, build once with Visual Studio C++ and the Windows SDK. Pass the isolated test PID to the Python wrapper. The optional region below matches the upper row for a borderless 1440 × 810 game window. Output files must be new. The wrapper requires Pillow.

```powershell
tests\panorama_probe\compile_capture.bat
python tests/panorama_probe/capture.py $gamePid build/panel-check/frame.png
python tests/panorama_probe/capture.py $gamePid build/panel-check/band.png --region 15 135 1410 213
```

## What would establish independent targeting?

The missing operation is to associate a spectator's secondary world view with a player and send its output to a specific monitor. A useful test for an engine interface would keep the main view on 7, follow 1 in an inset, then retarget the inset to 2 while 7 stays in view. Both cameras must show motion from the same live match, and the inset must go away when the account leaves the spectator slot. The existing top-bar command has no argument identifying an inset.

Keep unsupported types out of the required HUD XML. On this build, placing the player-camera tags there prevented HUD loading in the test copy and triggered Steam's content warning. The included script uses runtime creation with error handling instead.
