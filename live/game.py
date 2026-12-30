"""Starts a Deadlock that only gets the mod's interface: every program file is Valve's own, VAC stays on, and any server lets it in."""
import ctypes
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import play                                                                     # noqa: E402

KEPT = play.here / 'live.json'                                                  # the code and the main PC's address; stays on this PC


settings = play.read_settings


def kept():
    try:
        data = json.loads(KEPT.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(**news):
    KEPT.write_text(json.dumps({**kept(), **news}), encoding='utf-8')


def prepare(settings, kind):
    """the folder of this kind of game ('main' or 'seat'), made or renewed if necessary"""
    game = play.find_game(settings)
    folder = play.second_folder(settings, game)
    folder = folder.with_name(f'{folder.name}-{kind}')
    play.update(game, folder, settings, kind)
    return folder


def in_this_session():
    """Deadlock runs once in every Windows session"""
    kernel = ctypes.WinDLL('kernel32')
    kernel.OpenMutexW.restype, kernel.CloseHandle.argtypes = ctypes.c_void_p, (ctypes.c_void_p,)
    lock = kernel.OpenMutexW(0x100000, False, 'citadel_singleton_mutex')
    if lock:
        kernel.CloseHandle(lock)
    return bool(lock)


def command(folder, options, screen, largest=None):
    """without a border instead of full screen, because Windows cannot put a picture over a full screen game"""
    w, h = screen
    if largest and h > largest:
        w, h = round(w * largest / h), largest
    size = [] if '-w' in options else ['-windowed', '-noborder', '-w', str(w), '-h', str(h)]
    return [str(folder / 'bin/win64/deadlock.exe'), '-game', str(folder / 'citadel'), '-novconsole', '-condebug', '-novid', *size, *options]


def own_settings(folder):
    """like play.user_settings(), but without exclusive full screen: over that Windows cannot put a picture"""
    place = play.user_settings(folder)
    video = place / 'cfg/video.txt'
    if video.is_file():
        video.write_bytes(re.sub(rb'("setting\.fullscreen"\s+)"1"', rb'\1"0"', video.read_bytes()))
    return place


def start(settings, folder, kind):
    if in_this_session():
        raise play.Problem(play.RUNNING)
    play.wait_for_steam()
    (folder / 'citadel/console.log').unlink(missing_ok=True)
    metric = ctypes.WinDLL('user32').GetSystemMetrics
    options = settings.get(f'live_{kind}_options', settings.get('start_options', '')).split()
    if '-insecure' in (option.lower() for option in options):
        raise play.Problem('Take -insecure out of the start options in settings.json: no server with VAC lets such a game in.')
    return subprocess.Popen(command(folder, options, (metric(0), metric(1)), 1080 if kind == 'seat' else None), cwd=folder / 'bin/win64',
                            env={**os.environ, 'SteamAppId': play.APP, 'SteamGameId': play.APP, 'USRLOCALCITADEL': str(own_settings(folder))},
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS)
