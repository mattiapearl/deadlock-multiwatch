"""Tests for the start for custom matches on Valve's servers, without a game: python -m pytest tests"""
import json, os, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import patcher, play
from test_offline import small, start

CLIENT = 'citadel/bin/win64/client.dll'


@pytest.fixture
def places(small):
    """the normal game, the second folder for replays, the one for lobbies"""
    game, folder, _ = small
    return game, folder, folder.with_name(f'{folder.name}-lobby')


def test_only_the_client_is_changed(start, places):
    game, folder, lobby = places
    start.run('lobby')
    differ = {name for name in play.PATCHED if (lobby / name).read_bytes() != (game / name).read_bytes()}
    assert differ == {CLIENT} and not folder.exists() and start.command[0] == str(lobby / 'bin/win64/deadlock.exe')


def test_the_game_starts_with_vac_and_without_the_console_for_the_network(start):
    start.run('lobby')
    assert '-insecure' not in start.command and {'-novconsole', '+exec'} <= set(start.command) and start.done[-2:] == ['game', 'dock 4711']


def test_only_the_game_for_replays_has_settings_of_its_own(start, monkeypatch):
    monkeypatch.delenv('USRLOCALCITADEL', raising=False)
    start.run('lobby')
    assert 'USRLOCALCITADEL' not in start.env
    start.run()
    assert 'USRLOCALCITADEL' in start.env


@pytest.mark.parametrize('options', ['-insecure', '-high -Insecure'])
def test_the_start_option_that_valve_refuses_is_told(start, options):
    start.settings['start_options'] = options
    with pytest.raises(play.Problem, match='Take -insecure out'):
        start.run('lobby')
    assert 'game' not in start.done


@pytest.mark.parametrize('name', play.PATCHED)
def test_a_version_of_the_game_that_does_not_fit_is_not_started(start, places, monkeypatch, name):
    def refuse(data):
        raise patcher.PatchError('changed')
    monkeypatch.setitem(play.PATCHED, name, refuse)
    with pytest.raises(play.Problem, match='does not fit the mod yet'):
        start.run('lobby')
    assert not places[2].exists() and not start.done


def test_what_was_set_up_last_counts_in_both_games(start, places):
    _, folder, lobby = places
    replays, matches = folder / play.WINDOWS, lobby / play.WINDOWS
    start.run()
    replays.parent.mkdir(parents=True, exist_ok=True)
    replays.write_text('set up with a replay')
    start.run('lobby')
    assert matches.read_text() == 'set up with a replay'
    matches.write_text('changed in a match')
    os.utime(matches, (replays.stat().st_mtime + 60,) * 2)
    start.run()
    assert replays.read_text() == 'changed in a match'


def test_remove_deletes_both_folders(start, places):
    start.run()
    start.run('lobby')
    start.run('remove')
    assert not places[1].exists() and not places[2].exists() and places[0].exists()


def test_the_start_says_how_to_get_into_the_match(start, capsys):
    start.run('lobby')
    said = capsys.readouterr().out
    assert 'spectator slot' in said and 'Press O to' in said and 'replay' not in said


def test_the_start_file_is_the_one_for_lobbies():
    file = ROOT / 'Multiwatch Lobby.bat'
    said = subprocess.run(['cmd', '/c', str(file), 'help'], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
    assert 'Multiwatch Lobby.bat' in said and b'play.py" lobby %*\r\n' in file.read_bytes()
