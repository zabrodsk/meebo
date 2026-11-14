"""Meebo edge clips: four printed C-clips that hold the front shell and the v2 back together.

Each clip hooks a 1.2 lip under the back and a 1.8 lip 4 mm over the face. The spine between
them, lying flat on the side wall, is a meander spring (four arms), so one clip takes the
nominal 22.1 stack with 1.5 mm of preload and still opens 2.5 mm further before PLA strain
reaches 1.8 %: the halves stay tight if the shell sits up to ~2.5 mm proud.

Placement: both long walls at board Y30 and Y90, clear of the fused snap windows near the
corners (Y -9..16 and 106..131) and of the USB-C opening on the short wall.
Print: outer face down, lips up, no supports; the spring arms lie in the layer plane.
Run from cad/: .venv/bin/python clips.py
"""
import json
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from meebo_layout import W, CX, FACE_OUT

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out' / 'clips_meander'; OUT.mkdir(parents=True, exist_ok=True)

E, EPS_MAX = 2500., .018                 # printed PLA modulus (MPa), strain limit
STACK = FACE_OUT                         # back underside Z0 to face Z22.1
PRELOAD, MAX_EXTRA = 1.5, 2.5            # free opening = STACK - PRELOAD; tolerated oversize
B, T = 22., 3.                           # width along the edge, spine thickness off the wall
REACH = 4.                               # lip overlap onto the face and under the back
BACK_T, FRONT_T = 1.2, 1.8               # lip thicknesses (the back lips are the desk feet)
BAR, N, ARM, CON = 2., 4, 1.9, 2.        # end bars, spring arms, arm height, connector width
LEAD = (.8, 1.)                          # 45-degree lead-ins on the back and front lip tips
SITES = [(-1, 30.), (-1, 90.), (1, 30.), (1, 90.)]   # (wall side, board Y of the clip centre)
OPEN = STACK - PRELOAD


def clip(opening=OPEN):
    """Local frame: X along the edge (0..B), Y out of the wall (0..T; lips reach to -REACH),
    Z = box Z. `opening` is the gap between the lips; the meander gaps share the stretch."""
    gap = (opening - 2 * BAR - N * ARM) / (N + 1)
    bx = lambda x, y, z, dx, dy, dz: cq.Workplane('XY').box(dx, dy, dz, centered=False).translate((x, y, z))
    c = bx(0, -REACH, -BACK_T, B, REACH + T, BACK_T)                       # back lip
    c = c.union(bx(0, 0, 0, B, T, BAR))                                    # bottom bar
    z = BAR
    for i in range(N + 1):                                                 # connector, then arm
        x = 0 if i % 2 == 0 else B - CON
        c = c.union(bx(x, 0, z - .01, CON, T, gap + .02))
        z += gap
        if i < N:
            c = c.union(bx(0, 0, z, B, T, ARM)); z += ARM
    c = c.union(bx(0, 0, z, B, T, BAR))                                    # top bar
    assert abs(z + BAR - opening) < 1e-6
    c = c.union(bx(0, -REACH, opening, B, REACH + T, FRONT_T))             # front lip
    for z0, s, d in ((0, 1, LEAD[0]), (opening, -1, LEAD[1])):             # lead-ins on the lip tips
        wedge = (cq.Workplane('YZ').polyline([(-REACH - .01, z0), (-REACH + d, z0), (-REACH - .01, z0 + s * (d + .01))])
                 .close().extrude(B + 2).translate((-1, 0, 0)))
        c = c.cut(wedge)
    return c


def place(c, side, yc):
    """Local clip -> board frame on the long wall (side -1: x = CX - W/2, +1: x = CX + W/2)."""
    m = c.translate((-B / 2, 0, 0))
    if side == -1:   # outward is -X: local Y -> -X, local X -> Y
        m = m.rotate((0, 0, 0), (0, 0, 1), 90).translate((CX - W / 2, yc, 0))
    else:
        m = m.rotate((0, 0, 0), (0, 0, 1), -90).translate((CX + W / 2, yc, 0))
    return m


def spring():
    L = B - 2 * CON
    I = T * ARM ** 3 / 12
    k = 12 * E * I / L ** 3 / N                          # guided arms in series
    strain = lambda s: 3 * ARM * (s / N) / L ** 2
    return {'arm_span_mm': L, 'stiffness_N_per_mm': round(k, 2),
            'clamp_at_nominal_N': round(k * PRELOAD, 1), 'clamp_at_max_N': round(k * (PRELOAD + MAX_EXTRA), 1),
            'strain_at_nominal_pct': round(100 * strain(PRELOAD), 2),
            'strain_at_max_pct': round(100 * strain(PRELOAD + MAX_EXTRA), 2),
            'max_extra_before_limit_mm': round(EPS_MAX * L ** 2 * N / (3 * ARM) - PRELOAD, 2)}


def export(w, f):
    cq.exporters.export(w, str(f), tolerance=.02, angularTolerance=.1)
    return trimesh.load(f)


def main():
    sp = spring()
    assert sp['strain_at_max_pct'] <= 100 * EPS_MAX
    shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')
    back = trimesh.load(ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl')
    rep = {'spring': sp, 'free_opening_mm': OPEN, 'sites_board_xy': [], 'interference_mm3': {}}
    tmp = OUT / '_tmp.stl'
    for side, yc in SITES:
        x = CX + side * W / 2
        rep['sites_board_xy'].append([x, yc])
        for name, op in (('nominal', STACK + .02), ('shell_2.5_proud', STACK + MAX_EXTRA + .02)):
            m = export(place(clip(op), side, yc), tmp)
            sh = shell.copy()
            if name != 'nominal': sh.apply_translation([0, 0, MAX_EXTRA])
            v = sum(float(m.intersection(t).volume) for t in (sh, back))
            rep['interference_mm3'][f'{side:+d}_{yc:g}_{name}'] = round(v, 4)
    tmp.unlink()
    # Placed copies for the viewer, at the nominal stack.
    asm = trimesh.util.concatenate([export(place(clip(STACK), s, y), OUT / '_p.stl') for s, y in SITES])
    asm.export(OUT / 'clips_placed.stl'); (OUT / '_p.stl').unlink()
    # Print: outer face on the bed (local Y = T -> Z0), lips up. Four in a row.
    one = clip().rotate((0, 0, 0), (1, 0, 0), 90)           # local Y -> Z
    m = export(one, OUT / 'clip_print.stl')
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
    m.apply_translation(-m.bounds[0]); m.export(OUT / 'clip_print.stl')
    n = m.face_normals; up = m.triangles_center[:, 2] > 1e-3
    rep['print'] = {'extents_mm': m.extents.round(2).tolist(), 'watertight': bool(m.is_watertight),
                    'bodies': len(m.split(only_watertight=False)), 'volume_cm3': round(m.volume / 1000, 3),
                    'down_facing_area_above_bed_mm2': round(float(m.area_faces[up & (n[:, 2] < -.72)].sum()), 3)}
    four = [m.copy() for _ in range(4)]
    for i, c in enumerate(four): c.apply_translation([0, i * (m.extents[1] + 6), 0])
    trimesh.util.concatenate(four).export(OUT / 'clips_x4_print.stl')
    (OUT / 'report.json').write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))
    p = rep['print']
    assert p['watertight'] and p['bodies'] == 1 and p['down_facing_area_above_bed_mm2'] < .5
    assert max(rep['interference_mm3'].values()) < .05, 'clip hits the case'
    print('PASS clips')


if __name__ == '__main__':
    main()
