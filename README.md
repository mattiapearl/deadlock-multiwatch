# Multiwatch: several players' views at once in Deadlock

Watch up to six players at the same time: one in the main view and up to five more, in windows on top of it or side by side in a split
screen. Every view has a small copy of its player's own HUD: health, abilities with cooldowns and charges, active items, all items, level and
souls, and in the middle the crosshair with ammunition, stamina, buffs and debuffs, cast bars and effect texts. It works in replays, in
broadcasts and in a spectator slot of a [live match](#live-matches), on Valve's servers or on your own.

For casters and producers: [scenes](#scenes) bring back a whole picture with one key, any view can be flown with a [free camera](#free-camera-and-sound) or stand at
a [saved camera](#saved-cameras), the sound can come from any view, and a [page for a second screen, OBS or a Stream Deck](#dock-second-screen-obs-stream-deck) does all of
this from outside the game.

**It is a changed version of the game for observers only.** It works in a spectator slot and in replays; in a player slot it does nothing. It is a copy of its own, and says so in its main
menu, when it starts and on the dock. Your normal Deadlock in Steam stays as it is.

![Split screen with two players: Vyper on the left, The Doorman on the right](docs/split.jpg)

![Three windows on top of the main view of Vyper: Rem, Dynamo and The Doorman](docs/windows.jpg)

Every view is one more picture for your computer to draw, so **the frame rate drops with each one**: see [Frame rate](#frame-rate).

## Start

You need Windows and Deadlock on Steam. The start script takes care of the rest.

| You want to watch | Start |
|---|---|
| a replay | `Multiwatch.bat` |
| a custom match on Valve's servers | [`Multiwatch Lobby.bat`](#custom-matches-on-valves-servers) |
| a match on your own PC, for example at a LAN | [`Multiwatch Match.bat`](#your-own-server-without-vac) |

The quickest way to get to know it is a replay:

1. On this page click **Code → Download ZIP**. Right-click the ZIP file and choose **Extract All**.
2. Close Deadlock and open the new folder until you see **`Multiwatch.bat`** (Windows may call it just *Multiwatch*, with two gear wheels).
   Double-click it. It starts Steam if needed, then Deadlock. The first start takes up to a minute longer.
   If [Python](https://www.python.org/downloads/) (3.10 or newer) is missing, the script opens its download page: install it, then double-click again.
3. In the game open a replay: **Profile → Match History → Replay → Watch Replay**.
4. The second view opens by itself, and beside it the page **Start here**. Click a scene and a look. That is all.

![The page Start here beside the second view: six scenes, the looks Simple, Full and Stream, and the four most important keys](docs/start.jpg)

**O** opens and closes this window, **V** hides and shows the views, **J** shows the mouse pointer.

| You want to | Scene | Look |
|---|---|---|
| keep an eye on a second player | **One window** (F6) | Simple |
| compare two players | **Side by side** (F8) | Full |
| see a fight from three sides | **One large, two small** (F9) | Simple |
| see a whole team | **Left team** (F10) or **Right team** (F11) | Simple |
| stream or record | any of them | Stream |
| have the normal picture back | **Main view only** (F5) | |

- **Simple**: name, health and abilities, and the respawn time when a player is dead.
- **Full**: also level, souls, items, buffs and debuffs, crosshair, stamina and cast bars. This is how the mod is delivered.
- **Stream**: like Full, with a border in the colour of the team and without the game's spectator box.

Every scene can have its own look, and every view in it, see [Options](#options).

### If something does not work

| What happens | What helps |
|---|---|
| Windows warns about the file | It does so with every script from the internet that has no signature: **Run**, or **More info → Run anyway** |
| "Deadlock was not found" | Enter its `game` folder in [settings.json](#settings-file) |
| "This version of Deadlock does not fit the mod yet" | Deadlock was updated and the mod has to follow. Nothing was changed |
| There is no second view | It is only there while you watch somebody: a replay, a [broadcast or a match on this computer](#live-matches). Then press **V** |
| Clicks do nothing, or only change the player in the main view | Press **J** for the mouse pointer |
| The game stutters | Fewer or smaller views, see [Frame rate](#frame-rate) |
| You want to play | Close this copy and start Deadlock from Steam as always. This copy is for watching and cannot join normal matches |

### More ways to start

Type these in a terminal in the folder of the mod (in the Explorer: click the address bar, type `cmd`, press Enter).

| Command | What it does |
|---|---|
| `Multiwatch.bat` | starts Deadlock with the extra views, like the double-click |
| `Multiwatch.bat 123456789` | the same, straight into a replay you have downloaded (its match number) |
| drop a `.dem` file on `Multiwatch.bat` | the same with that file |
| `Multiwatch.bat update` | only brings the second game folder up to date |
| `Multiwatch.bat remove` | deletes the second game folder and those for lobbies and for Multiwatch Live, with your choices in the game and the replays you downloaded in this copy |
| `"Multiwatch Lobby.bat"` | starts Deadlock with the extra views for [custom matches on Valve's servers](#custom-matches-on-valves-servers) |
| `"Multiwatch Match.bat"` | opens a live match on this PC and the observer's game with every view: [your own server](#your-own-server-without-vac) |
| `"Multiwatch Live.bat"`, `"Multiwatch Seat.bat"` | for [live matches on any server](#multiwatch-live), on the main PC and on every other PC |

**A new version of the mod:** extract the new ZIP over the old folder. What you have chosen in the game stays; `settings.json` is replaced. With git
it is `git clone https://github.com/mattiapearl/deadlock-multiwatch.git` once, and `git pull` for each new version.

**Your normal Deadlock is only read, never changed.** The changed files are in a second, small game folder of about 650 MB: `game` in the folder of
the mod, or `deadlock-multiwatch` on Deadlock's drive if the mod is on another one. Everything else is read from your normal installation. After a
game update the folder is renewed at the next start. If the mod does not fit the new version, it says so and changes nothing. Multiwatch Lobby makes a folder
of its own next to it, `game-lobby`, and so does Multiwatch Live, `game-main` or `game-seat`, with Valve's own program files.

The second copy starts with your normal settings and keys. What you change in it stays in it: your settings and keys in Steam Cloud are left
alone. (Only the game's own list of hero builds is refreshed there, as at every normal start.) `Multiwatch Lobby.bat` is different: it uses your normal
settings and keys themselves, so a change there counts in your normal Deadlock too.

## In the game

In the **Multiwatch copy**, the second view opens when you watch a replay or a match from a spectator slot. On [your own server](#your-own-server-without-vac) the copy takes that slot by itself.
If your first hero loads before the others, the extra view can briefly show the same player as the main view. It picks a different hero as soon as one is available.
Starting Deadlock directly from Steam leaves the normal HUD in place, including in a spectator slot. You can tell the two apart in the main menu and in the Esc menu: beside the game's logo the copy says **Multiwatch observer version, for spectators only**.

A view has no bar around it, only the name of its player and the team in the picture. In a split screen the names of the two outer views at the top stand in the corners of the screen; the one at the right takes the place of the game's number of spectators. Press **J** ("Enable Cursor") for the mouse pointer and move it over a view: its buttons appear at the top right.

| Button on a view | |
|---|---|
| **Source** (also a click on the name) | what this view shows: one of the twelve heroes, the free camera, or one of your [saved cameras](#saved-cameras). One click changes it |
| **Layout** | small windows, equal parts, or a larger main view; **−** and **+** for the number of views; the disk keeps it for the [scene](#scenes) in use |
| **Main view** | this view and the main view change places |
| **Sound** | hear the match from this view |
| **Look** | opens the options with what this view shows |
| **×** | close this view |

Drag the picture to move a window, and a corner to change its size (360 to 1600 wide). The main view is number 1, the others are 2 to 6.

| Key | |
|---|---|
| **V** | close all extra views, and open them again |
| **N** | one more view |
| **L** | split screen, and back to windows |
| **T** | choose the active view, like a click on it. The keys below act on it |
| **.** and **,** | next and previous player |
| **1** to **9**, **0**, **-**, **+** on the numeric keypad | show this player; the keys follow the portraits from left to right |
| **X** | make the active view the main view |
| **F** | free camera for the active view, and back to its player |
| **E** | sound from the active view, and back to the main view |
| **F5**, **F6**, **F8** to **F11** | a whole [scene](#scenes) |
| **H** | the small HUDs on or off |
| **O** | options |

While the pointer is shown there are also small buttons below the portraits at the top: a click shows this player in the active view, a right click in one more view.
The main view keeps the game's own controls, also the row of numbers above the letters.

With **Tab** the scoreboard with all items and stats lies over the views, and these stay exactly as they are. They hide while the shop or the menu is open, and the keys do nothing while you type a chat message.

For the console or your own `bind`: `mw_toggle`, `mw_add`, `mw_split`, `mw_select`, `mw_next`, `mw_prev`, `mw_swap`, `mw_hud`, `mw_camera`, `mw_sound`, `mw_options`, `mw_off`,
`mw_clean`, `mw_messages`, `mw_setup1` … `mw_setup12`, `mw_setup_next`, `mw_setup_prev`, `mw_setup_save`, `mw_swap_teams`, `mw_camera1` … `mw_camera24`, `mw_camera_next`, `mw_camera_prev`,
`mw_camera_save`, `mw_inset1` … `mw_inset24` (player for the active view) and `mw_main1` … `mw_main24` (player for the main view).

## Scenes

A scene is everything you see at once: how many views, windows or split screen, places and sizes, what each view shows, where the sound comes from, and its own look. One key brings it back.

| Key | As delivered |
|---|---|
| **F5** | Main view only |
| **F6** | One window |
| **F8** | Side by side |
| **F9** | One large, two small |
| **F10** | Left team: its six players |
| **F11** | Right team: its six players |

![The page Scenes: a drawing, a name and a key for every scene, and below it what each view of the scene shows](docs/setups.jpg)

**Options → Scenes** shows each one as a small drawing. Click it to use it. For the scene in use you choose there, too:

- the **layout** and the number of views,
- the **source** of every view: any player, always the same player (by the place in the top bar), or a [saved camera](#saved-cameras),
- which view you **hear**, or always the active one.

Change what you like while you watch; the scene is then marked as changed. The disk keeps the changes, a click on the scene brings back how it was. **+** makes a new scene of what is on the screen, up to twelve.
Click a name or a key to change it. When a match starts, choose the scene once, so that every view gets the player or the camera it has there. What a scene shows of the players has a page of its own, [Overlay](#options).

The page **Settings** also has keys for the next and the previous scene and for the **clean picture**: only the pictures, without names and buttons.

## Saved cameras

Fixed places for a view, for example over a lane or in front of a base. They work in every view, also in the main one.

1. Press **F** on a view and fly to the place.
2. Save it with **+** in **Source** or on the page **Options → Cameras**. It gets the next number, and a name and a key if you like.
3. From now on one click in **Source**, its key or the [dock](#dock-second-screen-obs-stream-deck) puts a view there. In a [scene](#scenes) it can be the fixed source of a view.

![The tab Cameras of the dock: three saved cameras, the third view stands at the first one](docs/cameras.jpg)

- To correct a camera, go to it, press **F**, fly to the better place and click the disk next to its number.
- A view at a saved camera stands still. **F** steers it from there, and a click on a hero follows a player again.
- The page **Settings** has keys for the next and the previous camera and for saving one without opening anything.
- There is room for 24. The places belong to the map, so they are the same in every match and every replay, until Valve changes the map.

## Free camera and sound

- **F** gives you the free camera of the active view: mouse to look, **W A S D** to fly, **Shift** up, **Ctrl** down, **Space** for the next player.
  **F** once more goes back to the player. In the main view this is the game's own "Fly Cam". The other views use the same keys, the same speed
  (`citadel_observer_roaming_speed` in the console) and your mouse settings, and there the mouse wheel makes the camera faster or slower.
- Every view can have its own free camera. **T** goes on to the next view, and the camera you leave stays where it is. To have a place again later, keep it as a
  [saved camera](#saved-cameras).
- While you steer the camera of an extra view, the game does not get these keys and the mouse. While you type in the chat or the console,
  the camera stands still. With the mouse pointer on the screen (**J**), hold the right button to look around.
- **E** lets you hear the active view: from its place, with the ears of its player, and with the sounds of the hits this player gives and takes.
  **Options → Scenes** can also let the sound follow the active view all the time. There is one sound for the whole game, so it is always one view.
- When you click on the dock or another program, the game mutes itself and shows a crossed-out loudspeaker at the upper left, below the name of the first view. Switch on
  **Play sound in background** in the game's own sound settings, and both stay as they are.
- When the player of the main view dies, the game may go on to another one by itself. The extra views stay with their player.

## Team names and logos

**Options → Teams**, or the tab **Teams** of the [dock](#dock-second-screen-obs-stream-deck), gives each team a name (up to 24 characters). It stands under the souls at the top of the screen,
The Hidden King at the left and The Archmother at the right, also in the clean picture. A logo is possible too, but as delivered there is none.

![The tab Teams: a name for each team, with the button that swaps the two](docs/teams.jpg)

- **Swap**: one click exchanges the names and logos of the two teams, for the next match on the other side. It can have a key (**Options → Settings → Swap the teams**), and
  the address for a Stream Deck is `http://127.0.0.1:8790/do/teams/swap`.
- **Below**, **Instead**, **Off**: in the fight for a base the game writes "The Hidden King" or "Archmother" over the health bar, at the end the name of the winner, and on the page after
  the match the name of each team. Yours is then below it or takes its place. With **Off** your names are nowhere.
- The names have the colours of the game's teams: amber for The Hidden King, sapphire for The Archmother.
- **Logos** are off until you choose one. It then takes the place of the game's symbol at the top of the screen. On the dock, **+** takes a picture from your computer, makes it small enough
  and puts it into the folder `logos` of the mod. You can also put PNG files with transparency there yourself, up to 512 × 512 pixels. The game has new logos after its next start.
- **Name of the player and the team by the abilities**: **Options → Overlay**, or the same page of the dock. It is off as delivered. It stands above the abilities in the
  extra views and in a split screen, and left of them in a full main view, where the game writes its own messages above them. A team without a name of its own has the game's name here.
- **Team beside the name of the player**: the names in the pictures show the team, too, if you gave it a name or a logo (**Team** in the same place switches it off).

Seen in replays and in a live match, with the pages after it. Not seen yet: the name of the winner on the end screen of a live match, because a replay only says "Victory". The page of a custom match before it starts, the list of players in the Esc menu
and the game's messages about the two patrons keep the game's own names.

## Dock: second screen, OBS, Stream Deck

While the game runs, **`http://127.0.0.1:8790/`** on the same computer is a page for all this. Nothing of it shows in the picture of the game.
The page takes its portraits, pictures and typefaces from your installed Deadlock.

![The tab Scenes: the scenes, the views on the screen with their layout, the players of both teams and the switches](docs/dock.jpg)

| Tab | |
|---|---|
| **Scenes** | choose a scene, change its layout and what each view shows, and save it, rename it or make a new one. Click a view, then a player or a saved camera |
| **Overlay** | what the views show of their players: for all scenes, for the scene in use, or for one view. A click on a part in the drawing or on its tile switches it off or on. The ready-made looks are above the drawing, border and shadow below it, the game's spectator box beside it |
| **Cameras** | the [saved cameras](#saved-cameras): go there, save the place of a view, rename, put it somewhere else, delete |
| **Teams** | the [names and logos of the two teams](#team-names-and-logos) |
| **Settings** | buttons below the portraits, messages, the start page |

![The tab Overlay: whose look it is at the top, a drawing of a small window, and a tile for every part](docs/overlay.jpg)

The game changes at once and remembers it, as with the [options](#options) in the game.

| Where | How |
|---|---|
| second screen | open the address in any browser |
| phone, tablet or another computer | set a `password` under `dock` in [settings.json](#settings-file), and put `?key=` and the password at the end of every address. Windows may ask about its firewall. Nothing is encrypted on the way: only for your own network |
| OBS | **Docks → Custom Browser Docks**, and enter the address; with `#overlay` at its end the dock opens on that tab. If the dock is empty after the start of the game, refresh it once |
| Stream Deck | a **Website** button with an address from **Stream Deck addresses** at the end of each tab, for example `http://127.0.0.1:8790/do/setup/2` (scene 2), `…/do/player/7`, `…/do/camera/1`, `…/do/style/stream` (a ready-made look) or `…/do/look/scene/items` (items off or on), and **GET request in background** ticked |

Without a password only this computer can open the page. It was tested in a browser, not yet in OBS or with a real Stream Deck.
A button that cannot do anything at the moment says why ("Haze is dead and cannot be in the main view before the respawn"), and what it asked for does not happen later either.

## The game's spectator box

The box at the top right, with the watched player and the game's keys, is yours to change: **Options → Overlay** keeps it, hides it, or puts a small one of our own in its place,
with the watched player and a gear for the options. Every scene can have its own choice. In a split screen only the pictures have names, without a box.

![Our own small box with the player and the gear](docs/box.jpg)

## Split screen

| Pictures | Equal parts | Main view larger |
|---|---|---|
| 2 | two halves | two thirds and one third |
| 3 | one half and two quarters | two thirds, and two on top of each other |
| 4 | four quarters | two thirds, and three on top of each other |
| 5 | two above, three below | one large, one beside it, three below |
| 6 | two rows of three | one large, five around it |

![Split screen with the six players of one team](docs/split-six.jpg)

- The main view is always in the upper left corner. No player is shown twice.
- The minimap is in the last part, or in the main view when that is larger.
- All parts show the same field of view for their shape, by the same rule as your normal picture. If your `gameinfo.gi` sets a wider one
  (`r_aspectratio`), the parts follow. A window is closer to its player.
- Drag one picture onto another, and the two change places.
- The game's health bars of attacked objectives and of the mid boss would lie over the views, so they are hidden here. **Options → Overlay → Objective bars in split screen** brings them back.
- A border of 2 or more shows in its colour around every part; a thinner one is a dark line between them.

## Frame rate

Every view is a whole picture more for the game to draw, whatever its size. Measured in a running replay with game version 6957, 2560×1440,
a GeForce RTX 5070 and no frame limit, in frames per second:

| Pictures, with the main view | Windows (640 wide) | Split screen, equal parts | Split screen, main view larger |
|---|---|---|---|
| 1 | 144 | | |
| 2 | 114 | 113 | 114 |
| 3 | 99 | 88 | 94 |
| 4 | 90 | 71 | 71 |
| 5 | 80 | 62 | 61 |
| 6 | 62 | 53 | 49 |

Measured twice, the same arrangement differed by 3 to 10 %. The crosshair, stamina, buffs and effect texts of each view came after this table;
with six views they made a difference of about 1 %. From four pictures on the graphics card is the limit: it was about 90 % busy or more.

The game tells you. With the third picture and each one after it, a notice at the top says that the frame rate drops, and three seconds later it shows
the rate now and before. Another notice comes when the rate stays below 40. The tooltips of the buttons show the current rate.

**To turn this off**: click **Don't show again** in the notice (**J** shows the mouse pointer), or choose **Options → Settings → Messages → No warnings**.
**None** also turns off short messages such as the name of a scene.

If it is too slow: fewer views, a lower resolution, or a shorter view distance, for example `r_farz 7000` in the console while a replay runs.

## Options

Press **O**, click the gear, or choose **MORE VIEWS** in the Esc menu. The Esc menu has it in the hideout too, so you can set everything before you watch something.

![The Esc menu with the line MORE VIEWS below SETTINGS](docs/esc-menu.jpg)

![The pages Scenes, Overlay, Cameras, Teams and Settings](docs/options.jpg)

| Page | What you can set |
|---|---|
| **Scenes** | the [scenes](#scenes): layout, number of views, what each view shows, sound, name and key |
| **Overlay** | what the views show of their players: name, health, level, souls, abilities, player and team above the abilities, active items, cooldowns of passive items, all items, buffs and debuffs, crosshair and ammunition, stamina, cast bars and effect texts, a sign with the respawn time when dead; the whole small HUD; border with its colour, and shadow; [the spectator box](#the-games-spectator-box); the objective bars in a [split screen](#split-screen) |
| **Cameras** | the [saved cameras](#saved-cameras) |
| **Teams** | a name for each team and, if you like, a logo; one button that swaps the two, see [Team names and logos](#team-names-and-logos) |
| **Settings** | buttons below the portraits, messages, all keys, the page to start with, the address of the [dock](#dock-second-screen-obs-stream-deck) |

**Whose look?** At the top of **Overlay** you choose what a change is for: **All scenes**, **This scene**, or one view of it. What you choose for a scene or a view stays its own, whatever you change later for all scenes.
Everything else follows along. A mark shows what is a scene's or a view's own, and one button gives it up again. So a scene with one large view can show everything, and one with six small views only name and health.

![The three ready-made looks: Simple, Full and Stream](docs/looks.jpg)

- Every change shows at once and is remembered (only a change in the last two seconds before the game closes can get lost). A mark under **All scenes** means that the scene you see has its own there and stays as it is.
- **Keys**: click a field, then press the new key; × leaves the action without a key. If another action had the key, the field says so.
- A click next to the windows is the game's own "next player" for the main view.
- The game keeps some keys for itself while you watch. These work: E F G H I L N O Q R T V X Y Z, F5, F6, F8 to F12, the numeric keypad,
  comma, period, slash, backslash, backquote, both square brackets, Insert, Delete, Home, End, Page Up, Page Down, Caps Lock, Backspace.

## Live matches

The first three have no delay you would notice.

| Where | How |
|---|---|
| custom match on Valve's servers | [`Multiwatch Lobby.bat`](#custom-matches-on-valves-servers): one game in one spectator slot shows all views |
| your own server without VAC, for example at a LAN | [`Multiwatch Match.bat`](#your-own-server-without-vac): the same |
| any server, without a changed program file | [**Multiwatch Live**](#multiwatch-live): every extra view comes from another normal game, with its own account and slot |
| broadcast (`playcast "<address>"` in the console), about a minute behind the match | this mod; tested with a normal match and with Street Brawl |
| the game's Watch list | it opens the broadcast, so this mod works there too, just as far behind |

A normal Deadlock draws the view of one player. For several views in one game the mod changes the program file `client.dll`. `Multiwatch.bat` and
`Multiwatch Match.bat` run with `-insecure`, that is without Valve Anti-Cheat (VAC), and Valve's servers refuse such a game ("Secure host does not allow
insecure connection"). `Multiwatch Lobby.bat` runs with VAC, and they let it in.

The extra views only work from a spectator's seat, in a replay or in a broadcast. If you play yourself (on a team), or have not chosen a seat yet, they stay
off. There is no option to change that.

![Live Street Brawl match watched as a broadcast: Violet with 20 items and five active items in one quarter of a split screen](docs/spectating.jpg)

### Custom matches on Valve's servers

1. Close Deadlock and double-click **`Multiwatch Lobby.bat`**. The first start takes up to a minute longer.
2. Join the custom match with its code and click a **spectator slot**. The match needs at least one person on a team to start.
3. When the match runs, the second view opens by itself. Windows, split screen, keys and the [dock](#dock-second-screen-obs-stream-deck) work as in a replay.

What you have set up in a replay with `Multiwatch.bat` is there too, and the other way round.

Tested on 29 December 2026 with a test account, in the spectator slot of two private custom matches on Valve's servers, 13 minutes together: up to six live views at
once, and the game was not removed. At 4K two views ran at 119 frames per second, three at 74 to 84, six at 51 to 65.
On 30 December 2026 a whole match of 30 minutes followed, with one guest and eleven bots: two views at 117 to 129 frames per second, one large and two small at about 110,
six at 58 to 79, and again the game was not removed.

Valve's servers send the abilities only of the player in the main view. An extra view shows white circles until the main view has been on that player once. After
that, running cooldowns go on, but new ones mostly show only after the next visit.

**Your account.** The changed `client.dll` runs with VAC in plain sight: the mod hides nothing and works around nothing. Valve's VAC rules are against changes
"designed to give one player an advantage over another". This one shows more only to spectators, never to a player on a team. How VAC judges it is not known, and a
ban can come long after the match. So observe with a separate account that shares no phone number with your main one, or use Multiwatch Live.

### Multiwatch Live

The same windows, buttons and keys as in a replay, in a normal Deadlock with VAC and without `-insecure`. Every extra view is the live picture of another
normal Deadlock, which sits in a spectator slot of its own. Windows draws that picture exactly over the frame in the main game. No program file is changed,
and nothing reads or writes the memory of a game.

For every extra view you need **one more PC with Deadlock, a Steam account of its own and one more spectator slot** (a lobby has eight). All PCs are in one
network, best by cable, and have Edge or Chrome. Windows brings Edge along.

On the main PC:

1. Download this folder as under [Start](#start), close Deadlock and double-click **`Multiwatch Live.bat`**. If Windows asks
   about Python, allow it, also for public networks if the Windows settings call this network public (they do for many LANs).
2. The window shows an address and a code for the other PCs. If it shows several addresses, the first one is usually right. The code stays the same the next time; `"Multiwatch Live.bat" newcode` makes a new one.
3. Join the lobby as a spectator.

On every other PC:

1. Download the same folder, close Deadlock and double-click **`Multiwatch Seat.bat`**. Enter the address and the code. It remembers them.
   If it stays at `Not connected`, the firewall of the main PC usually blocks Python.
2. Join the same lobby as a spectator, then leave this PC alone. When the match starts, its game takes the spectator slot by itself and watches whomever the
   main PC asks for.

Then choose windows and players in the main game: `F6` one window, `F9` two, `F10` and `F11` a whole team (five windows, so five more PCs), `V` shows or
hides them all.

What is different from a replay:

- The game runs in a window without a border that fills the screen. Leave it like that: Windows cannot put pictures over a game in full screen.
- There are only windows. The main view of a normal game cannot be made smaller, so there is no split screen, and `F8` does nothing.
- A small picture shows its player's own HUD, complete and as the game draws it: health, abilities with cooldowns, items, souls. Its parts cannot be switched
  off one by one.
- You hear the main view, and the free camera flies the main view.
- The [page for a second screen](#dock-second-screen-obs-stream-deck) does not work here yet. A Stream Deck can send the keys.
- For OBS or vMix, capture the whole screen. A capture of the game alone does not contain the small pictures, because Windows draws them.

The pictures are about 0.06 seconds behind the other game. After you choose another player it takes about half a second until the right picture is there; until
then the frame is empty, and it never shows somebody else. If a game freezes or a cable is pulled, its picture goes away after one to three seconds and comes
back by itself. A game that is in another match gets no picture. Every message between the PCs is signed with the code, and the pictures are encrypted.

Tested on 29 December 2026: the main game with one other game on the same PC, each on a server of our own with bots, the main game with VAC; and a normal game with
this interface in a match with bots on one of Valve's servers, with VAC, without being removed. The orders to a seat were also tested between two systems with
network addresses of their own. **Not tested: spectator slots in a match on Valve's servers, pictures between two PCs, and OBS.** Try it in a lobby of your own
before an event.

### Several normal games, put together in OBS

**For tournament developers** · The [observer library](observer/README.md) lets a host request up to six views of one live frame.
It needs a client integration with access to the game renderer. Steam's regular Deadlock does not load it.

Here every view is a normal, unchanged Deadlock on its own computer, with its own Steam account and its own spectator slot (a lobby has eight). OBS or vMix
puts the pictures together, large and small. One page tells each game whom to watch:

![The page for two games: for each one the twelve players, and buttons for the previous player, the camera and the next player](docs/games.jpg)

On every observer's computer:

1. Download this folder as under [Start](#start) and double-click **`seat.py`** in the folder `dock`. Choose a long password, the same one on every computer.
   If Windows asks about Python, allow it, also for public networks if the Windows settings call this network public (they do for many LANs). The window then
   shows this computer's address.
2. Only once: in Steam open **Deadlock → Properties → Launch Options** and enter `+exec multiwatch_observer`. Start Deadlock again.
3. Join the lobby as a spectator and leave Deadlock in front. The game takes keys only while it is in front.

On the director's computer, which has to be another one:

```
python dock/games.py Left=192.168.1.21 Right=192.168.1.22
```

Enter the same password and open `http://127.0.0.1:8791/`. A green dot means that the game takes orders; otherwise the page says why not. The green number is
the last order from this page: the game does not report back whom it shows.

With `--password <password>` the page also opens on a tablet or phone in the network, the first time with `?key=` and the password at the end of its address.
Nothing is encrypted on the way: only for a network without strangers, and never a password that you use elsewhere.

A Stream Deck can open addresses instead: `http://127.0.0.1:8791/do/2/watch/7` shows the seventh portrait from the left in the second game. `next`, `previous` and
`camera` work the same way (`/do/2/next`).

`seat.py` neither reads nor changes the game. It presses keys that Deadlock does not use, as a Stream Deck does, and the game's own key list says what they
do: F13 to F24 are the twelve players, Page Up is the previous player, Page Down the next one, Home the camera. A Stream Deck on the observer's computer can
also send these keys itself. If you use Page Up, Page Down or Home for something else in Deadlock, look at your key settings after the event: whether the game
saves the new keys with the account was not checked.

Tested on 27 December 2026: one normal game with VAC on, in a spectator slot of a server of our own, steered from this page; all twelve numbers and the three
other buttons did the right thing. **Not tested: a lobby on Valve's servers with players in it, and more than one computer.** Try it in a lobby of your own
before an event.

### Your own server without VAC

One computer, one account, one spectator slot and no delay: the game itself draws every view. Double-click **`Multiwatch Match.bat`** on the observer's
computer. It opens

- a match on this computer, with a window that shows the line for the players, and
- the Multiwatch copy. It joins the match and takes a spectator seat by itself, and the second view opens.

The players use their normal Deadlock. They press **F7** for the console, enter the line from the window, for example
`password 1a2b3c; connect 192.168.1.20:27045`, and choose team and hero. If Windows asks about its firewall, allow Deadlock, or nobody can join.

The server starts its countdown of one minute as soon as the first game has joined. So when everybody is there, press **Enter** in the window: the match
begins again with a new countdown. Everybody stays connected, and the players choose team and hero again. The clock waits for them, up to three minutes.

| In the window | |
|---|---|
| **Enter**, later `restart` | begin again from 0:00, with everybody who is there |
| `open` | open the observer's game again after it was closed |
| close the window | end the match |

| Start in a terminal | |
|---|---|
| `"Multiwatch Match.bat" bots` | twelve bots play, to try everything alone |
| `"Multiwatch Match.bat" server` | only the match, for a computer of its own. The observer starts `Multiwatch.bat` on another one and joins with the same line |

So that crosshair, ammunition and abilities show up in the extra views, this server sends every player's abilities to every computer, the players' included.
Whether a player's own screen shows anything of that was not checked, so tell the organisers before a match that counts.

A live server tells a spectator less than a replay does:

- Stamina, "to next level" and the souls a player has not spent yet are missing in the extra views (they show the net worth).
- Abilities appear in an extra view once the main view has been on that player. Step through all twelve players at the start of the match.

In a [local test with 12 bots and one spectator](tests/panorama_probe/README.md), the main view and inset followed different players. Changing either camera left the other on its target. The test also worked with the original engine and server, the Multiwatch HUD and the modified client DLL. Some ability icons were blank until the main camera visited that hero.

## Settings file

`settings.json` holds the values a new copy starts with; changes are used at the next start. What you have chosen in the game's options
counts more, until you reset that page.

| Name | Meaning | Possible values |
|---|---|---|
| `game` | Deadlock's `game` folder | empty = found through Steam |
| `folder` | place of the second game folder | `game` = in the folder of the mod, or `deadlock-multiwatch` on Deadlock's drive if that is another one; any other place must be on Deadlock's drive |
| `start_options` | more start options for the game | |
| `live_main_options`, `live_seat_options` | the same for the main game and the other games of Multiwatch Live; without them, `start_options` counts | |
| `window`: `open`, `hud` | extra views on, small HUDs on | `true`, `false` |
| `window`: `views` | number of extra views | 1 to 5 |
| `window`: `split`, `tiles` | split screen instead of windows; its parts | `true`, `false`; `equal`, `main` (main view larger) |
| `window`: `guide` | the page **Start here** opens by itself, once | `true`, `false` |
| `window`: `messages` | messages at the top of the screen | `all`, `no_warnings`, `none` |
| `window`: `clean` | only the pictures, without names and buttons | `true`, `false` |
| `window`: `sound` | the view you hear | 0 (main view) to 5; -1 = always the active view |
| `window`: `scene` | the scene to start with | 1 to 12; 0 = none |
| `window`: `box` | the game's spectator box, our own small one or none | `game`, `own`, `hidden` |
| `window`: `objectives` | the game's health bars of objectives over a split screen (off as delivered) | `true`, `false` |
| `window`: `x`, `y`, `width` | first place and width of the first window, on a screen 1080 high | width 360 to 1600 |
| `window`: `border`, `shadow` | border and shadow of windows | 0 to 8; `true`, `false` |
| `window`: `border_color` | colour of the border | `team`, `#RRGGBB` or `#RRGGBBAA` |
| `window`: `buttons` | buttons below the portraits, while the mouse pointer is shown | `true`, `false` |
| `places`: `window_2` to `window_5` | place and width of the other windows | `"x y width"`, width 360 to 1600; empty = a free place |
| `show` | parts of the small HUD, as on the page **Overlay** (`status` = the sign when dead, `team` = team beside the name, `name_above` = player and team by the abilities) | `true`, `false` |
| `teams`: `name_1`, `name_2` | names of the teams, 1 = The Hidden King, 2 = The Archmother | up to 24 characters; empty = the game's own |
| `teams`: `logo_1`, `logo_2` | their logos; empty = none | easier in the game or on the dock |
| `teams`: `names`, `logos` | how the names are shown; logos on (off as delivered) | `below`, `instead`, `off`; `true`, `false` |
| `setups` | the scenes, up to twelve, written like the ones that are there. Each of its `views`, the main one first, can have a `player` (1 to 12 from the left, without it whoever is there), a `place`, a `camera` (`"#3"` = saved camera 3) and a `look` | easier in the game |
| `setups`: `look` | what this scene, or one view in it, shows different from `show` and `window`: the names of `show`, and `hud`, `border`, `border_color`, `shadow`, `box`, `objectives` | as there |
| `cameras` | the saved cameras, up to 24: `number`, `name`, `key`, and `at` = `"x y z pitch yaw"` | easier in the game |
| `styles` | the ready-made looks, up to six: a `name`, and in `look` what is different from the values above | as in a scene |
| `dock`: `on`, `port`, `password` | the page for a second screen, OBS or a Stream Deck. With a password other devices can open it too | `true`, `false`; 1024 to 65535; letters, digits, `-` and `_` |
| `keys` | keys, `player_1` to `player_12` for the portraits from left to right | see below; empty = no key; every key only once |
| `view` | what is drawn in the extra views (this made no measurable difference to the frame rate) | `true`, `false` |

Names of keys: `a` to `z`, `0` to `9`, `f1` to `f12`, `pad_0` to `pad_9`, `pad_multiply`, `pad_divide`, `pad_plus`, `pad_minus`, `pad_decimal`,
`comma`, `period`, `slash`, `backslash`, `semicolon`, `apostrophe`, `backquote`, `lbracket`, `rbracket`, `minus`, `equal`, `insert`, `delete`,
`home`, `end`, `pageup`, `pagedown`, `backspace`, `capslock`, `up`, `down`, `left`, `right`. Which of them are free while you watch is listed under
[Options](#options).

## Limits

- Six pictures at most, and the main view of a split screen is always in the upper left corner.
- The extra views show the world as far as the main picture does. If your `gameinfo.gi` sets `r_farz`, this copy already uses it.
- Seasonal snow is missing in the extra views. The game draws it only in the main picture.
- The game shows hit markers only to the player who shoots, so nobody who watches sees them, in the normal game neither.
- In replays from before 24 December 2026 the game itself shows no crosshair, stamina and cast bars. The extra views do not have them there either.
- The camera of an extra view follows over the shoulder at a fixed distance and can look through a wall behind the player.
- The game draws floating names and health bars for the main view. In an extra view they are there only for players whom the player in the main view can see.
- The game colours the whole screen for some things that happen to the player in the main view, for example grey after a death. While other views are open it does not, or all of them would turn grey.
- After a jump backwards in a replay the game itself shows only base values for weapon damage, spirit power and maximum health, for every player and
  in the normal game too.
- While a replay is paused, the same three circles in the main view keep the numbers of the player you watched when you paused. The normal game does
  this too. They are right again as soon as the replay runs.
- The game's "Item purchased" notice covers a part of a window for a few seconds. Drag the window elsewhere if that is in the way.
- In a split screen the game's own messages stay in the main view, and its captions can cover a little of the lower part.

## More

- Fits game versions 6763 and 6965 (25 December 2026). How to adapt it to a new version: [docs/NOTES.md](docs/NOTES.md#a-new-game-version).
- Two faults in the game itself, which crash it when you change players quickly, are fixed in this copy. See [docs/NOTES.md](docs/NOTES.md).
- [install.py](install.py) puts the extra views into a complete separate copy of the game, for recording.
- Tests: `pip install pytest`, then `python -m pytest -q tests`; they also need [Node.js](https://nodejs.org). Rebuilding the C code needs Visual Studio: `native\build.bat`.
- Player names in the pictures are blurred.
