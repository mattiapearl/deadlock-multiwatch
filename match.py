"""Multiwatch Match: hosts a Deadlock match on this PC and opens the observer's game with all extra views in it.

  "Multiwatch Match.bat"           open a match and the observer's game
  "Multiwatch Match.bat" bots      the same with twelve bots, to practise alone
  "Multiwatch Match.bat" server    only the match, for a PC of its own

Players join with their normal Deadlock. The window shows the line for their console (F7). The match runs in the local network, without
VAC, and ends when the window is closed. Nothing of it is sent to Valve or anybody else."""
import contextlib
import ctypes
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
import play

PORT = 27045
MAP = 'dl_midtown'
COUNTDOWN = 60                                          # seconds from everybody's arrival to 0:00
QUEUE = 16 << 20                                        # bytes that may wait for a guest before the server drops the connection. Deadlock's own limit is 512 KB
CLOSED = 'The match has ended.'


def end_with_us(process):
    """Windows ends the process as soon as this program is gone, however that happens"""
    class Limits(ctypes.Structure):                                             # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('times', ctypes.c_int64 * 2), ('flags', wintypes.DWORD), ('sizes', ctypes.c_size_t * 2), ('processes', wintypes.DWORD),
                    ('affinity', ctypes.c_size_t), ('classes', wintypes.DWORD * 2), ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD
    k.AssignProcessToJobObject.argtypes = wintypes.HANDLE, wintypes.HANDLE
    job, limits = k.CreateJobObjectW(None, None), Limits(flags=0x2000)          # KILL_ON_JOB_CLOSE; the handle stays open as long as this program runs
    if not (k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) and k.AssignProcessToJobObject(job, int(process._handle))):
        process.kill()
        raise ctypes.WinError(ctypes.get_last_error())


def own_addresses():
    return ['127.0.0.1', *socket.gethostbyname_ex(socket.gethostname())[2]]


def rcon(key, *commands, port=PORT):
    """types lines into the console of the match (Valve's remote console protocol) and returns what it answers"""
    for address in own_addresses():                                             # the server listens for this on one of them only, and not on 127.0.0.1
        with contextlib.suppress(OSError):
            line = socket.create_connection((address, port), .5)
            break
    else:
        raise ConnectionError('nobody answers')
    line.settimeout(5)
    with line, line.makefile('rb') as answers:
        def send(number, kind, text):
            data = struct.pack('<ii', number, kind) + text.encode() + b'\0\0'
            line.sendall(struct.pack('<i', len(data)) + data)

        def answer():
            data = answers.read(struct.unpack('<i', answers.read(4))[0])
            return (*struct.unpack_from('<ii', data), data[8:].rstrip(b'\0').decode(errors='replace'))
        send(1, 3, key)
        while (first := answer())[1] != 2:                                      # an empty answer comes before the one that counts
            pass
        if first[0] != 1:
            raise PermissionError('wrong key')
        texts = []
        for number, command in enumerate(commands, 2):
            send(number, 2, command)
            texts.append(answer()[2])
        return texts


def host(folder, password, key, bots):
    """Deadlock's own server, without a window of its own"""
    values = {'sv_lan': 1, 'sv_password': password, 'rcon_password': key, 'sv_matchmaking_enabled': 0,
              'citadel_pregame_wait_duration': COUNTDOWN,
              'citadel_server_all_players_disconnected_grace_period_s': 86400,
              'tv_enable': 0, 'tv_broadcast': 0, 'tv_citadel_auto_record': 0, 'citadel_upload_replay_enabled': 0, 'citadel_send_gc_match_info_s': 0}
    if bots:
        values |= {'citadel_solo_bot_match': 1, 'citadel_spawn_practice_bots': 1, 'citadel_spawn_practice_bots_count': 6}
    # without -allow_no_lobby_connect it refuses every guest, because no lobby of Valve sends them
    command = [str(folder / 'bin/win64/deadlock.exe'), '-dedicated', '-game', str(folder / 'citadel'), '-insecure', '-allow_no_lobby_connect', '-novconsole', '-novid', '-port', str(PORT),
               *(str(x) for name, value in values.items() for x in (f'+{name}', value)), '+map', MAP]
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE)
    server = subprocess.Popen(command, cwd=folder / 'bin/win64', env={**play.os.environ, 'SteamAppId': play.APP, 'SteamGameId': play.APP}, startupinfo=hidden)
    end_with_us(server)
    return server


def wait_until_open(server, key, patience=120):
    end = time.monotonic() + patience
    while time.monotonic() < end and server.poll() is None:
        try:
            return rcon(key, 'status')
        except OSError:
            time.sleep(1)
    raise play.Problem(f'The match did not start. Another program may use port {PORT}, or Deadlock needs an update in Steam.')


def begin(key):
    """The same map again: everybody stays connected, the players choose team and hero again"""
    try:
        rcon(key, f'changelevel {MAP}')
    except OSError:
        print('The match did not answer. Please try again.')


def tell_the_end(server):
    server.wait()
    print(f'\n\n{CLOSED}', flush=True)
    play.os._exit(1)


def main(args):
    if args and args[0] in ('-h', '--help', '/?', 'help'):
        return print(__doc__)
    if set(args) - {'bots', 'server'}:
        raise play.Problem(__doc__)
    settings = play.read_settings()
    game = play.find_game(settings)
    folder = play.second_folder(settings, game)
    if play.running('deadlock.exe'):
        raise play.Problem(play.RUNNING)
    play.update(game, folder, settings)
    play.wait_for_steam()
    password, key = secrets.token_hex(3), secrets.token_hex(16)
    print('\nThe match is opening ...', flush=True)
    server = host(folder, password, key, 'bots' in args)
    wait_until_open(server, key)
    rcon(key, f'net_option SendBufferSize {QUEUE}')
    threading.Thread(target=tell_the_end, args=(server,), daemon=True).start()
    address, *others = play.addresses() or ['127.0.0.1']
    print(f'\nPlayers press F7 in their normal Deadlock and enter:\n\n    password {password}; connect {address}:{PORT}\n')
    if others:
        print(f'If this address does not work for them, try {" or ".join(others)} in its place.')
    print('If Windows asks about its firewall, allow Deadlock, or nobody can join.')

    def observer():
        game_window = play.observe(settings, game, folder, '+password', password, '+connect', f'127.0.0.1:{PORT}')
        play.start_dock(settings, game_window.pid, f'--game={game}')
        return game_window
    watching = None if 'server' in args else observer()
    if watching:
        print('The observer\'s game opens now and takes the spectator seat by itself.')
    print('Close this window to end the match.\n')
    input('Everybody there? Press Enter. The match begins again, and the players choose team and hero. ')
    begin(key)
    while True:
        word = input('To begin again from 0:00, type restart. To open the observer\'s game again, type open. ').strip().lower()
        if word == 'restart':
            begin(key)
        elif word == 'open' and watching and watching.poll() is None:
            print(f'It is still open. If it has left the match, press F7 in it and enter: password {password}; connect 127.0.0.1:{PORT}')
        elif word == 'open':
            watching = observer()


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except play.Problem as e:
        raise SystemExit(f'\n{e}')
    except (KeyboardInterrupt, EOFError):
        print(CLOSED)
