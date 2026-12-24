# Multiwatch: a second player's view in Deadlock

One player fills the screen, a second one plays in a window on top, with a small copy of their own HUD: health, abilities with
cooldowns and charges, active items, all items, level and souls. It works in replays and when you spectate a match from a
spectator slot.

![Replay: Rem in the main view, Vyper in the window](docs/replay.jpg)

## Start

You need Windows, Deadlock on Steam and [Python](https://www.python.org/downloads/) 3.10 or newer, nothing else.

1. Get this repository, **Code → Download ZIP** or `git clone https://github.com/mattiapearl/deadlock-multiwatch.git`, and put it on the
   drive that Deadlock is on. (If it has to be on another drive, set `folder` in [settings.json](#settings-file) first.)
2. Start Steam and sign in. Close Deadlock.
3. Double-click **`Multiwatch.bat`**.

| Command | What it does |
|---|---|
| `Multiwatch.bat` | starts Deadlock with the second view |
| `Multiwatch.bat 123456789` | the same, straight into a replay you have downloaded (its match number) |
| drop a `.dem` file on `Multiwatch.bat` | the same with that file |
| `Multiwatch.bat update` | only brings the second game folder up to date |
| `Multiwatch.bat remove` | deletes the second game folder, with your choices in the game and the replays you downloaded in this copy |

**Your normal Deadlock is only read, never changed.** The changed files are in a second, small game folder (`game`, about 650 MB);
everything else is read from your normal installation. After a game update the folder is renewed at the next start. If the mod does
not fit the new version, it says so and changes nothing.

The second copy starts with your normal settings and keys. What you change in it stays in it: your settings and keys in Steam Cloud are left
alone. (Only the game's own list of hero builds is refreshed there, as at every normal start.)

## In the game

The window is there as soon as you watch a replay or have chosen "Spectate". For the mouse pointer press **J** ("Enable Cursor"); with this
copy that also works with the free camera ("Fly Cam").

| Key | Mouse | |
|---|---|---|
| **V** | × in the title bar; button at the right edge | close and open the window |
| **.** and **,** | → and ← in the title bar | next and previous player |
| **1** to **9**, **0**, **-**, **+** on the numeric keypad | small button below a portrait at the top | show this player in the window; the keys follow the portraits from left to right |
| **X** | swap button in the title bar | swap the window with the main view |
| **H** | eye button in the title bar | the player's small HUD on or off |
| **O** | gear in the title bar; right click on the window | options |
| | drag the title bar or the picture | move the window |
| | drag a corner | any size from 360 to 1600 wide |
| | ↗ in the title bar | next size (480, 640, 800, 960) |

The buttons below the portraits are there while the mouse pointer is shown; the options can change that. The main view keeps the game's own
controls, also the row of numbers above the letters. The window hides while the shop, the scoreboard or the menu is open, and the keys do
nothing while you type a chat message.

For the console or your own `bind`: `mw_toggle`, `mw_next`, `mw_prev`, `mw_swap`, `mw_hud`, `mw_size`, `mw_options`, `mw_off`, `mw_inset1` …
`mw_inset24` (player for the window) and `mw_main1` … `mw_main24` (player for the main view).

## Options

Press **O**, click the gear, right-click the window, or choose **SECOND VIEW** in the Esc menu. The Esc menu has it in the hideout too, so you
can set everything before you watch something.

![The Esc menu with the line SECOND VIEW below SETTINGS](docs/esc-menu.jpg)

![The four pages Window, Player, Portraits and Keys, each with a preview at the top](docs/options.jpg)

Every change shows at once, in the window and in the preview, and is remembered (only a change in the last two seconds before
the game closes can get lost). **Reset this page** goes back to `settings.json`.

| Page | What you can set |
|---|---|
| **Window** | the second view on or off; title bar always, only while the mouse is on the window, or never; border and its colour; rounded corners; shadow, its strength and colour. The first dot in a row of colours stands for the colour of the player's team. |
| **Player** | what the window shows about the player: name, health, level, souls, abilities, active items, cooldowns of passive items, all items, a sign with the respawn time when dead. Or the whole small HUD off at once. |
| **Portraits** | when the buttons below the portraits are there: always, with the mouse pointer, while Ctrl is held down, or never. The button at the right edge follows the same choice; with "never", open the window with **V** or from the Esc menu. And one key for each of the twelve portraits. |
| **Keys** | all other keys. Click a field, then press the new key; × leaves the action without a key. |

![Three looks: as delivered; green border and round corners without title bar; only the picture with fewer parts of the HUD](docs/looks.jpg)

- Without a title bar, move the window by dragging the picture. A gear for the options is at the right edge while the mouse pointer is shown.
- **Hold Ctrl** also shows the mouse pointer for as long as you hold the key. With the free camera Ctrl is the game's own key for flying down
  as well.
- A click next to the window is the game's own "next player" for the main view.
- The game keeps some keys for itself while you watch. These are free: E F G H I L N O Q R T V X Y Z, F5, F6, F8 to F12, the numeric keypad,
  comma, period, slash, backslash, backquote, both square brackets, Insert, Delete, Home, End, Page Up, Page Down, Caps Lock, Backspace.

## Spectating a live match

![Live match with bots, seen from the spectator slot: Deadman Danny in the main view, Rat King in the window](docs/spectating.jpg)

The second view needs a changed `client.dll`, so this copy always runs with `-insecure`, that is without Valve Anti-Cheat.
**Servers with VAC refuse it.** What that means:

| Match | Works? |
|---|---|
| hosted on your computer with this copy | yes, tested |
| on a server that runs without VAC (`-insecure`) | should work, not tested |
| on Valve's servers, also the spectator slot of a custom lobby | no; watch the replay afterwards |
| live matches in the game's Watch list | not tested; they are streams, not server connections, so they may work |

Never try to get around that: it could cost you your account. If you play yourself (on a team), the second view switches itself off.

To try it with bots on your own computer: open the console (F7), enter `mw_botmatch`, choose **Spectate** when the match has loaded,
then enter `mw_bots`.

A server sends less about players you are not watching in the main view: "to next level" and the souls a player has not spent yet are
missing in the window (it shows the net worth). Cooldowns are there in matches hosted with this copy; on other servers they appear
only for players you have had in the main view.

## Settings file

`settings.json` holds the values a new copy starts with; changes are used at the next start. What you have chosen in the game's options
counts more, until you reset that page.

| Name | Meaning | Possible values |
|---|---|---|
| `game` | Deadlock's `game` folder | empty = found through Steam |
| `folder` | place of the second game folder | must be on the same drive as Deadlock |
| `start_options` | more start options for the game | |
| `window`: `open`, `hud` | second view on, small HUD on | `true`, `false` |
| `window`: `x`, `y`, `width` | first place and width, on a screen 1080 high | width 360 to 1600 |
| `window`: `bar` | title bar | `always`, `hover`, `never` |
| `window`: `border`, `corners`, `shadow` | border, rounded corners, shadow | 0 to 8, 0 to 24, 0 to 48 |
| `window`: `shadow_strength` | how dark the shadow is, in percent | 0 to 100 |
| `window`: `border_color`, `shadow_color` | colours | `team` or `#RRGGBB`; the border also `#RRGGBBAA` |
| `window`: `buttons` | buttons below the portraits and at the right edge | `always`, `pointer`, `ctrl`, `never` |
| `show` | parts of the small HUD, as on the page **Player** (`status` = the sign when dead) | `true`, `false` |
| `keys` | keys, `player_1` to `player_12` for the portraits from left to right | see below; empty = no key; every key only once |
| `view` | what is drawn in the second view (this made no measurable difference to the frame rate) | `true`, `false` |

Names of keys: `a` to `z`, `0` to `9`, `f1` to `f12`, `pad_0` to `pad_9`, `pad_multiply`, `pad_divide`, `pad_plus`, `pad_minus`, `pad_decimal`,
`comma`, `period`, `slash`, `backslash`, `semicolon`, `apostrophe`, `backquote`, `lbracket`, `rbracket`, `minus`, `equal`, `insert`, `delete`,
`home`, `end`, `pageup`, `pagedown`, `backspace`, `capslock`, `up`, `down`, `left`, `right`. Which of them are free while you watch is listed under
[Options](#options).

## Limits

- The window is a second full picture for the computer. Measured with game version 6916 in a running replay at 2560×1440, with many other
  programs open and a 640-wide window: about 76 frames per second with the window closed, 54 with it open. A larger window costs a little
  more, the small HUD next to nothing.
- The window shows the world as far as the main picture does. A shorter view distance makes both cheaper: `r_farz 7000` in the console while a
  replay runs. If your `gameinfo.gi` sets `r_farz`, this copy already uses it.
- Seasonal snow is missing in the window. The game draws it only in the main picture.
- Sound is always that of the main view.
- The camera in the window follows over the shoulder at a fixed distance and can look through a wall behind the player.
- When the player in the main view can see the player in the window, the game also draws that player's floating name and health bar in the window.
- Screen effects of the main view, such as a colour tint, can show in the window as well.
- After a jump backwards in a replay the game itself shows only base values for weapon damage, spirit power and maximum health, for every player and
  in the normal game too.
- While a replay is paused, the same three circles in the main view keep the numbers of the player you watched when you paused. The normal game does
  this too. They are right again as soon as the replay runs.
- The game's "Item purchased" notice covers a part of the window for a few seconds. Drag the window elsewhere if that is in the way.
- One window.

## More

- Fits game versions 6763 and 6957 (24 December 2026). How to adapt it to a new version: [docs/NOTES.md](docs/NOTES.md#a-new-game-version).
- Two faults in the game itself, which crash it when you change players quickly, are fixed in this copy. See [docs/NOTES.md](docs/NOTES.md).
- [install.py](install.py) puts the second view into a complete separate copy of the game, for recording.
- Tests: `pip install pytest`, then `python -m pytest -q tests`. Rebuilding the C code needs Visual Studio: `native\build.bat`.
- Player names in the pictures are blurred.
