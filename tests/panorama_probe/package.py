"""Build a Panorama diagnostic inside a new work directory.
No game programs are started, installed, or modified by this builder."""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import build
import laco
import mkres

SCRIPT = 'panorama/scripts/mw_panel_test.vts_c'


def package(game, work, local_seat=False):
    pak = game / 'citadel/pak01_dir.vpk'
    if work.resolve().is_relative_to(game.resolve()):
        raise ValueError('Use a new output directory outside the installed game.')
    work.mkdir(parents=True, exist_ok=False)
    hud, script, layout = work / 'original.vxml_c', work / 'script.vts_c', work / 'hud.vxml_c'
    build.extract(pak, build.LAYOUT, hud)
    build.extract(pak, build.SCRIPT_TEMPLATE, script)
    tree = laco.dump_laco(hud)
    children = tree['m_AST']['m_pRoot']['vecChildren']
    children.insert(next(i for i, n in enumerate(children) if n['eType'] == 'STYLES') + 1,
                    {'eType': 'SCRIPTS', 'vecChildren': [build.include(SCRIPT)], 'sourceLineColumn': [7, 3]})
    panels = laco.find_panel(tree, 'CitadelHud')['vecChildren']
    test = build.panel('Panel', id='MwPanelTest', hittest='false', hittestchildren='false', visible='false',
                       style='width: 100%; height: 100%;')
    if local_seat:
        # Compare with the exact stock monitor type and nesting from build.layout.
        # Keep speculative panel types out of the required XML.
        for col in range(2):
            monitor = build.panel('CitadelMonitorPanel', id='MwMonitor', rendershadows='true', renderdecals='true',
                                  renderscreenspaceparticles='true', rendervolumetricfog='false',
                                  renderportals='true', hittest='false', style='width: 100%; height: 100%;')
            view = build.panel('Panel', monitor, id='MwView', hittest='false',
                               style='width: 426px; height: 240px; position: 7px 32px 0px;')
            test['vecChildren'].append(build.panel('Panel', view, id=f'MwSeatCell{col}', hittest='false'))
    panels.insert(next(i for i, n in enumerate(panels) if n.get('name') == build.BEFORE), test)
    laco.rebuild(hud, layout, laco.encode(tree))
    code = work / 'test.vts_c'
    source = (HERE / 'monitor.js').read_text(encoding='utf-8')
    if local_seat:
        source = (HERE / 'seat.js').read_text(encoding='utf-8') + '\n' + source
    mkres.script(script, source, code)
    out = work / 'probe_dir.vpk'
    subprocess.run([sys.executable, '-B', str(ROOT / 'tools/vpkw.py'), str(out), f'{build.LAYOUT}={layout}', f'{SCRIPT}={code}'], check=True)
    return out


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('--local-seat', action='store_true', help='Use the local bot spectator test instead of replay playback')
    package(**vars(parser.parse_args()))
