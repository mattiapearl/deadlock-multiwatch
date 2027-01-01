# Multiwatch: several players' views at once in Deadlock

Watch up to 6 split views on the same screen. 
Every view is editable with settings, can be programmed and controlled from inside the game via mouse or keybinds, or from outside via the control panel. 
It works in replays, in broadcasts and in a spectator slot of a [live match](#live-matches), on Valve's servers or on your own.

For casters and producers: [scenes](#scenes) bring back a whole picture with one key, any view can be flown with a [free camera](#free-camera-and-sound) or stand at
a [saved camera](#saved-cameras) (THIS is meant to be expanded with cravvn project in the future, so paths and similar things aren't out of the picture), the sound can come from any view, and a [page for a second screen, OBS or a Stream Deck](#dock-second-screen-obs-stream-deck) does all of this from outside the game.

**It is a changed version of the game for observers only.** It works in a spectator slot and in replays; in a player slot it does nothing.

[![Switching scenes and editing team names and logos from the dock](docs/switching.webp)](docs/switching.mp4)

*52 seconds of a replay using the [dock](#dock-second-screen-obs-stream-deck) on the left: one window, side by side, one large and two small, a whole team, two saved cameras, the options, team names and a logo. Poteto fps but times are rough and ram is expensive - performance is actually very good and works better than o(x). Can check the full quality one on youtube* see [Frame rate](#frame-rate).

![Split screen with two players: Vyper on the left, The Doorman on the right](docs/split.jpg)

![Three windows on top of the main view of Vyper: Rem, Dynamo and The Doorman](docs/windows.jpg)

What happens behind the pictures: [How it works](#how-it-works).

## Start

You need Windows and a Steam install of Deadlock.

| What you're watching | Run |
|---|---|
| A replay or a broadcast | `Multiwatch.bat` |
| A [custom lobby on Valve's servers](#custom-matches-on-valves-servers) | `Multiwatch Lobby.bat` (read the VAC warning first) |
| A match on [your own server](#your-own-server-without-vac), e.g. at a LAN | `Multiwatch Match.bat` |

For a first run, grab a replay.

1. On GitHub, click **Code → Download ZIP**. Right-click the ZIP and choose **Extract All**.
2. Close Deadlock and double-click **`Multiwatch.bat`** in the extracted folder. If Windows hides file extensions, look for *Multiwatch* with the two gears.
3. The script launches Steam if needed, then Deadlock. Give it an extra minute the first time. If you land on the [Python download page](https://www.python.org/downloads/), install Python 3.10 or newer and run the script again.
4. In Deadlock, go to **Profile → Match History → Replay → Watch Replay**. A second view opens alongside **Start here**. Pick a scene and a look.

![Start here with six scenes, three HUD presets and the main keybinds](docs/start.jpg)

Press **J** for the cursor, **O** for [options](#options) and **V** to hide or show the extra views.

| To watch | Scene | Suggested look |
|---|---|---|
| A second player in a corner | **F6** One window | Simple |
| Both sides of a 1v1 | **F8** Side by side | Full |
| A fight from three POVs | **F9** One large, two small | Simple |
| All six players on a team | **F10** Left team or **F11** Right team | Simple |
| A stream or recording | Any scene | Stream |
| Just the main view | **F5** Main view only | |

You can [pick a look](#overlay) for the whole scene or tweak each view separately.

- **Simple** shows the player's name, health, abilities and respawn timer.
- **Full** (default) adds level, souls, items, buffs, debuffs, crosshair, stamina and cast bars.
- **Stream** gives you the full HUD with a team-coloured border and hides the spectator box.

### If something does not work

| Problem | What to do |
|---|---|
| Windows warns you about the script | The scripts are unsigned. If you trust the download, choose **Run** or **More info → Run anyway**. |
| "Deadlock was not found" | Set `game` in [settings.json](#settings-file) to Deadlock's `game` folder. |
| "This version of Deadlock does not fit the mod yet" | Multiwatch needs an update for this Deadlock build. The launcher left your files alone. |
| No second view | Make sure you launched Multiwatch and you're watching a replay, a broadcast or a [live match](#live-matches) as a spectator. Press **V**. |
| Clicks do nothing or switch players in the main view | Press **J** to enable the cursor. |
| The game stutters | Try fewer or smaller views. See [Frame rate](#frame-rate). |

**To play a match**, close Multiwatch and launch Deadlock from Steam as usual. The observer build can't join normal matches.

### More ways to start

If you already have a `.dem` file, drag it onto `Multiwatch.bat` to open it directly.

To use the command line, open the Multiwatch folder in File Explorer, type `cmd` in the address bar and press Enter.

| Command | What it does |
|---|---|
| `Multiwatch.bat` | Launches Multiwatch |
| `Multiwatch.bat 123456789` | Opens a downloaded replay by match ID |
| `Multiwatch.bat update` | Updates the observer copy without launching the game |
| `Multiwatch.bat remove` | **Deletes both Multiwatch copies**, including their local settings and any replays downloaded in them |
| `"Multiwatch Lobby.bat"` | Launches the [custom lobby build](#custom-matches-on-valves-servers) |
| `"Multiwatch Match.bat"` | Hosts a [local match](#your-own-server-without-vac) and joins as a spectator |

#### Updating Multiwatch

Extract the new ZIP over the old folder. Your in-game settings carry over, but the ZIP **overwrites `settings.json`**. Back it up first if you've edited it.

If you use Git, run `git clone https://github.com/mattiapearl/deadlock-multiwatch.git` once, then `git pull` for updates.

#### Where the files go

Multiwatch leaves your Deadlock installation alone. It keeps about 650 MB of files in its own `game` folder and reads the rest from Steam's copy. If Multiwatch is on a different drive, the launcher uses `deadlock-multiwatch` on Deadlock's drive instead. The lobby build has its own `game-lobby` folder alongside it.

After a Deadlock update, the launcher refreshes the copy the next time you run it. If the new version isn't supported yet, it stops before changing anything.

The regular observer build copies your Deadlock settings and keybinds. Changes stay local to that copy. The only thing Deadlock still updates in Steam Cloud is your hero build list.

**`Multiwatch Lobby.bat` uses your regular Deadlock settings and keybinds directly.** Anything you rebind there also changes in your normal game.

## In the game

Look for **Multiwatch observer version, for spectators only** next to the Deadlock logo in the main menu or the Esc menu. If it's missing, you're running regular Deadlock.

If both views show the same player at first, give it a second. The extra view switches as soon as another hero loads.

The main view is **1**. The others are **2–6**. Press **J** (**Enable Cursor**) and hover over a view to bring up its controls in the top right. There's no title bar. Drag the view itself to move it, or drag a corner to resize it from 360 to 1600 px wide.

| Control | What it does |
|---|---|
| **Source** or the player's name | Pick one of the 12 heroes, the free camera or a [saved camera](#saved-cameras) |
| **Layout** | Choose floating windows, equal tiles or a larger main view. Use **−** and **+** to change the view count. The disk icon saves the layout to the current [scene](#scenes). |
| **Main view** | Swap this view with the main one |
| **Sound** | Listen from this view |
| **Look** | Edit this view's HUD |
| **×** | Close this view |

Click a view to select it, or press **T** to cycle through them. With the cursor up, click the button under a hero portrait to put that player in the selected view. Right-click to open them in a new one.

| Key | Action |
|---|---|
| **V** | Hide or show all extra views |
| **N** | Add a view |
| **L** | Switch between windows and split screen |
| **T** | Select the next view |
| **.** / **,** | Next / previous player in the selected view |
| **Numpad 1–9, 0, −, +** | Pick a player by portrait, left to right |
| **X** | Swap the selected view with the main view |
| **F** | Switch between free cam and player POV |
| **E** | Switch audio between the selected view and the main view |
| **F5**, **F6**, **F8–F11** | Load a [scene](#scenes) |
| **H** | Toggle the small HUDs |
| **O** | Open or close options |

The number row above the letters still controls the main view. Clicking outside the windows also cycles the main view to the next player.

**Tab** opens the full scoreboard over your layout. The shop and menus hide the extra views until you close them. Multiwatch ignores keybinds while you're typing in chat.

<details>
<summary>Console commands and custom binds</summary>

Use these in the console or with `bind`.

| Group | Commands |
|---|---|
| Views | `mw_toggle`, `mw_add`, `mw_split`, `mw_select`, `mw_swap`, `mw_off` |
| Players | `mw_next`, `mw_prev`, `mw_inset1` … `mw_inset24` (selected view), `mw_main1` … `mw_main24` (main view) |
| Camera and audio | `mw_camera`, `mw_sound` |
| HUD and options | `mw_hud`, `mw_clean`, `mw_messages`, `mw_options` |
| Scenes | `mw_setup1` … `mw_setup12`, `mw_setup_next`, `mw_setup_prev`, `mw_setup_save` |
| Saved cameras | `mw_camera1` … `mw_camera24`, `mw_camera_next`, `mw_camera_prev`, `mw_camera_save` |
| Teams | `mw_swap_teams` |

</details>

## Scenes

A scene saves your layout, cameras, HUDs and audio source. You could have **F9** follow the fight in the main view, keep Vyper in one window and show a fixed shot of the shrine in the other.

![Scenes with layout previews, names, keybinds and sources for each view](docs/setups.jpg)

Open **Options → Scenes** and click a preview, or load one of the [default scenes](#start) with its keybind.

- Pick a layout and the number of views.
- For each view, keep the current player, pick a portrait slot or use a [saved camera](#saved-cameras). If Vyper is third from the left, saving her slot gives you whoever's third in the next match.
- Choose one view for audio or let it follow the active view.
- Set up the HUDs under [Overlay](#overlay).

Mid-match changes mark the scene as edited. Click the **disk** to save, the **scene** to revert or **+** to save a new scene (up to 12). Click the name or keybind to edit it.

Load the scene once at the start of each match to assign its players and cameras. Under **Settings** you can also bind next scene, previous scene and **clean picture**, which hides the view labels and buttons.

## Saved cameras

You can save up to 24 angles and use them in any view, including the main one. They're tied to the map, so the same shot works across matches and replays until Valve moves something.

1. Select a view, press **F** and fly to the angle you want.
2. Click **+** in **Source** or **Options → Cameras**. Multiwatch assigns the next free number. You can give it a name and a keybind.
3. Recall it from **Source**, the [dock](#dock-second-screen-obs-stream-deck) or its keybind. You can also assign it to a view in a [scene](#scenes).

![The dock's Cameras tab with view 3 using saved camera 1](docs/cameras.jpg)

A saved camera stays put. To adjust it, press **F**, line up the shot and click the **disk** next to its number. Click a hero to follow them again.

**Settings** has keybinds for cycling through cameras and saving the current angle without opening a menu.

## Free camera and sound

![Free cam above the shrine with Vyper's POV in a window](docs/free-camera.jpg)

**F** switches the selected view between player POV and free cam. Each camera stays where you leave it. Park one over a fight, press **T** and fly the next one down a lane.

| Control | Action |
|---|---|
| Mouse | Look around. If the cursor is visible (**J**), hold right-click. |
| **W A S D** | Fly |
| **Shift** / **Ctrl** | Up / down |
| Mouse wheel | Adjust speed in an extra view |
| **Space** | Next player |

The main view uses Deadlock's **Fly Cam**. Extra views use the same controls, mouse settings and base speed (`citadel_observer_roaming_speed`). When you fly an extra camera, your mouse and movement keys only control that camera. Opening chat or the console stops the camera.

You hear one view at a time. **E** switches audio to the selected view, including the hits that player lands and takes. Press it again to hear the main view. For automatic switching, set audio to follow the active view in **Options → Scenes**.

**If clicking the dock cuts the audio**, enable **Play sound in background** in Deadlock's sound settings. Otherwise the game mutes when it loses focus and shows a crossed-out speaker under the first view's name.

When the player you're watching dies, Deadlock may switch the main view to someone else. Extra views stay on their players.

## Team names and logos

Open **Options → Teams** or the **Teams** tab in the [dock](#dock-second-screen-obs-stream-deck). Names can be up to 24 characters and appear under the soul totals, even in clean mode. The Hidden King appears on the left in amber and The Archmother on the right in sapphire.

![Team names and the Swap button in the dock](docs/teams.jpg)

When teams switch sides, **Swap** moves the names and logos together. Bind it under **Options → Settings → Swap the teams** or use `http://127.0.0.1:8790/do/teams/swap` on a Stream Deck.

On the Patron health bar, winner announcement and post-match screen, choose **Below** to show both names or **Instead** to replace Deadlock's name with yours. **Off** hides your custom names everywhere.

Logos are off by default. Click **+** in the dock to import an image. The dock resizes it and saves it in the mod's `logos` folder. You can also drop transparent PNGs up to 512 × 512 px there yourself. Restart the game to load new logos, then choose one to replace the team's symbol at the top of the screen.

You'll find two more options under **Overlay**, in-game and in the dock.

- **Name of the player and the team by the abilities** is off by default. It puts both names above the abilities in extra views and split screen. In a full-size main view they go to the left to leave room for game messages. If you leave the team name blank, you'll see the default name.
- **Team** shows the team's name or logo beside the player's name if you've set one.

The pre-match lobby, Esc menu player list and Patron messages keep the original names. Custom names worked in replays, in a live match and on the post-match screens. The live winner announcement still needs testing since replays just say "Victory".

## Dock: second screen, OBS, Stream Deck

With Multiwatch running, open **[http://127.0.0.1:8790/](http://127.0.0.1:8790/)** on the same PC. Control the views from there without putting menus on stream. The dock uses the portraits, artwork and fonts from your Deadlock installation.

![The dock with the current layout, scenes and both teams' portraits](docs/dock.jpg)

To switch POVs, click a view on the **Scenes** tab, then click a player or a saved camera. Changes apply immediately and the game remembers them.

| Tab | Controls |
|---|---|
| **Scenes** | Load, edit, save, rename or create a scene |
| **Overlay** | Choose all scenes, this scene or one view. Pick a preset above the preview or toggle HUD elements by clicking them in the preview or on their tiles. Border and shadow sit below the preview. The spectator box setting sits beside it. |
| **Cameras** | Load, save, rename, reposition or delete [saved cameras](#saved-cameras) |
| **Teams** | Edit or swap [team names and logos](#team-names-and-logos) |
| **Settings** | Portrait buttons, messages, startup page and frame rate |

![Overlay controls for a single view, with a HUD preview and individual toggles](docs/overlay.jpg)

If you click Haze while she's dead, the dock tells you why it can't switch the main view to her. It won't queue the switch for when she respawns.

### Connecting the dock

- **Second monitor** — Open the dock in any browser and move it to that screen.
- **Phone, tablet or another PC** — Set `password` under `dock` in [settings.json](#settings-file). Use the host PC's local IP in place of `127.0.0.1` and append `?key=` followed by the password to each URL. Windows may show a firewall prompt. **The connection is unencrypted. Only use it on a trusted local network.** Without a password the dock only accepts connections from the same PC.
- **OBS** — Go to **Docks → Custom Browser Docks** and paste the URL. Append `#overlay` to open directly on the Overlay tab. If the dock is blank after Deadlock starts, refresh it once.
- **Stream Deck** — Add a **Website** button, paste a URL from **Stream Deck addresses** at the bottom of the relevant tab and tick **GET request in background**.

| Stream Deck action | URL |
|---|---|
| Load scene 2 | `http://127.0.0.1:8790/do/setup/2` |
| Select player 7 | `http://127.0.0.1:8790/do/player/7` |
| Load camera 1 | `http://127.0.0.1:8790/do/camera/1` |
| Apply the Stream preset | `http://127.0.0.1:8790/do/style/stream` |
| Toggle items for the current scene | `http://127.0.0.1:8790/do/look/scene/items` |

The dock works in a browser. OBS and a physical Stream Deck still need testing.

## The game's spectator box

By default you get a smaller spectator box in the top right with the player's name and the team name if you've set one. The settings gear only shows when the cursor is up. Under **Options → Overlay**, you can bring back Deadlock's box or hide both. Each scene can use a different option. Split screen always uses player labels without a box.

![Compact spectator box with the player's name and team](docs/box.jpg)

## Split screen

Press **L** to switch between windows and split screen. Drag one view onto another to swap them. The main view always occupies the top-left slot, and each player only appears once.

| Views | Equal | Larger main view |
|---|---|---|
| 2 | Two halves | ⅔ main, ⅓ beside it |
| 3 | One half and two quarters | ⅔ main, two stacked beside it |
| 4 | Four quarters | ⅔ main, three stacked beside it |
| 5 | Two on top, three below | One large, one beside it, three below |
| 6 | Two rows of three | One large, five around it |

![All six players on one team in split screen](docs/split-six.jpg)

- The minimap goes in the last tile unless you've made the main view larger. Then it goes in the main view.
- Each tile uses Deadlock's usual FOV for its aspect ratio, including any `r_aspectratio` override in `gameinfo.gi`. Floating windows use a closer camera.
- The outermost player names on the top row sit in the screen corners. The name on the right replaces the spectator count.
- Objective and Mid Boss health bars are hidden so they don't cover other views. Re-enable them under **Options → Overlay → Objective bars in split screen**.
- A border width of 2 or more gives each tile a coloured outline. Anything thinner leaves a dark divider.

## Frame rate

Even a tiny window costs FPS. Deadlock still has to render the world again for that camera.

These numbers are from a replay on build 6957 at 2560 × 1440 with an RTX 5070 and uncapped FPS. The view count includes the main view.

| Views | Windows (640 px wide) | Equal split | Larger main view |
|---|---|---|---|
| 1 | 144 | | |
| 2 | 114 | 113 | 114 |
| 3 | 99 | 88 | 94 |
| 4 | 90 | 71 | 71 |
| 5 | 80 | 62 | 61 |
| 6 | 62 | 53 | 49 |

Results varied by 3–10% between two runs of the same layout. With four or more views, the GPU was the bottleneck at 90% utilisation or higher. The per-view crosshair, stamina, buffs and effect text were added after these tests. They changed FPS by about 1% with six views.

If you're dropping frames, close a view, lower the resolution or cut the draw distance with `r_farz 7000` in the replay console.

Add a third view or more and you'll get a warning, followed three seconds later by your FPS before and after the change. You'll also get a warning if you stay below 40 FPS. Hover over a button to check your current FPS.

The [dock](#dock-second-screen-obs-stream-deck) shows live FPS for each view. **≈** means the FPS for a scene is an estimate. After a few seconds with that layout and number of views, you'll see your actual FPS instead. Turn it off under **Settings → Frame rate**.

To mute the warnings, press **J** and click **Don't show again**, or go to **Options → Settings → Messages → No warnings**. **None** also hides short messages like scene names.

## Options

Press **O**, click the gear or go to **Esc → MORE VIEWS**. The Esc menu works in the hideout too, so you can set up your scenes before the match.

![MORE VIEWS under SETTINGS in the Esc menu](docs/esc-menu.jpg)

![The five Multiwatch options tabs](docs/options.jpg)

| Tab | What you can change |
|---|---|
| [Scenes](#scenes) | Layout, view count, sources, audio, scene names and keybinds |
| **Overlay** | HUD elements, borders, shadows, the [spectator box](#the-games-spectator-box) and [split-screen objective bars](#split-screen) |
| [Cameras](#saved-cameras) | Saved angles and their keybinds |
| [Teams](#team-names-and-logos) | Team names, logos and which side each team is on |
| **Settings** | Portrait buttons, messages, keybinds, startup page and [dock](#dock-second-screen-obs-stream-deck) address |

### Overlay

To show just names and HP in the six-player layout, press **F10**, open **Overlay** and select **This scene** before hiding the rest. You'll still see items when you switch back to your 1v1.

![Simple, Full and Stream HUD presets](docs/looks.jpg)

- **All scenes** sets the defaults.
- **This scene** overrides the defaults for the current scene.
- Select a specific view to change only its HUD.

A marker means that a scene or view has its own value for that setting. Changes under **All scenes** will skip it until you clear the override. Everything else follows the defaults.

You can toggle the whole small HUD or pick individual elements.

| Group | Elements |
|---|---|
| Player | Name, team, health, level, souls, respawn timer, player and team names by the abilities |
| Combat | Abilities, buffs, debuffs, crosshair, ammo, stamina, cast bars and effect text |
| Items | Active items, passive item cooldowns, full inventory and purchases |
| Window | Border width, colour and shadow |

Purchases show up in the buyer's view for 5 seconds, even if they're dead. You can change that to 1–15 seconds.

Changes apply immediately. Give the game two seconds to save your last edit before closing it.

### Keybinds

Click a field and press a key. Click **×** to unbind it. If the key is already in use, the field tells you.

Deadlock reserves some keys while spectating. These are available to Multiwatch.

- **Letters** — E, F, G, H, I, L, N, O, Q, R, T, V, X, Y, Z
- **Function keys** — F5, F6, F8–F12
- **Numpad** — All keys
- **Punctuation** — Comma, period, slash, backslash, backquote and both square brackets
- **Other** — Insert, Delete, Home, End, Page Up, Page Down, Caps Lock and Backspace

## Live matches

One spectator slot covers all six views. Deadlock's Watch list uses the same delayed broadcast as `playcast`.

| Match | How to watch | Delay |
|---|---|---|
| [Custom lobby on Valve's servers](#custom-matches-on-valves-servers) | `Multiwatch Lobby.bat` | No noticeable delay |
| [Your own server](#your-own-server-without-vac) | `Multiwatch Match.bat` | No noticeable delay |
| Broadcast | Launch `Multiwatch.bat` and enter `playcast "<address>"` in the console | About a minute |
| Deadlock's Watch list | Launch `Multiwatch.bat` and pick a match | About a minute |

Multiwatch modifies `client.dll` to render multiple POVs in one client. `Multiwatch.bat` and `Multiwatch Match.bat` launch with `-insecure`, which disables Valve Anti-Cheat (VAC). Valve's secure servers reject those clients with "Secure host does not allow insecure connection". The lobby build runs with VAC enabled.

Extra views stay off until you take a spectator slot. You can't enable them on either team.

Broadcasts have been tested in regular matches and Street Brawl.

![Street Brawl broadcast with Violet's 20 items and five active items visible in split screen](docs/spectating.jpg)

### Custom matches on Valve's servers

**There's a risk of a VAC ban, even after the match ends.** The lobby build runs a modified `client.dll` with VAC enabled. It doesn't hide the change or bypass VAC.

Valve's rules refer to changes "designed to give one player an advantage over another". Multiwatch only gives extra views to spectators, but we don't know how VAC treats it. Use a separate spectator account that doesn't share a phone number with your main.

1. Close Deadlock and run **`Multiwatch Lobby.bat`**. Allow an extra minute on the first launch.
2. Join with the lobby code and take a **spectator slot**. At least one person needs to join a team before the match can start.
3. The second view opens when the match starts. Your scenes, keybinds and [dock](#dock-second-screen-obs-stream-deck) work as they do in a replay.

The replay and lobby builds share your Multiwatch setup. The lobby build also uses your regular Deadlock settings and keybinds.

**White circles instead of abilities?** Switch the main view to that player once. Valve's servers only send ability updates for the main POV. When you switch away, existing cooldowns keep ticking, but new ones usually won't show up until you switch back.

#### Live tests

Both sessions ran on Valve's servers without a kick. That doesn't rule out a delayed ban.

| Date | Match | 2 views | 3 views | 6 views |
|---|---|---|---|---|
| 29 Dec 2026 | Two private matches on a test account, 13 minutes total, 4K | 119 FPS | 74–84 FPS | 51–65 FPS |
| 30 Dec 2026 | Full 30-minute match with one guest and 11 bots | 117–129 FPS | ~110 FPS (one large, two small) | 58–79 FPS |

### Your own server without VAC

Run **`Multiwatch Match.bat`** on the observer's PC. It starts the server, opens a window with the players' join command and launches Multiwatch. The observer automatically takes a spectator slot and the second view opens. One PC and one account are enough to host and observe.

Players launch regular Deadlock, press **F7** and paste the command from the server window, e.g. `password 1a2b3c; connect 192.168.1.20:27045`. They then pick a team and hero. If Windows prompts you, allow Deadlock through the firewall so the players can connect.

The one-minute countdown starts as soon as the first client connects. Once everyone's in, press **Enter** in the server window to restart the match. Everyone stays connected but has to pick a team and hero again. The clock waits up to three minutes for them.

| Server window | Action |
|---|---|
| **Enter** the first time, `restart` after that | Restart at 0:00 with everyone still connected |
| `open` | Reopen the observer client |
| Close the window | End the match |

| Launch command | Use it to |
|---|---|
| `"Multiwatch Match.bat" bots` | Test the setup with 12 bots |
| `"Multiwatch Match.bat" server` | Run the server on a separate PC. Launch `Multiwatch.bat` on the observer's PC and use the same join command as the players. |

**Before a tournament, tell the organisers how this server handles ability data.** It sends every player's ability data to everyone connected, including the players themselves. That's how the extra views get crosshairs, ammo and abilities. We haven't checked what the players can see on their screens.

Live matches provide less HUD data than replays. Cycle through all 12 players in the main view at the start to populate their abilities in the extra views. Those views show net worth, but lack stamina, progress to the next level and unspent souls.

## Settings file

`settings.json` sets the defaults. Edits take effect on the next launch. Anything you've changed in-game takes priority until you reset that page in Options.

### Game and dock

| Setting | Value |
|---|---|
| `game` | Path to Deadlock's `game` folder. Leave empty to find it through Steam. |
| `folder` | The default, `game`, puts the observer copy in the mod folder. If the drives differ, it uses `deadlock-multiwatch` on Deadlock's drive. Custom paths must be on Deadlock's drive. |
| `start_options` | Extra launch options for Deadlock |
| `dock` → `on` | `true` or `false` |
| `dock` → `port` | 1024–65535 |
| `dock` → `password` | Letters, digits, `-` and `_`. Leave empty for access from this PC only. See [Connecting the dock](#connecting-the-dock). |

### Views and HUD

These fields go under `window`. Toggles take `true` or `false`.

| Field | What it controls |
|---|---|
| `open`, `hud` | Enable extra views and their small HUDs, respectively |
| `views` | Number of **extra** views, 1–5 |
| `split`, `tiles` | Enable split screen and pick `equal` or `main` (larger main view) |
| `guide` | Open **Start here** once |
| `messages` | `all`, `no_warnings` or `none` |
| `clean` | Hide view labels and buttons |
| `sound` | Audio source. `0` is the main view, `1`–`5` are the extra views and `-1` follows the active view. |
| `scene` | Starting scene, 1–12. Use `0` for none. |
| `box` | Spectator box. Use `own` for the compact version (default), `game` for Deadlock's or `hidden` for neither. |
| `purchase_time` | How long purchases stay on screen in seconds (1–15, default 5) |
| `objectives` | Show objective health bars in split screen. Off by default. |
| `x`, `y`, `width` | First window's position and width relative to a 1080 px tall screen. Width ranges from 360 to 1600. |
| `border`, `shadow` | Border width (0–8) and shadow toggle |
| `border_color` | `team`, `#RRGGBB` or `#RRGGBBAA` |
| `buttons` | Show buttons under the portraits when the cursor is visible |

Three other sections control the extra views.

- `places` stores `window_2` through `window_5` as `"x y width"`. Width ranges from 360 to 1600. Leave a position empty for automatic placement.
- `show` toggles individual [HUD elements](#overlay). `status` is the respawn timer, `team` puts the team beside the player's name and `name_above` puts both names by the abilities.
- `view` controls what the game renders in the extra views. Toggling these settings made no measurable difference to FPS.

### Teams

| Field under `teams` | Value |
|---|---|
| `name_1`, `name_2` | The Hidden King and The Archmother respectively. Up to 24 characters each. Leave empty for the default names. |
| `logo_1`, `logo_2` | Pick each logo in-game or in the dock. Leave empty for none. |
| `names` | `below`, `instead` or `off` |
| `logos` | `true` or `false`. Off by default. |

### Scenes, cameras and looks

It's easiest to set these up in-game. If you're editing the file directly, copy an existing entry.

- `setups` holds up to 12 scenes. Each scene lists its `views` with the main view first. A view can have a `player` (portrait slot 1–12 from the left), `place`, `camera` (e.g. `"#3"` for saved camera 3) and `look`. Omit `player` to keep whoever's already in that view.
- A scene or individual view can override any `show` field in its `look`, plus `hud`, `border`, `border_color`, `shadow` and `purchase_time` from `window`. Only scenes can override `box` and `objectives`.
- `cameras` holds up to 24 saved angles. Each has a `number`, `name`, `key` and `at` in the format `"x y z pitch yaw"`.
- `styles` holds up to six presets. Give each a `name` and a `look` with just the settings it overrides.

### Key names

Under `keys`, `player_1` through `player_12` follow the portraits from left to right. Use each key once. Leave the value empty to unbind an action. Deadlock reserves some of these keys while spectating. See [Keybinds](#keybinds) for the ones you can use in-game.

| Group | Accepted names |
|---|---|
| Letters and numbers | `a`–`z`, `0`–`9` |
| Function keys | `f1`–`f12` |
| Numpad | `pad_0`–`pad_9`, `pad_multiply`, `pad_divide`, `pad_plus`, `pad_minus`, `pad_decimal` |
| Punctuation | `comma`, `period`, `slash`, `backslash`, `semicolon`, `apostrophe`, `backquote`, `lbracket`, `rbracket`, `minus`, `equal` |
| Other | `insert`, `delete`, `home`, `end`, `pageup`, `pagedown`, `backspace`, `capslock`, `up`, `down`, `left`, `right` |

## How it works

One Deadlock client renders every camera at the same point in the match. Even if the broadcast is a minute behind, the views are in sync.

```mermaid
flowchart TD
    launch["Launch the observer copy"] --> mode{"Replay, broadcast or spectator slot?"}
    mode -->|No| off["Extra views disabled"]
    mode -->|Yes| data["Read replay or spectator data"]
    data --> cameras["Assign a player, free cam or saved angle to each view"]
    controls["Keybinds, options, dock or Stream Deck"] --> cameras
    cameras --> draw["Render each view and its HUD"]
    draw --> output["Display or OBS"]
```

Opening another view doesn't request more data from the server. On Valve's servers, that's why you can see a player's POV before you get their [ability cooldowns](#custom-matches-on-valves-servers).

For the code walkthrough, see [docs/NOTES.md](docs/NOTES.md#from-the-start-to-the-picture).

## Limits

### Cameras and HUD

- Six views total. The main view always sits at the top left in split screen.
- Extra views share the main view's draw distance, including any `r_farz` setting in `gameinfo.gi`. Seasonal snow only renders in the main view.
- The over-the-shoulder camera in extra views follows at a fixed distance and can clip through walls behind the player.
- Floating names and health bars only appear for players visible to the main POV, even if an extra camera can see someone else.
- Only the shooter gets hit markers. Spectators don't see them in regular Deadlock either.
- Multiwatch disables full-screen colour changes while extra views are open. Otherwise, a death in the main view would turn every view grey.
- Some heroes and statues turn black in certain indoor spots, even in the main view. See the [notes](docs/NOTES.md#black-models).
- In split screen, other game messages stay in the main view, but captions can overlap the bottom of the layout.

### Replays

Regular Deadlock has the same replay issues.

- Replays from before 24 December 2026 lack crosshairs, stamina and cast bars.
- Rewinding resets the displayed weapon damage, spirit power and max HP to base values for every player.
- If you switch players while paused, the three stat circles in the main view still show the previous player's values. They update when you resume playback.

## More

- Multiwatch supports Deadlock builds 6763 and 6965 (25 December 2026). See [docs/NOTES.md](docs/NOTES.md#a-new-game-version) for updating it to a new build.
- The observer build fixes [two Deadlock crashes](docs/NOTES.md) triggered by switching players quickly.
- For recording, [install.py](install.py) installs Multiwatch in a separate full copy of Deadlock.
- Tests require [Node.js](https://nodejs.org) and pytest. Run `pip install pytest`, then `python -m pytest -q tests`.
- To rebuild the C code, install Visual Studio and run `native\build.bat`.
- Player names are blurred in the screenshots. You can still read them above players and in the dock in the video.
- Multiwatch is open source under the [MIT license](LICENSE).
