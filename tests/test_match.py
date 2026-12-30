"""Tests for the match that runs on the observer's own PC, without a game: python -m pytest tests"""
import socket
import struct
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import match
import play


def console(key):
    """answers like the console of a Deadlock server: an empty line before the answer to the login, -1 for a wrong key"""
    door = socket.create_server(('127.0.0.1', 0))
    typed = []

    def packet(number, kind, text=b''):
        data = struct.pack('<ii', number, kind) + text + b'\0\0'
        return struct.pack('<i', len(data)) + data

    def serve():
        line = door.accept()[0]
        with line, line.makefile('rb') as sent:
            while size := sent.read(4):
                data = sent.read(struct.unpack('<i', size)[0])
                number, kind = struct.unpack_from('<ii', data)
                text = data[8:-2]
                if kind == 3:
                    line.sendall(packet(number, 0) + packet(number if text == key else -1, 2))
                else:
                    typed.append(text.decode())
                    line.sendall(packet(number, 0, b'done: ' + text))
    threading.Thread(target=serve, daemon=True).start()
    return door.getsockname()[1], typed


def test_the_console_answers_every_line():
    port, typed = console(b'secret')
    assert match.rcon('secret', 'status', 'changelevel dl_midtown', port=port) == ['done: status', 'done: changelevel dl_midtown']
    assert typed == ['status', 'changelevel dl_midtown']


def test_a_wrong_key_types_nothing():
    port, typed = console(b'secret')
    with pytest.raises(PermissionError):
        match.rcon('other', 'status', port=port)
    assert not typed


def test_the_match_ends_with_this_program():
    code = 'import subprocess, sys, match; p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]); match.end_with_us(p); print(p.pid)'
    pid = int(subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    assert str(pid) not in subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout


@pytest.fixture
def started(monkeypatch):
    """the command that would start the server"""
    commands = []
    monkeypatch.setattr(match, 'end_with_us', lambda process: None)
    monkeypatch.setattr(match.subprocess, 'Popen', lambda command, **more: commands.append(command) or SimpleNamespace())
    return commands


def test_the_server_lets_players_in_and_sends_nothing_to_valve(started):
    match.host(Path('C:/copy'), 'abc123', 'secret', bots=False)
    line = ' '.join(started[0])
    assert started[0][0] == str(Path('C:/copy/bin/win64/deadlock.exe'))
    for part in ('-insecure', '-allow_no_lobby_connect', '+sv_password abc123', '+tv_broadcast 0', '+citadel_upload_replay_enabled 0', '+citadel_send_gc_match_info_s 0'):
        assert part in line
    assert 'bot' not in line and line.endswith('+map dl_midtown')


def test_bots_only_on_request(started):
    match.host(Path('C:/copy'), 'abc123', 'secret', bots=True)
    assert '+citadel_spawn_practice_bots 1' in ' '.join(started[0])


def test_players_get_a_minute_before_the_clock_starts(started):
    match.host(Path('C:/copy'), 'abc123', 'secret', bots=False)
    assert '+citadel_pregame_wait_duration 60 ' in ' '.join(started[0])


def evening(monkeypatch, words, *args, running=True):
    """a match from start to end without a game: what the server is told, and the observer's games"""
    told, games, words = [], [], iter(words)
    for name in ('read_settings', 'find_game', 'second_folder', 'update', 'wait_for_steam', 'start_dock'):
        monkeypatch.setattr(play, name, lambda *_: None)
    monkeypatch.setattr(play, 'running', lambda name: False)
    monkeypatch.setattr(play, 'observe', lambda *options: games.append(options) or SimpleNamespace(pid=1, poll=lambda: None if running else 0))
    monkeypatch.setattr(match, 'host', lambda *_: SimpleNamespace(wait=threading.Event().wait))
    monkeypatch.setattr(match, 'wait_until_open', lambda *_: None)
    monkeypatch.setattr(match, 'rcon', lambda key, *lines: told.extend(lines))
    monkeypatch.setattr('builtins.input', lambda question: next(words))
    with pytest.raises(StopIteration):
        match.main(list(args))
    return told, games


def test_the_match_begins_and_begins_again(monkeypatch):
    told, games = evening(monkeypatch, ['', 'restart', 'something else'])
    assert told == ['net_option SendBufferSize 16777216', 'changelevel dl_midtown', 'changelevel dl_midtown'] and len(games) == 1


def test_a_closed_game_opens_again(monkeypatch):
    assert len(evening(monkeypatch, ['', 'open'], running=False)[1]) == 2


def test_an_open_game_is_told_how_to_join_again(monkeypatch, capsys):
    assert len(evening(monkeypatch, ['', 'open'])[1]) == 1
    assert 'connect 127.0.0.1:27045' in capsys.readouterr().out.split('still open')[1]


def test_a_match_that_does_not_answer_goes_on(monkeypatch, capsys):
    monkeypatch.setattr(match, 'rcon', lambda *_: (_ for _ in ()).throw(ConnectionRefusedError()))
    match.begin('secret')
    assert 'try again' in capsys.readouterr().out


def test_unknown_words_are_explained():
    with pytest.raises(play.Problem, match='to practise alone'):
        match.main(['bot'])


def test_a_server_that_ends_at_once_is_a_problem():
    with pytest.raises(play.Problem, match='did not start'):
        match.wait_until_open(SimpleNamespace(poll=lambda: 1), 'secret')
