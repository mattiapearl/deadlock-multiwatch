# Multiwatch: several players' views at once in Deadlock

Watch up to six players at the same time: one in the main view and up to five more, in windows on top of it or side by side in a split
screen. Every view has a small copy of its player's own HUD: health, abilities with cooldowns and charges, active items, all items, level and
souls, and in the middle the crosshair with ammunition, stamina, buffs and debuffs, cast bars and effect texts. It works in replays, in
broadcasts of live matches, and when you spectate a match hosted on your computer.

For casters and producers: [setups](#setups) bring back a whole arrangement with one key, any view can be flown with a
[free camera](#free-camera-and-sound), the sound can come from any view, and a [page for a second screen, OBS or a Stream Deck](#dock-second-screen-obs-stream-deck)
does all of this from outside the game.

![Split screen with two players in a live broadcast: Lady Geist on the left, Calico on the right](docs/split.jpg)

![Three windows on top of the main view: Vyper, The Doorman and Rem](docs/windows.jpg)

Every view is one more picture for your computer to draw, so **the frame rate drops with each one**: see [Frame rate](#frame-rate).

## Start

You need Windows and Deadlock on Steam. The start script takes care of the rest.

1. On this page click **Code → Download ZIP**. Right-click the ZIP file and choose **Extract All**.
2. Close Deadlock and open the new folder until you see **`Multiwatch.bat`** (Windows may call it just *Multiwatch*, with two gear wheels).
   Double-click it. It starts Steam if needed, then Deadlock. The first start takes up to a minute longer.
   If [Python](https://www.python.org/downloads/) (3.10 or newer) is missing, the script opens its download page: install it, then double-click again.
3. In the game open a replay: **Profile → Match History → Replay → Watch Replay**.
4. The second view opens by itself, and beside it the page **Start here**. Click an arrangement and a look. That is all.

![The page Start here beside the second view: six arrangements, the looks Simple, Full and Stream, and the four most important keys](docs/start.jpg)

**O** opens and closes this window, **V** hides and shows the views, **J** shows the mouse pointer.

| You want to | Arrangement | Look |
|---|---|---|
| keep an eye on a second player | **One window** (F6) | Simple |
| compare two players | **Side by side** (F8) | Full |
| see a fight from three sides | **One large, two small** (F9) | Simple |
| see a whole team | **Left team** (F10) or **Right team** (F11) | Simple |
| stream or record | any of them | Stream |
| have the normal picture back | **Main view only** (F5) | |

- **Simple**: name, health and abilities, and the respawn time when a player is dead.
- **Full**: also level, souls, items, buffs and debuffs, crosshair, stamina and cast bars. This is how the mod is delivered.
- **Stream**: like Full, but with the name in the picture and a border in the colour of the team, and without buttons, messages and the game's
  spectator box.

Try them freely: if you change something by hand in the [options](#options), a button **Yours** next to the looks brings that back.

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
| `Multiwatch.bat remove` | deletes the second game folder, with your choices in the game and the replays you downloaded in this copy |

**A new version of the mod:** extract the new ZIP over the old folder. What you have chosen in the game stays; `settings.json` is replaced. With git
it is `git clone https://github.com/mattiapearl/deadlock-multiwatch.git` once, and `git pull` for each new version.

**Your normal Deadlock is only read, never changed.** The changed files are in a second, small game folder of about 650 MB: `game` in the folder of
the mod, or `deadlock-multiwatch` on Deadlock's drive if the mod is on another one. Everything else is read from your normal installation. After a
game update the folder is renewed at the next start. If the mod does not fit the new version, it says so and changes nothing.

The second copy starts with your normal settings and keys. What you change in it stays in it: your settings and keys in Steam Cloud are left
alone. (Only the game's own list of hero builds is refreshed there, as at every normal start.)

## In the game

The second view is there as soon as you watch a replay or have chosen "Spectate". For the mouse pointer press **J** ("Enable Cursor"); with this
copy that also works with the free camera ("Fly Cam").

| Key | Mouse | |
|---|---|---|
| **V** | button at the right edge | close all extra views, and open them again |
| **N** | **+** in the title bar; right click on the small button below a portrait | one more view |
| **L** | half-and-half button in the title bar or at the right edge | split screen, and back to windows |
| | × in the title bar | close this view |
| **T** | click on a view | choose the active view. The keys below act on it |
| **.** and **,** | → and ← in the title bar | next and previous player |
| **1** to **9**, **0**, **-**, **+** on the numeric keypad | small button below a portrait at the top | show this player; the keys follow the portraits from left to right |
| **X** | swap button in the title bar | make the active view the main view (the two change places) |
| **F** | camera button in the title bar | free camera for the active view, and back to its player |
| **E** | speaker button in the title bar | sound from the active view, and back to the main view |
| **F5**, **F6**, **F8** to **F11** | drawings on the options page **Setups** | a whole arrangement, see [Setups](#setups) |
| **H** | eye button in the title bar | the small HUDs on or off |
| **O** | gear in the title bar; right click on a view | options |
| | ↗ in the title bar | windows: next size (480, 640, 800, 960). Split screen: equal parts, or the main view larger |
| | drag the title bar or the picture | move a window |
| | drag a corner | any size from 360 to 1600 wide |

The buttons below the portraits are there while the mouse pointer is shown; the options can change that. The main view keeps the game's own
controls, also the row of numbers above the letters. The extra views hide while the shop, the scoreboard or the menu is open, and the keys do
nothing while you type a chat message.

For the console or your own `bind`: `mw_toggle`, `mw_add`, `mw_split`, `mw_select`, `mw_next`, `mw_prev`, `mw_swap`, `mw_hud`, `mw_size`,
`mw_camera`, `mw_sound`, `mw_options`, `mw_off`, `mw_clean`, `mw_messages`, `mw_setup1` … `mw_setup12`, `mw_setup_next`, `mw_setup_prev`, `mw_setup_save`,
`mw_inset1` … `mw_inset24` (player for the active view) and `mw_main1` … `mw_main24` (player for the main view).

## Setups

A setup is a whole arrangement: how many views, windows or split screen, places and sizes, where the sound comes from, free cameras where they
stand, and the players if you like. One key brings it back.

| Key | As delivered |
|---|---|
| **F5** | Main view only |
| **F6** | One window |
| **F8** | Side by side |
| **F9** | One large, two small |
| **F10** | Left team: its six players |
| **F11** | Right team: its six players |

![The page Setups: a drawing, a name and a key for every setup](docs/setups.jpg)

**Options → Setups** shows each one as a small drawing. Click the drawing to use it, change its name or its key, let what is on the screen now take
its place, or delete it (these two need a second click). **Save this screen** adds a new one that keeps whichever players are there;
**Save it with these players** remembers the players too, by their place in the top bar. There is room for twelve. The page **Keys** also has
keys for the next and the previous setup and for the **clean picture**: only the pictures, without names and buttons.

## Free camera and sound

- **F** gives you the free camera of the active view: mouse to look, **W A S D** to fly, **Shift** up, **Ctrl** down, **Space** for the next player.
  **F** once more goes back to the player. In the main view this is the game's own "Fly Cam". The other views use the same keys, the same speed
  (`citadel_observer_roaming_speed` in the console) and your mouse settings, and there the mouse wheel makes the camera faster or slower.
- Every view can have its own free camera. **T** goes on to the next view, and the camera you leave stays where it is.
- While you steer the camera of an extra view, the game does not get these keys and the mouse. While you type in the chat or the console,
  the camera stands still. With the mouse pointer on the screen (**J**), hold the right button to look around.
- **E** lets you hear the active view: from its place, with the ears of its player, and with the sounds of the hits this player gives and takes.
  **Options → Views → Sound from** can also follow the active view all the time. There is one sound for the whole game, so it is always one view.
- The main view cannot stay with a dead player; the game then picks another one. The extra views can.

## Dock: second screen, OBS, Stream Deck

While the game runs, **`http://127.0.0.1:8790/`** on the same computer is a page for all this. Nothing of it shows in the picture of the game.
The page takes its portraits, pictures and typefaces from your installed Deadlock.

The tab **Views** has the players, the views on the screen, your setups and the switches:

![The tab Views: the players of both teams, the views on the screen, setups and switches](docs/dock.jpg)

The tab **Overlay** has the ready-made looks and everything that the extra views show. A click on a part in the drawing, or on its tile, switches it off or on: name, health,
level, souls, abilities, active items, passive items, all items, buffs, crosshair with ammunition, stamina, cast bars, respawn time. Below the drawing are
border, rounded corners and shadow with their colours. At the right are the title bar (or name and buttons inside the picture), the buttons below the
portraits and the spectator box. The game changes at once and remembers it, as with the [options](#options) in the game.

![The tab Overlay: a drawing of a small window, border, corners and shadow below it, a tile for every part at the right](docs/overlay.jpg)

| Where | How |
|---|---|
| second screen | open the address in any browser |
| OBS | **Docks → Custom Browser Docks**, and enter the address; with `#overlay` at its end the dock opens on that tab. If the dock is empty after the start of the game, refresh it once |
| Stream Deck | a **Website** button with an address from **Stream Deck addresses** at the end of the page, for example `http://127.0.0.1:8790/do/setup/2`, `…/do/player/7`, `…/do/style/stream` (a ready-made look) or `…/do/set/items` (items off or on), and **GET request in background** ticked |
| tablet or another computer | set a `password` under `dock` in [settings.json](#settings-file), and put `?key=` and the password at the end of every address. Windows may ask about its firewall. Nothing is encrypted on the way: only for your own network |

Without a password only this computer can open the page. It was tested in a browser, not yet in OBS or with a real Stream Deck.
A button that cannot do anything at the moment says why ("Haze is dead and cannot be in the main view before the respawn"), and what it asked for does not happen later either.

## The game's spectator box

The box at the top right, with the watched player and the game's keys, is yours to change: **Options → Box** keeps it, hides it, or puts our own in its place.
Ours shows the watched player, the setup in use and the view you hear, your setups to click on, the keys of the extra views and the game's keys. Each of
these can be left out, and the box can be in the left or in the right corner. In a split screen only the pictures have names, without a box.

![Our own box with the player, the setups and the keys](docs/box.jpg)

## Split screen

| Pictures | Equal parts | Main view larger |
|---|---|---|
| 2 | two halves | two thirds and one third |
| 3 | one half and two quarters | two thirds, and two on top of each other |
| 4 | four quarters | two thirds, and three on top of each other |
| 5 | two above, three below | one large, one beside it, three below |
| 6 | two rows of three | one large, five around it |

![Split screen with six players and a larger main view; names and controls are inside the pictures](docs/split-six.jpg)

- The main view is always in the upper left corner. No player is shown twice.
- The minimap is in the last part, or in the main view when that is larger.
- All parts show the same field of view for their shape, by the same rule as your normal picture. If your `gameinfo.gi` sets a wider one
  (`r_aspectratio`), the parts follow. A window is closer to its player.
- Name and buttons can lie **inside the picture**, without a bar: **Options → Look → Title bar → Inside**. Choose name, controls or both, buttons or
  a list of your keys, and the corner: at the outer edge of the screen, top left or top right.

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
the rate now and before. Another notice comes when the rate stays below 40. The tooltips of the buttons and the page **Views** show the current rate.

**To turn this off**: click **Don't show again** in the notice (hold **Ctrl** for the mouse pointer), or choose **Options → Views → Messages → No warnings**.
**None** also turns off short messages such as the name of a setup.

If it is too slow: fewer views, a lower resolution, or a shorter view distance, for example `r_farz 7000` in the console while a replay runs.

## Options

Press **O**, click the gear, right-click a view, or choose **MORE VIEWS** in the Esc menu. The Esc menu has it in the hideout too, so you
can set everything before you watch something.

![The Esc menu with the line MORE VIEWS below SETTINGS](docs/esc-menu.jpg)

![The pages Views, Look, Player, Portraits, Box and Keys, each with a preview at the top](docs/options.jpg)

Every change shows at once, in the views and in the preview, and is remembered (only a change in the last two seconds before
the game closes can get lost). **Reset this page** goes back to `settings.json`. What the views show and how they look can also be set on a
second screen, on the tab **Overlay** of the [dock](#dock-second-screen-obs-stream-deck).

| Page | What you can set |
|---|---|
| **?** (Start here) | six arrangements, the ready-made looks and the most important keys, see [Start](#start). It opens by itself the first time; the switch at the bottom brings it back at the next start. |
| **Setups** | ready arrangements with a name and a key, see [Setups](#setups), and the address of the dock. |
| **Views** | extra views on or off; windows or split screen; one to five extra views; equal parts or the main view larger; where the sound comes from; all messages, no warnings or none; the clean picture. The preview is a map of the screen with the name of the player in every view. |
| **Look** | title bar always, only while the mouse is on the view, **inside** the picture, or never; what is inside and in which corner; border and its colour; rounded corners; shadow, its strength and colour. The first dot in a row of colours stands for the colour of the player's team. Border, corners and shadow are for windows. |
| **Player** | what the views show about their players: name, health, level, souls, abilities, active items, cooldowns of passive items, all items, buffs and debuffs, crosshair and ammunition, stamina, cast bars and effect texts, a sign with the respawn time when dead. Or the whole small HUD off at once. |
| **Portraits** | when the buttons below the portraits are there: always, with the mouse pointer, while Ctrl is held down, or never. The button at the right edge follows the same choice; with "never", open the views with **V** or from the Esc menu. And one key for each of the twelve portraits. |
| **Box** | the game's spectator box, our own or none; the corner and the parts of our own. |
| **Keys** | all other keys. Click a field, then press the new key; × leaves the action without a key. |

![Three looks: as delivered; name and controls inside the picture, with a green border and round corners; only the picture with the name and fewer parts of the HUD](docs/looks.jpg)

- Without a title bar, move a window by dragging the picture. A gear for the options is at the right edge while the mouse pointer is shown.
- **Hold Ctrl** also shows the mouse pointer for as long as you hold the key. With the free camera Ctrl is the game's own key for flying down
  as well.
- A click next to the windows is the game's own "next player" for the main view.
- The game keeps some keys for itself while you watch. These work: E F G H I L N O Q R T V X Y Z, F5, F6, F8 to F12, the numeric keypad,
  comma, period, slash, backslash, backquote, both square brackets, Insert, Delete, Home, End, Page Up, Page Down, Caps Lock, Backspace.

## Live matches

The extra views need a changed `client.dll`, so this copy always runs with `-insecure`, that is without Valve Anti-Cheat.
**Servers with VAC refuse it.** Never try to get around that: it could cost you your account. A live match can still be watched as a broadcast. That is a
stream about 20 to 25 seconds behind, like a replay that is still being written, and no game server is involved.

| Match | Works? |
|---|---|
| broadcast of a live match (`playcast "<address>"` in the console) | yes, tested with a normal match and with Street Brawl |
| live matches in the game's Watch list | not tested; if the game opens the broadcast, they work too |
| spectator slot of a match hosted on your computer with this copy | yes, tested |
| on a server that runs without VAC (`-insecure`) | should work, not tested |
| spectator slot on Valve's servers, also of a custom lobby | no; watch the broadcast or the replay |

![Live Street Brawl match watched as a broadcast: Violet with 20 items and five active items in one quarter of a split screen](docs/spectating.jpg)

If you play yourself (on a team), the extra views switch themselves off.

To try the spectator slot with bots on your own computer: open the console (F7), enter `mw_botmatch`, choose **Spectate** when the match has loaded,
then enter `mw_bots`. A server sends less about players you are not watching in the main view: "to next level" and the souls a player has not spent yet
are missing in the extra views (they show the net worth).

## Settings file

`settings.json` holds the values a new copy starts with; changes are used at the next start. What you have chosen in the game's options
counts more, until you reset that page.

| Name | Meaning | Possible values |
|---|---|---|
| `game` | Deadlock's `game` folder | empty = found through Steam |
| `folder` | place of the second game folder | `game` = in the folder of the mod, or `deadlock-multiwatch` on Deadlock's drive if that is another one; any other place must be on Deadlock's drive |
| `start_options` | more start options for the game | |
| `window`: `open`, `hud` | extra views on, small HUDs on | `true`, `false` |
| `window`: `views` | number of extra views | 1 to 5 |
| `window`: `split`, `tiles` | split screen instead of windows; its parts | `true`, `false`; `equal`, `main` (main view larger) |
| `window`: `guide` | the page **Start here** opens by itself, once | `true`, `false` |
| `window`: `messages` | messages at the top of the screen | `all`, `no_warnings`, `none` |
| `window`: `clean` | only the pictures, without names and buttons | `true`, `false` |
| `window`: `sound`, `sound_follows` | the view you hear; always hear the active one | 0 (main view) to 5; `true`, `false` |
| `window`: `box`, `box_corner` | the game's spectator box, our own or none; the corner of our own | `game`, `own`, `hidden`; `left`, `right` |
| `window`: `box_name`, `box_state`, `box_setups`, `box_keys`, `box_game_keys` | parts of our own box: player, setup in use and view you hear, setups, our keys, the game's keys | `true`, `false` |
| `window`: `x`, `y`, `width` | first place and width of the first window, on a screen 1080 high | width 360 to 1600 |
| `window`: `bar` | title bar | `always`, `hover`, `inside`, `never` |
| `window`: `inside`, `inside_controls`, `inside_corner` | with `inside`: what is in the picture, how, and where | `both`, `name`, `controls`; `buttons`, `keys`; `outer`, `left`, `right` |
| `window`: `border`, `corners`, `shadow` | border, rounded corners, shadow | 0 to 8, 0 to 24, 0 to 48 |
| `window`: `shadow_strength` | how dark the shadow is, in percent | 0 to 100 |
| `window`: `border_color`, `shadow_color` | colours | `team` or `#RRGGBB`; the border also `#RRGGBBAA` |
| `window`: `buttons` | buttons below the portraits and at the right edge | `always`, `pointer`, `ctrl`, `never` |
| `places`: `window_2` to `window_5` | place and width of the other windows | `"x y width"`, width 360 to 1600; empty = a free place |
| `show` | parts of the small HUD, as on the page **Player** (`status` = the sign when dead) | `true`, `false` |
| `setups` | the setups, up to twelve, written like the ones that are there. `player`: 1 to 12 from the left, without it whoever is there | easier in the game |
| `styles` | the ready-made looks, up to six, written like the ones that are there: a `name`, and under `window` and `show` what is different from the values above | everything about look and content, not places, sound or setups |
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
- Screen effects of the main view, such as a colour tint, can show in the extra views as well.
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
