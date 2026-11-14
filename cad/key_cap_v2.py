"""Meebo key cap v2: same fit in the printed shell, with a centre nub that reaches the push cap.

The v1 cap rests 0.2 above the push cap and its stop ring lands on the module frame after
0.5, so the switch sees only 0.3. On a button that sits a little low, it never clicks.
v2 changes only what is under the face:

- a 4 mm bar across the cavity carries a d4 nub whose bottom is level with the nominal
  push-cap top (Z18.5): zero gap on a normal button, and it still reaches a low one;
- no stop ring: the flange bottom is 1.3 above the frame, so the switch bottoms out first;
- the flange top is a 45-degree cone that seats on the d15 hole edge (captive, self-centring),
  so the cap prints top-down with no supports. The top is flat (the v1 dome rose only 0.5).

Insert it from inside the shell, as before. Run from cad/: .venv/bin/python key_cap_v2.py
"""
import json
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
import meebo_layout as L
from parts import keys as K

OUT = Path(__file__).resolve().parent / 'out' / 'key_cap_v2'; OUT.mkdir(parents=True, exist_ok=True)

TOP, CH = K.CAP_TOP, .6                  # flat top Z23.6, top edge chamfer
SKIN_TOP, WALL_R = 1., K.CAV_R           # top skin; cavity radius 6.2 (0.8 side wall)
ZB, ZC = 19.3, 19.5                       # flange bottom (1.3 above the frame), cone start
SEAT = K.HOLE_R - .02                     # cone passes 0.02 inside the hole edge at Z20.3
CONE = lambda z: SEAT + (K.CB_TOP - z)    # 45 degrees
BAR_W, BAR_T = 4., 1.
NUB_R, NUB_Z = 2., K.PUSH_TOP             # nub bottom = nominal push-cap top


def _rev(pts):
    return cq.Workplane('XZ').polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))


def cap(x=0., y=0.):
    z_r = K.CB_TOP + SEAT - K.CAP_R                          # cone meets the r7 shaft
    body = _rev([(0, ZB), (CONE(ZC), ZB), (CONE(ZC), ZC), (K.CAP_R, z_r),
                 (K.CAP_R, TOP - CH), (K.CAP_R - CH, TOP), (0, TOP)])
    body = body.cut(K._cyl(0, 0, ZB - 1, WALL_R, TOP - SKIN_TOP - ZB + 1))
    bar = cq.Workplane('XY').box(2 * WALL_R + .4, BAR_W, BAR_T, centered=(True, True, False)).translate((0, 0, ZB))
    body = body.union(bar.intersect(K._cyl(0, 0, ZB, WALL_R + .2, BAR_T)))
    body = body.union(K._cyl(0, 0, NUB_Z, NUB_R, ZB - NUB_Z + .01))
    return body.translate((x, y, 0))


def main():
    hw = {n: trimesh.load(Path(__file__).parent / 'out' / f'reference_placed_{n}.stl') for n in ('button_a', 'button_b', 'screen')}
    shell_m = trimesh.load(Path(__file__).parent / 'out' / 'front_shell.stl')
    rep = {}
    for k, b in (('left', 'button_a'), ('right', 'button_b')):
        x, y = L.KEYS[k]; c = cap(x, y)
        assert len(c.solids().vals()) == 1
        f = OUT / f'_placed_{k}.stl'; cq.exporters.export(c, str(f), tolerance=.02, angularTolerance=.1)
        m = trimesh.load(f)
        env = K.envelopes(hw[b])
        rim = c.cut(K._cyl(x, y, 0, NUB_R + .01, ZB))          # everything but the nub
        r = {'rest_shell_mm3': round(float(m.intersection(shell_m).volume), 4),
             'rest_push_cap_mm3': K._vol(c, env['push']), 'rest_flange_to_frame_mm': K._dist(rim, env['frame']),
             'rest_nub_to_push_gap_mm': K._dist(c, env['push'])}
        up = c.translate((0, 0, .3))                      # lifted 0.3: the cone must catch the hole edge
        r['lift_0p3_shell_mm3'] = round(float(trimesh.load(_exp(up)).intersection(shell_m).volume), 4)
        for d in (.5, 1.):                                # pressed d below the nominal rest
            p = c.translate((0, 0, -d))
            r[f'pressed_{d}_flange_frame_mm3'] = K._vol(rim.translate((0, 0, -d)), env['frame'])
            r[f'pressed_{d}_shell_mm3'] = round(float(trimesh.load(_exp(p)).intersection(shell_m).volume), 4)
        r['top_proud_of_face_mm'] = round(TOP - L.FACE_OUT, 2)
        rep[k] = r
        assert r['rest_shell_mm3'] < .05 and r['rest_push_cap_mm3'] < 1e-3 and r['lift_0p3_shell_mm3'] > .5
        assert r['pressed_1.0_flange_frame_mm3'] == 0 and r['rest_flange_to_frame_mm'] > 1.2 and r['pressed_1.0_shell_mm3'] < .05
        f.unlink()
    # Print top-down: flat top on the bed, nub up. One file serves both keys.
    c = cap().rotate((0, 0, 0), (1, 0, 0), 180)
    f = OUT / 'key_cap_v2_print.stl'; cq.exporters.export(c, str(f), tolerance=.02, angularTolerance=.1)
    m = trimesh.load(f); m.apply_translation(-m.bounds[0]); m.export(f)
    rep['print'] = K.check_print(m)
    cq.exporters.export(cap(), str(OUT / 'key_cap_v2.step'))
    (OUT / 'report.json').write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))
    p = rep['print']
    assert p['watertight'] and p['bodies'] == 1 and p['steep_overhang_area_mm2'] < 1
    print('PASS key cap v2')


def _exp(w, _n=[0]):
    _n[0] += 1; f = OUT / f'_tmp{_n[0]}.stl'
    cq.exporters.export(w, str(f), tolerance=.02, angularTolerance=.1)
    return f


if __name__ == '__main__':
    main()
    for t in OUT.glob('_tmp*.stl'): t.unlink()
