"""Cut each concept into the v7 shell, check it, export STL and render in Blender.

Run from cad/:  .venv/bin/python front-design/build_concepts.py [--no-render] [concept ...]
Reads cad/out/v7 (archived, read only); writes only to cad/front-design/.
"""
import json, subprocess, sys
from pathlib import Path
import cadquery as cq
import front_art as fa
import concepts

HERE = Path(__file__).resolve().parent
V7 = HERE.parent / 'out' / 'v7'
OUT = HERE / 'out'; OUT.mkdir(exist_ok=True)
REND = HERE / 'renders'; REND.mkdir(exist_ok=True)

A_WHITE, B_INK = '#ECE8E1', '#24292C'
HARDWARE = ['knob', 'speaker', 'screen', 'light', 'distance_sensor', 'microphone',
            'temp_humidity', 'button_mute', 'motherboard', 'usb_c']

# (concept, view, palette) -> png name
JOBS = {
    'A_instrument': [('front', 'two_tone', 'concept_A_instrument_front.png')],
    'B_grain': [('front', 'two_tone', 'concept_B_grain_front.png')],
    'C_conversation': [('front', 'two_tone', 'concept_C_conversation_front.png'),
                       ('front', 'two_tone', 'recommended_front.png'),
                       ('three_quarter', 'two_tone', 'recommended_three_quarter.png'),
                       ('front', 'mono', 'recommended_front_single_colour.png'),
                       ('three_quarter', 'graphite', 'recommended_three_quarter_graphite.png'),
                       ('detail', 'two_tone', 'recommended_detail_wordmark.png')],
}


def build(name):
    geom = concepts.CONCEPTS[name]()
    r2 = fa.check_2d(geom, name)
    shell = cq.importers.importStep(str(V7 / 'front_shell.step'))
    r3, out = fa.check_3d(shell, fa.V7_FACE_OUT, geom)
    cq.exporters.export(out, str(OUT / f'{name}_front_shell.stl'), tolerance=.01, angularTolerance=.08)
    return {**r2, **r3}


def render(name):
    jobs = [{'out': str(REND / png), 'view': view, 'palette': pal} for view, pal, png in JOBS[name]]
    args = {'shell': str(OUT / f'{name}_front_shell.stl'), 'back': str(V7 / 'back_plate.stl'),
            'hardware': {h: str(V7 / f'reference_placed_{h}.stl') for h in HARDWARE},
            'face_out': fa.V7_FACE_OUT, 'swap': fa.SWAP_DEPTH, 'swap_back': fa.SWAP_BACK_DEPTH,
            'colours': {'a': A_WHITE, 'b': B_INK}, 'jobs': jobs}
    (OUT / f'{name}_render.json').write_text(json.dumps(args, indent=1))
    subprocess.run(['blender', '-b', '--factory-startup', '-P', str(HERE / 'blender_render.py'), '--',
                    str(OUT / f'{name}_render.json')], check=True, stdout=subprocess.DEVNULL)


if __name__ == '__main__':
    names = [a for a in sys.argv[1:] if not a.startswith('--')] or list(concepts.CONCEPTS)
    report = {}
    rp = HERE / 'concepts_check.json'
    if rp.exists():
        report = json.loads(rp.read_text())
    for n in names:
        report[n] = build(n)
        print(n, 'PASS', report[n]['pieces'], 'pieces,', report[n]['area_mm2'], 'mm2', flush=True)
        if '--no-render' not in sys.argv:
            render(n)
            print(n, 'rendered', flush=True)
    rp.write_text(json.dumps(report, indent=1))
