"""Offline checks for the stock Panorama experiment. No game process required."""
from pathlib import Path
from io import BytesIO
import runpy
import shutil
import subprocess
import sys

import pytest

TESTS = Path(__file__).resolve().parent
PROBE = TESTS / 'panorama_probe'


def test_output_guard(tmp_path):
    for game, output in [(tmp_path, tmp_path / 'game' / 'nested'),
                         (tmp_path / 'game', tmp_path)]:
        result = subprocess.run([sys.executable, str(PROBE / 'package.py'), str(game), str(output)],
                                capture_output=True, text=True)
        assert result.returncode != 0
        assert 'outside the installed game' in result.stderr or 'FileExistsError' in result.stderr
        assert not list(tmp_path.iterdir())


def test_window_capture_quality():
    image = pytest.importorskip('PIL.Image')
    validate = runpy.run_path(str(PROBE / 'capture.py'))['validate']
    empty = BytesIO()
    image.new('RGB', (320, 180)).save(empty, 'PNG')
    with pytest.raises(ValueError, match='Uniform capture'):
        validate(empty.getvalue())

    controls = set()
    for phase in ('A', 'B', 'D'):
        data = (PROBE / f'sample-{phase}.png').read_bytes()
        assert validate(data) == (1410, 213)
        with image.open(BytesIO(data)) as frame:
            # WGC band begins at (15, 135). Panorama reported two monitors
            # at (20, 159) and (1100, 159), each exactly 320 x 180.
            for x in (5, 1085):
                bg = frame.getpixel((x - 3, 36))
                assert frame.crop((x, 24, x + 320, 204)).getcolors(1) == [(57600, bg)]
            assert frame.getpixel((2, 36)) != frame.getpixel((1082, 36))
            main = frame.crop((335, 24, 1075, 204))
            assert main.getcolors(256) is None
            controls.add(main.tobytes())
    assert len(controls) == 3


def test_target_check_uses_roster_slots():
    pytest.importorskip('PIL.Image')
    targets = runpy.run_path(str(PROBE / 'verify_seat.py'))['targets']
    pairs = [('A', 4, 9), ('B', 4, 12), ('C', 7, 12), ('D', 12, 12), ('E', 12, 9)]
    samples = [f'sample {phase} main={main} inset={inset} shown=true eye=true free=0 rect=901,315,480,270'
               for phase, main, inset in pairs]
    trace = '\n'.join('[MW-Panorama] ' + line for line in
                      ['Ready', 'Start slots=4,5,2,3,6,7,9,12,10,11,8,13', *samples, 'done'])
    assert targets(trace)['C'][:2] == (7, 12)
    with pytest.raises(ValueError, match='B target mismatch'):
        targets(trace.replace('B main=4 inset=12', 'B main=4 inset=8'))
    with pytest.raises(ValueError, match='invalid monitor'):
        targets(trace.replace('shown=true', 'shown=false', 1))
    with pytest.raises(ValueError, match='completion'):
        targets(trace.removesuffix('done'))


@pytest.mark.parametrize('check', [
    """
    hud.RemoveClass('replay_playback');
    wait(50);
    assert.deepEqual(world.commands, []);
    assert.equal(container.GetChildCount(), 0);
    """,
    """
    wait(2);
    hud.RemoveClass('replay_playback');
    wait(15);
    assert.deepEqual(world.commands, ['citadel_spectate_topbar_player 1']);
    assert.equal(container.visible, false);
    """,
    """
    wait(3.5);
    const monitors = container.all().filter(p => p.type === 'CitadelMonitorPanel');
    assert.deepEqual(monitors.map(p => p.playerslot), ['0', '6']);
    assert.ok(report.some(s => s.includes('sample A main=1/12')));
    wait(13);
    assert.deepEqual(world.commands, ['citadel_spectate_topbar_player 1', 'citadel_spectate_topbar_player 7',
                                     '+citadel_swtich_player_cam 2', '-citadel_swtich_player_cam 2', 'spec_mode 4']);
    assert.deepEqual(monitors.map(p => p.GetAttributeInt('playerslot', -1)), [6, 0]);
    assert.ok(report.some(s => s.includes('sample B main=7/12')));
    assert.ok(report.some(s => s.includes('sample C main=7/12')));
    assert.ok(report.some(s => s.includes('sample D main=')));
    assert.ok(report.some(s => s.includes('sample E main=')));
    assert.equal(container.visible, false);
    """,
    """
    $.CreatePanelWithProperties = $.CreatePanel;
    wait(10);
    const monitors = container.all().filter(p => p.type === 'CitadelMonitorPanel');
    assert.deepEqual(monitors.map(p => p.playerslot), ['0', '6', '0', '6']);
    assert.deepEqual(monitors.map(p => p.GetAttributeInt('playerslot', -1)), [6, 0, 6, 0]);
    """
], ids=['no-live-commands', 'replay-ended', 'unavailable-panels', 'two-factories'])
def test_replay_diagnostic(check):
    if not shutil.which('node'):
        pytest.skip('no Node.js')
    setup = """
    const assert = require('node:assert/strict');
    const container = new Panel('Panel', hud, 'MwPanelTest', {visible: false});
    const report = [];
    $.Msg = text => report.push(text);
    const create = $.CreatePanel, dispatch = $.DispatchEvent;
    $.CreatePanel = (type, ...args) => {
        if (['HudPlayerCam', 'HudPlayerCamMonitor', 'GameMonitorPanel'].includes(type)) throw Error('unavailable');
        return create(type, ...args);
    };
    $.DispatchEvent = (event, cmd) => {
        dispatch(event, cmd);
        const slot = Number(cmd.split(' ')[1]);
        for (const p of hud.all()) if (p.attributes.mw_slot)
            p.SetHasClass('SpectatorTarget', p.attributes.mw_slot === slot);
    };
    """
    code = '\n'.join([(TESTS / 'panorama.js').read_text('utf-8'), setup,
                      (PROBE / 'monitor.js').read_text('utf-8'), check])
    result = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('check', [
    """
    hud.AddClass('joined_team TeamSpectator spec_mode replay_playback');
    wait(18);
    assert.deepEqual(events, []);
    """,
    """
    hud.AddClass('joined_team spec_mode localPlayerTeam1');
    wait(18);
    assert.deepEqual(events, []);
    """,
    """
    hud.AddClass('joined_team TeamSpectator spec_mode');
    wait(18);
    assert.deepEqual(events, []);
    """,
    """
    wait(1);
    hud.AddClass('joined_team spec_mode');
    wait(18);
    assert.deepEqual(events, []);
    """,
    """
    wait(1);
    hud.AddClass('joined_team TeamSpectator spec_mode');
    wait(10);
    assert.equal(container.visible, true);
    assert.equal(container.all().filter(p => p.type === 'CitadelMonitorPanel').length, 4);
    assert.deepEqual(events, [['CitadelConCommand', 'citadel_solo_bot_match 1'],
                              ['CitadelConCommand', 'citadel_spectate_topbar_player 1']]);
    hud.RemoveClass('TeamSpectator');
    wait(.2);
    hud.AddClass('TeamSpectator');
    wait(20);
    assert.equal(events.length, 2);
    """
], ids=['reject-replay', 'reject-player', 'reject-other-session', 'require-spectator', 'revoke-on-leave'])
def test_local_seat_diagnostic(check):
    if not shutil.which('node'):
        pytest.skip('no Node.js')
    setup = """
    const assert = require('node:assert/strict');
    hud.RemoveClass('replay_playback');
    hud.RemoveClass('joined_team');
    new Panel('TextButton', hud, 'Spectate', {class:'JoinTeamButton SpectateButton'});
    const container = new Panel('Panel', hud, 'MwPanelTest', {visible: false});
    for (const col of [0, 1]) {
        const cell = new Panel('Panel', container, 'MwSeatCell' + col);
        new Panel('CitadelMonitorPanel', new Panel('Panel', cell, 'MwView'), 'MwMonitor');
    }
    const events = [];
    $.DispatchEvent = (name, arg) => events.push([name, arg]);
    $.Msg = text => { if (text.includes('] Error')) throw Error(text); };
    """
    code = '\n'.join([(TESTS / 'panorama.js').read_text('utf-8'), setup,
                      (PROBE / 'seat.js').read_text('utf-8'), (PROBE / 'monitor.js').read_text('utf-8'),
                      check, 'assert.equal(container.visible, false);'])
    result = subprocess.run(['node', '-'], input=code, capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr
