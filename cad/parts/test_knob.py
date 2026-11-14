"""Knob part test. Run from cad/: .venv/bin/python parts/test_knob.py"""
from pathlib import Path
import sys, json, math
import numpy as np
import trimesh
import cadquery as cq
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'parts'))
import meebo_layout as L
import knob as K
OUT = ROOT / 'parts' / 'out_knob'; OUT.mkdir(exist_ok=True)


def overhang_area(s, flip):
    """Down-facing area steeper than 45 deg above the bed, in print orientation."""
    v, f = s.val().tessellate(.02, .1)
    m = trimesh.Trimesh([p.toTuple() for p in v], f)
    if flip: m.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
    m.apply_translation(-m.bounds[0])
    bad = (m.face_normals[:, 2] < -.71) & (m.triangles_center[:, 2] > .01)
    return round(float(m.area_faces[bad].sum()), 4), m


report = {}
for name, mode, top in [('round', 'round', K.MEASURED_TOP), ('square_tall', 'square', 28.66), ('square_low', 'square', K.MEASURED_TOP)]:
    K.KNOB_MODE, K.KNOB_BODY_TOP_Z = mode, top
    shell, back = L.bare_case()
    shell, back = K.cut_knob(shell, mode), K.support_knob(back)
    r = K.check_knob(shell, back, mode)
    r['solids'] = {'shell': len(shell.solids().vals()), 'back': len(back.solids().vals())}
    for n, s in K.knob_coupon(mode).items():
        assert len(s.solids().vals()) == 1, (name, n)
        area, m = overhang_area(s, n.endswith('face'))
        assert area == 0, (name, n, area)
        m.export(OUT / f'{n}_{name}_print.stl')
        r['solids'][n] = 1; r.setdefault('coupon_overhang_mm2', {})[n] = area
        r.setdefault('coupon_volume_mm3', {})[n] = round(s.val().Volume(), 1)
    assert all(v == 1 for v in r['solids'].values()), r['solids']
    report[name] = r
    print(name, json.dumps({k: v for k, v in r.items() if k != 'cap_profile'}, indent=1), flush=True)
(OUT / 'knob_report.json').write_text(json.dumps(report, indent=1))
print('PASS knob: round, square tall (28.66), square low; coupons one solid, no overhangs >45 deg')
