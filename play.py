"""Multiwatch: starts Deadlock with the extra views, and beside it the page for a second screen, OBS or a Stream Deck (dock/dock.py).

  Multiwatch.bat                 start the game
  Multiwatch.bat <replay>        start it with a replay: a .dem file, or the match number of a replay you have downloaded
  Multiwatch.bat update          only bring the second game folder up to date
  Multiwatch.bat remove          delete the second game folder

Your normal Deadlock is only read, never changed. The changed files go into a small second game folder (about 650 MB): "game" next
to this file, or "deadlock-multiwatch" on the drive of Deadlock if that is another one. Everything else is read from the normal
installation. After a game update, or a change in settings.json, the second folder is brought up to date at the next start."""
import ctypes, hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, winreg
from ctypes import wintypes
from pathlib import Path
import build, patcher

here = Path(__file__).resolve().parent
settings_file = Path(os.environ.get('MULTIWATCH_SETTINGS', here / 'settings.json'))
APP = '1422450'
PATCHED = {'citadel/bin/win64/client.dll': patcher.patch, 'citadel/bin/win64/server.dll': patcher.patch_server, 'bin/win64/engine2.dll': patcher.patch_engine,
           'bin/win64/scenesystem.dll': patcher.check_scenesystem}
PROGRAMS = 'bin/win64', 'citadel/bin/win64'
LEAVE_OUT = re.compile(r'deadworks|\.(mdmp|dem|pdb|multiwatch-backup)$', re.I)        # crash dumps and the like


RUNNING = 'Deadlock is running. Close it first.'


class Problem(Exception):
    """shown to the user as it is"""


def steam(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam' + key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def running(program):
    class Entry(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD), ('heap', ctypes.c_size_t), ('module', wintypes.DWORD),
                    ('threads', wintypes.DWORD), ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD), ('name', wintypes.WCHAR * 260)]
    k = ctypes.WinDLL('kernel32')
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = wintypes.HANDLE, ctypes.POINTER(Entry)
    k.CloseHandle.argtypes = wintypes.HANDLE,
    snapshot, e, found = k.CreateToolhelp32Snapshot(2, 0), Entry(ctypes.sizeof(Entry)), False
    more = k.Process32FirstW(snapshot, e)
    while more and not found:
        found = e.name.lower() == program
        more = k.Process32NextW(snapshot, e)
    k.CloseHandle(snapshot)
    return found


def find_game(settings):
    folders = [Path(settings['game'])] if settings.get('game') else []
    libraries = Path(steam('', 'SteamPath') or '') / 'steamapps/libraryfolders.vdf'
    if not folders and libraries.is_file():
        folders = [Path(p.replace('\\\\', '\\')) / 'steamapps/common/Deadlock/game' for p in re.findall(r'"path"\s+"([^"]+)"', libraries.read_text(encoding='utf-8'))]
    for folder in folders:
        if (folder / 'citadel/bin/win64/client.dll').is_file():
            return folder
    raise Problem('Deadlock was not found. Install it in Steam first. If it is installed, enter its game folder in settings.json, for example  "game": "D:/SteamLibrary/steamapps/common/Deadlock/game"')


def second_folder(settings, game):
    """next to this file, unless settings.json names another place; but on the drive of the game, because it finds its files only from there"""
    name, drive = settings.get('folder') or 'game', game.absolute().drive if game else here.drive
    return (here / name).resolve() if name != 'game' or drive.lower() == here.drive.lower() else Path(drive + '/deadlock-multiwatch')


def wait_for_steam():
    ready = lambda: running('steam.exe') and steam(r'\ActiveProcess', 'ActiveUser')
    if ready():
        return
    print('Waiting for Steam. Sign in if it asks you to.', flush=True)
    program = steam('', 'SteamExe')
    if program and not running('steam.exe'):
        os.startfile(program, arguments='-silent')
    for _ in range(300):
        time.sleep(1)
        if ready():
            return time.sleep(5)                                                # a game that starts in the same moment does not find it yet
    raise Problem('Steam is not running or not signed in. Start Steam, then try again.')


def programs(game):
    """the files that must lie next to the changed DLLs: paths relative to the game folder"""
    return sorted(f.relative_to(game).as_posix() for sub in PROGRAMS for f in (game / sub).rglob('*') if f.is_file() and not LEAVE_OUT.search(f.name))


def fresh(path):
    """the place for a new file, so that nothing is ever written into a file that has another name somewhere else"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    return path


def copy(source, target):
    source, target = Path(source), fresh(Path(target))
    shutil.copyfile(source, target)
    os.utime(target, ns=(source.stat().st_atime_ns, source.stat().st_mtime_ns))


def note(folder):
    """what update() has written down in the second game folder; empty if the folder is not one of ours"""
    try:
        n = json.loads((folder / 'multiwatch.json').read_text(encoding='utf-8'))
        return n if n['made by'] == 'Multiwatch' and not (folder / 'citadel/pak01_dir.vpk').exists() else {}         # a complete game is never ours
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def state(path):
    s = path.stat()
    return s.st_size, s.st_mtime_ns


def gameinfo(text, game, folder):
    """the game's own gameinfo.gi, but our folder comes first and every other folder is the one of the normal installation"""
    try:
        normal = Path(os.path.relpath(game, folder)).as_posix()                 # the game puts its own folder before every path, so only relative ones work
    except ValueError:
        raise Problem(f'The second game folder must be on the same drive as Deadlock ({game.drive}). Choose a place there in settings.json, for example  "folder": "{game.drive}/deadlock-multiwatch"')
    block = re.search(r'\bSearchPaths\s*\{([^{}]*)\}', text)
    if not block:
        raise Problem('gameinfo.gi of the game has no SearchPaths section')
    lines = ['Game "citadel/addons"', 'Mod "citadel"', 'Write "citadel"', 'Game "citadel"']
    for line in block[1].splitlines():
        m = re.match(r'\s*"?(\w+)"?\s+(?:"([^"]+)"|([^\s"/]\S*))', line)
        if m and m[1].lower() not in ('write', 'addonroot', 'officialaddonroot'):
            lines.append(f'{m[1]} "{normal}/{m[2] or m[3]}"')
    return text[:block.start(1)] + ''.join(f'\n\t\t\t{x}' for x in lines) + '\n\t\t' + text[block.end(1):]


def update(game, folder, settings):
    files = programs(game)
    own = [settings_file, *(here / n for n in ('play.py', 'patcher.py', 'build.py', 'native/multiwatch.obj')), *sorted((here / 'ui').iterdir()), *sorted((here / 'tools').glob('*.py'))]
    mark = hashlib.sha1(json.dumps([str(game), str(folder), [(f, *state(game / f)) for f in [*files, 'citadel/gameinfo.gi', 'citadel/pak01_dir.vpk']]]).encode())
    for f in own:
        mark.update(f.read_bytes())
    mark, stamp, normal = mark.hexdigest(), folder / 'multiwatch.json', game.resolve()
    if folder.is_relative_to(normal) or normal.is_relative_to(folder):
        raise Problem(f'The second game folder must not be inside the normal one ({game}). Choose another place in settings.json ("folder").')
    if folder.exists() and any(folder.iterdir()) and not note(folder):
        raise Problem(f'{folder} already exists and was not made by Multiwatch. Choose another place in settings.json ("folder").')
    for place, subs, _ in os.walk(folder):                                      # a link would lead writing and deleting to files that are not ours
        for sub in (Path(place, name) for name in subs):
            if sub.resolve() != sub:
                raise Problem(f'{sub} is a link to another place. Remove the link, then try again.')
    last = note(folder)
    if last.get('mark') == mark and all((folder / f).is_file() and [*state(folder / f)] == s for f, s in last['files'].items()):
        return
    if running('deadlock.exe'):
        raise Problem(RUNNING)
    print(f'Preparing the second game folder {folder} (first start, game update or changed settings). This can take a minute ...', flush=True)
    # everything that can fail comes before the first change
    try:
        build.choices(settings, {**build.CHOICES, **build.VIEW, **build.DOCK})
    except ValueError as e:
        raise Problem(f'settings.json: {e}. README.md lists what is possible.')
    new = {}
    for name, patch in PATCHED.items():
        try:
            new[name] = patch((game / name).read_bytes())
        except patcher.PatchError as e:
            raise Problem(f'This version of Deadlock does not fit the mod yet, so nothing was changed ({name.rsplit("/", 1)[1]}: {e}).')
    new['citadel/gameinfo.gi'] = gameinfo((game / 'citadel/gameinfo.gi').read_text(encoding='utf-8', errors='surrogateescape'), game, folder).encode('utf-8', 'surrogateescape')
    with tempfile.TemporaryDirectory() as out:
        try:
            vpk, cfg = build.build(game, settings_file, Path(out))
        except ValueError as e:
            raise Problem(f'This version of Deadlock does not fit the mod yet, so nothing was changed ({e}).')
        new['citadel/addons/pak01_dir.vpk'], new['citadel/cfg/multiwatch.cfg'] = vpk.read_bytes(), cfg.read_bytes()
    folder.mkdir(parents=True, exist_ok=True)
    fresh(stamp).write_text(json.dumps({'made by': 'Multiwatch'}))
    shutil.rmtree(folder / 'build', ignore_errors=True)                         # earlier versions of the mod left it there
    copies = [f for f in [*files, 'citadel/steam.inf', 'citadel/gameinfo_branchspecific.gi'] if f not in new and (game / f).is_file()]
    for f in copies:
        if not (folder / f).is_file() or state(folder / f) != state(game / f):
            copy(game / f, folder / f)
    for f in set(programs(folder)) - {*copies, *new}:                           # gone since the last game update
        (folder / f).unlink()
    for f, data in new.items():
        fresh(folder / f).write_bytes(data)
    (folder / 'core').mkdir(exist_ok=True)
    files = {f: state(folder / f) for f in [*copies, *new]}
    fresh(stamp).write_text(json.dumps({'made by': 'Multiwatch', 'made from': str(game), 'mark': mark, 'files': files}))


def user_settings(folder):
    """a copy of your normal settings, so that nothing you change in the second game reaches the normal one"""
    user = steam(r'\ActiveProcess', 'ActiveUser')
    source, target = Path(steam('', 'SteamPath')) / 'userdata' / str(user) / APP / 'local/cfg', folder / 'settings/cfg'
    if not target.exists() and source.is_dir():
        shutil.copytree(source, target, copy_function=copy)
        machine = target / 'machine_convars.vcfg'
        if machine.is_file():                                                   # sound goes to the Windows default device
            machine.write_bytes(re.sub(rb'(?m)^\s*"sound_device_override[^\n]*\n', b'', machine.read_bytes()))
    return target.parent


def find_replay(name, game, folder):
    """returns the replay's name as the game's console knows it"""
    file, own = Path(name), folder / 'citadel/replays'
    if not file.is_file():
        found = [f for f in (d / f'{file.stem}.dem' for d in (game / 'citadel/replays', game / 'citadel', own)) if f.is_file()]
        if not found:
            raise Problem(f'No replay {name}. Give a .dem file or the match number of a replay you have downloaded in the game.')
        file = found[0]
    file = file.resolve()
    for root in (game / 'citadel', folder / 'citadel'):
        if file.is_relative_to(root.resolve()) and str(file.relative_to(root.resolve())).isascii():
            return file.relative_to(root.resolve()).with_suffix('').as_posix()
    target = own / (re.sub(r'[^\w-]', '_', file.stem, flags=re.A) + '.dem')      # the game cannot open a name with accents
    if not target.is_file() or state(target) != state(file):
        print('Copying the replay ...', flush=True)
        copy(file, target)
    return f'replays/{target.stem}'


def start_dock(settings, pid, *options):
    """the web page with buttons for OBS, a second screen or a Stream Deck: a program of its own, which ends with the game (process pid)"""
    dock = build.choices(settings, build.DOCK)['dock']
    if not dock['on']:
        return
    command = [sys.executable, str(here / 'dock/dock.py'), f'--pid={pid}', f'--port={dock["port"]}', *options]
    helper = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                              env={**os.environ, 'MULTIWATCH_DOCK_PASSWORD': dock['password']})      # every program could read it in the command line
    too_long = threading.Timer(20, helper.kill)
    too_long.start()
    with helper.stdout:
        ready = helper.stdout.readline()                                        # it says so as soon as it answers, or ends without a word
    too_long.cancel()
    if ready:
        return print(f'Dock for OBS, a second screen or a Stream Deck: http://127.0.0.1:{dock["port"]}/')
    print(f'No dock this time: another program uses port {dock["port"]}. Choose another one in settings.json ("dock").' if helper.wait() == 3 else 'No dock this time: it could not start.')


def next_steps(settings, replay):
    key = build.choices(settings, {'keys': build.CHOICES['keys']})['keys']['options'].upper().replace('_', ' ')
    look = 'The second view opens by itself.' + (f' Press {key} to choose how it looks.' if key else '')
    print(f'\nDeadlock is starting with your replay. {look}' if replay else f'''
Deadlock is starting. Next:
  1. In the game, open a replay: Profile > Match History > Replay > Watch Replay.
  2. {look}''', flush=True)


def main(args):
    if args and args[0] in ('-h', '--help', '/?', 'help'):
        return print(__doc__)
    try:
        settings = json.loads(settings_file.read_text(encoding='utf-8-sig'))
    except ValueError as e:
        raise Problem(f'settings.json cannot be read: {e}. In paths write / instead of \\.')
    if args and args[0] == 'remove':
        try:
            folder = second_folder(settings, find_game(settings))
        except Problem:                                                         # Deadlock is gone already
            folder = second_folder(settings, None)
        if running('deadlock.exe'):
            raise Problem(RUNNING)
        if not note(folder):
            raise Problem(f'There is no second game folder in {folder}.')
        other = {f.name for f in folder.iterdir()} - {'multiwatch.json', 'bin', 'build', 'citadel', 'core', 'settings'}
        if other:
            raise Problem(f'Nothing was deleted, because {folder} also contains something that is not from Multiwatch: {", ".join(sorted(other))}. Move it away first.')
        gone = folder.with_name(f'{folder.name}.{os.getpid()}')
        try:
            folder.rename(gone)                                                 # does not work, with nothing deleted yet, while a file in it is in use
        except OSError:
            raise Problem(f'Another program still uses {folder}. Close it (also windows that show this folder), then try again.')
        shutil.rmtree(gone)
        return print(f'Deleted {folder}. Your normal Deadlock was never changed.')
    game = find_game(settings)
    folder = second_folder(settings, game)
    update(game, folder, settings)
    if args and args[0] == 'update':
        return print(f'{folder} is up to date.')
    if running('deadlock.exe'):
        raise Problem(RUNNING)
    command = [str(folder / 'bin/win64/deadlock.exe'), '-game', str(folder / 'citadel'), '-insecure', '-novid', *settings.get('start_options', '').split(), '+exec', 'multiwatch']
    if args:
        command += ['+playdemo', find_replay(args[0], game, folder)]
    wait_for_steam()
    deadlock = subprocess.Popen(command, cwd=folder / 'bin/win64', env={**os.environ, 'SteamAppId': APP, 'SteamGameId': APP, 'USRLOCALCITADEL': str(user_settings(folder))},
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS)
    next_steps(settings, bool(args))
    start_dock(settings, deadlock.pid, f'--game={game}')
    try:
        code = deadlock.wait(60)                                                # so that these lines can be read, and a start that fails is seen
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        return
    if code:
        raise Problem(f'Deadlock has closed by itself (code {code:#x}). Start your normal Deadlock once and close it, then try again. If that does not help: "Multiwatch.bat remove", then start again.')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Problem as e:
        raise SystemExit(f'\n{e}')
