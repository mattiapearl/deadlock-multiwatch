"""install.py <game folder (the one containing citadel/)> apply | restore | status [settings.json]

Puts the second view into a complete, separate copy of Deadlock (for example the recorder's copy). To watch replays or matches use
Multiwatch.bat instead: it needs no copy and leaves the normal game alone.
apply   : checks and patches client.dll, server.dll and engine2.dll (the originals stay next to them as *.multiwatch-backup), adds the
          HUD window as a new citadel/addons/pakNN_dir.vpk and the console commands as citadel/cfg/multiwatch.cfg
restore : puts the originals back and removes everything this script and the window have added
To change settings: restore, edit settings.json, apply. The game must not be running. Start such a copy with -insecure: without it, it runs with VAC."""
import json, re, sys, tempfile
from pathlib import Path
import play

here = Path(__file__).resolve().parent
WINDOW = 'citadel/cfg/multiwatch_window.txt'                                    # written by the window itself


def steams_own(game):
    try:
        return play.find_game({}).resolve() == game
    except play.Problem:
        return False


def main(args):
    if len(args) < 2 or args[1] not in ('apply', 'restore', 'status'):
        raise play.Problem(__doc__)
    game, action, settings = Path(args[0]).resolve(), args[1], Path(args[2]) if len(args) > 2 else here / 'settings.json'
    record, addons = game / 'citadel/multiwatch_install.json', game / 'citadel/addons'
    dlls = {game / name: (game / f'{name}.multiwatch-backup', patch) for name, patch in play.PATCHED.items()}
    state = json.loads(record.read_text(encoding='utf-8')) if record.exists() else None
    if action != 'status':
        for place in (*dlls, addons, game / 'citadel/cfg'):
            if not place.resolve().is_relative_to(game):
                raise play.Problem(f'{place} is a link to another place.')
    if action == 'status':
        print('installed' if state else 'not installed', state or '')
    elif action == 'apply':
        if 'steamapps' in (part.lower() for path in (Path(args[0]).absolute(), game) for part in path.parts) or steams_own(game):
            raise play.Problem('This is the Deadlock that Steam keeps. It would no longer start normally; use Multiwatch.bat instead.')
        if state or any(backup.exists() for backup, _ in dlls.values()):
            raise play.Problem('Already installed. Run restore first.')
        for f in ('citadel/cfg/multiwatch.cfg', WINDOW):
            if (game / f).exists():
                raise play.Problem(f'{f} is already there, but not from this script. Move it away first.')
        if 'citadel/addons' not in (game / 'citadel/gameinfo.gi').read_text(errors='replace'):
            print('WARNING: gameinfo.gi has no "citadel/addons" search path; the window will not load until it is added')
        # everything that can fail comes before the first change
        new = {dll: patch(dll.read_bytes()) for dll, (_, patch) in dlls.items()}
        with tempfile.TemporaryDirectory() as out:
            vpk, cfg = (f.read_bytes() for f in play.build.build(game, settings, Path(out)))
        name = next(f'pak{i:02d}_dir.vpk' for i in range(1, 100) if not (addons / f'pak{i:02d}_dir.vpk').exists())      # never overwrite another mod
        added = {f'citadel/addons/{name}': vpk, 'citadel/cfg/multiwatch.cfg': cfg}
        record.write_text(json.dumps({'added': list(added), 'made_addons_dir': not addons.exists()}), encoding='utf-8')
        for f, data in added.items():
            play.fresh(game / f).write_bytes(data)
        for dll, (backup, _) in dlls.items():
            dll.rename(backup)                                                  # the original itself is never written to: it may have another name elsewhere
            dll.write_bytes(new[dll])
        print(f'installed: {name}, cfg/multiwatch.cfg. Start the copy with  -insecure -novconsole +exec multiwatch')
    else:                                                                       # also after an apply that was cut off
        if not state:
            raise play.Problem('Nothing to restore.')
        for f in state['added']:                                                # only what apply can have added
            if not re.fullmatch(r'citadel/(addons/pak\d\d_dir\.vpk|cfg/multiwatch\.cfg)', f):
                raise play.Problem(f'{record.name} has been changed: {f} is not from this script. Nothing was restored.')
        for dll, (backup, _) in dlls.items():
            if backup.exists():
                backup.replace(dll)
        for f in (*state['added'], WINDOW):
            (game / f).unlink(missing_ok=True)
        if state['made_addons_dir'] and addons.is_dir() and not any(addons.iterdir()):
            addons.rmdir()
        record.unlink()
        print('restored')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (play.Problem, play.patcher.PatchError, ValueError) as e:
        raise SystemExit(str(e))
