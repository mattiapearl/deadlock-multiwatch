# deadlock-multiwatch: working notes for Claude

- README.md: what it does and how to use it. docs/NOTES.md: how it works, what the game does, what was tested.
- Never patch the user's Steam install; `play.py` only reads it. Second folder: `game/` (generated, not in git), made by `python play.py update`.
- Full test copy, version 6763: `D:/DeadlockReplayRecorder/build6763/game`. `install.py … apply` before a test, always `install.py … restore` after it.
- Patched client: only with `-insecure`, only replays, broadcasts of live matches (`playcast`, only from `*.steamcontent.com`; no game server is involved) and matches hosted on this computer. Never connect it to other people's or Valve's game servers, never work on a way around VAC.
- Never quit a copy with an unpatched `engine2.dll` normally: it overwrites the user's settings in Steam Cloud. End the process.
- No matches and no long game sessions just to test something (the user's rule, 24 December 2026). What a test cannot show offline: one short look at a replay.
- One GPU test at a time. Game windows go to the second monitor; in `settings/cfg/video.txt` of a test folder set `coop_fullscreen` and `fullscreen` to 0, else the start options for the window are ignored.
- No fixed addresses: whatever `patcher.py` needs, it looks up, and it raises PatchError when the result is not unique. A new game version: `python patcher.py <client.dll>` shows what no longer fits.
- Offline tests: `python -m pytest -q tests` (installed game, read only), and with `MW_GAME=D:/DeadlockReplayRecorder/build6763/game`.
- Choices (window, HUD parts, keys): add them to `CHOICES` in `build.py`, `settings.json` and README.md; the panel is in `ui/multiwatch.js`.
- The tests run `ui/multiwatch.js` on a stand-in for the game's UI (`tests/panorama.js`, needs Node.js). It shows what the script does, not how it looks.
- Dock: `dock/dock.py` (server), `dock/dock.html` (page) and `dock/art.py` (pictures and typefaces, read from the installed game; never add such a file to the repository); `tests/test_dock.py` runs the real server against `tests/fake_game.py`, without the game.
- What a view shows about its player can reach a panel in four ways (docs/NOTES.md, "HUD"). Compare a new part with the main view while both watch the same player.
- C code: edit `native/multiwatch.c`, then `native\build.bat` (Visual Studio); `multiwatch.obj` belongs in git, users have no compiler.
- `MW_DEV=<script>` for `build.py` appends a script to the window's script (live console for development).
- `tools/disrange.py` and `tools/xref.py`: small helpers to look into a DLL (disassemble a range, find references).
- Repository: https://github.com/mattiapearl/deadlock-multiwatch (private, branch `master`). `old/` on the first author's computer (first version, with pictures that show real names and possibly bytes of the game) stays out of it.
- Pictures for the docs: blur the names of real players and the match number.
