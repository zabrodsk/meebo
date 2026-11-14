"""Meebo edge clips, variant "fingers": a rigid printed T-clip with two sprung fingers on the face.

One clip per long wall (2 per box), centred at board Y60 on X=-12 and X=102.
  - Rigid part: a 1.2 mm back lip that reaches 4 mm under the back plate (and runs the full clip
    length, so the box rests on two long feet and cannot rock), a 3 mm spine up the outside of the
    wall, and a header bar that sits 0.4 mm above the face even when the shell is 2.5 mm proud.
  - Spring: two cantilever fingers leave the header along +-Y over the face band. Each ends in a
    short stem with a round nub. The fingers are printed pre-curved (the negative of the nominal
    deflection), so in the free state the nub bottoms are 1.5 mm below the face (preload) and once
    installed at the nominal stack the whole top bar is straight and flat. The stems have a 40 deg
    ramp on their outer side so the clip can be pushed on from the side at the nominal stack.
Spring maths (Euler-Bernoulli cantilever, clamped at the header, point load at the nub):
    F = 3 E I d / L^3,  I = w t^3 / 12,  strain = 3 t d / (2 L^2)
with E = 2500 MPa, w = finger width across the face band, t = finger thickness (Z), L = root to nub.
Interference is checked on the actual deflected mesh (beam curve to the stem, rigid stem rotated
with the tip slope), solved so the nub sits 0.02 mm above the face, at the nominal stack and with
the shell translated +2.5 mm (proud).
Print: outer face of the spine on the bed (all pieces lie on their outside); the fingers bend in
the layer plane. Every face is vertical in that pose except the 40 deg stem ramps.
Run from cad/: .venv/bin/python clips_fingers.py
"""
import json
import re
import subprocess
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import Point
from shapely.geometry import box as sbox
from shapely.ops import unary_union

from meebo_layout import W, CX, FACE_OUT

ROOT = Path(__file__).resolve().parent
NAME = 'fingers'
OUT = ROOT / 'out' / f'clips_{NAME}'; OUT.mkdir(parents=True, exist_ok=True)
SCRATCH = Path('/private/tmp/claude-501/-Users-dusanzabrodsky-Developer-JUNCTION/'
               'a1bc3754-e5c9-47f9-a569-358c888e49e0/scratchpad')
SLICER = '/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer'

E, EPS_MAX, RHO = 2500., .018, 1.24       # PLA modulus (MPa), strain limit, density (g/cm3)
STACK = FACE_OUT                          # back underside Z0 .. face Z22.1
PRELOAD, MAX_EXTRA = 1.5, 2.5             # nub bottoms below the face when free; tolerated proud shell
CLEAR = .4                                # header / finger underside above the face at +2.5 proud
YC = 60.                                  # clip centre along the long wall (board Y)

# Local clip frame: x = v along the edge (0 = clip centre), y = u inward from the outer wall
# (0 = wall plane, spine is at -T..0), z = board Z.
B, T = 12., 3.                            # spine width along the edge, spine thickness off the wall
U_IN = 4.5                                # fingers/header reach this far inward over the face
REACH, BACK_T, LEAD = 4., 1.2, .6         # back lip: reach under the back, thickness, tip lead-in
L, TF, R_NUB = 27., 1.8, 1.5              # finger length (root -> nub centre), thickness, nub radius
BOSS = 1.0                                # extra header thickness over the spine (stiff root)
U_RAMP, RAMP_DEG = 2.3, 40.               # stem ramp: flat nub from U_RAMP inward, 40 deg outboard
R_FIL, R_RND = 1.2, .4                    # concave fillets, convex edge rounds (side profile)
WF = U_IN + T                             # finger width (u): -T .. U_IN, flush with the spine's outside

Z_R = STACK + MAX_EXTRA + CLEAR           # finger / header underside, 25.0
Z_TOP = Z_R + TF                          # finger top, 26.8
Z_NB = STACK - PRELOAD                    # free nub bottom, 20.6 (the CAD is built flat, nub on Z22.1)
Z_AX = Z_R + TF / 2                       # finger neutral axis
V_TIP = B / 2 + L                         # nub centre
V_END = V_TIP + R_NUB                     # clip half length
X_RIGID = L - R_NUB - R_FIL - .5          # beyond this (from the root) the finger+stem move rigidly


# ---------------------------------------------------------------- geometry
def smooth(g):
    return g.buffer(R_FIL, 48).buffer(-R_FIL, 48).buffer(-R_RND, 48).buffer(R_RND, 48)


def profiles():
    """Side profiles (v, Z): 1 = outside the wall (u -T..0), 2 = over the face (u 0..U_IN),
    3 = back lip under the back (u 0..REACH)."""
    bar = sbox(-V_END, Z_R, V_END, Z_TOP)
    boss = sbox(-B / 2, Z_R, B / 2, Z_TOP + BOSS)
    stems = unary_union([g for s in (-1, 1) for g in
                         (sbox(s * V_TIP - R_NUB, STACK + R_NUB, s * V_TIP + R_NUB, Z_R + .01),
                          Point(s * V_TIP, STACK + R_NUB).buffer(R_NUB, 48))])
    spine = sbox(-B / 2, -BACK_T, B / 2, Z_TOP)
    lip = sbox(-V_END, -BACK_T, V_END, 0)
    p1 = smooth(unary_union([bar, boss, stems, spine, lip]))
    p2 = smooth(unary_union([bar, boss, stems]))
    p3 = smooth(lip)
    # print-overhang guarantee: each slab above the bed lies within the slab below it
    assert p2.difference(p1).area < 1e-3 and p3.difference(p1).area < 1e-3
    return p1, p2, p3


def slab(poly, u0, u1):
    pts = [tuple(p) for p in np.asarray(poly.exterior.coords)[:-1]]
    return cq.Workplane('XZ').polyline(pts).close().extrude(-(u1 - u0)).translate((0, u0, 0))


def prism_vu(pts_uz, x0, x1):
    """(u, Z) polygon extruded along v from x0 to x1."""
    return cq.Workplane('YZ').polyline(pts_uz).close().extrude(x1 - x0).translate((x0, 0, 0))


def clip_flat():
    """The clip as installed at the nominal stack (fingers straight, nubs on Z22.1)."""
    p1, p2, p3 = profiles()
    c = slab(p1, -T, 0).union(slab(p2, 0, U_IN)).union(slab(p3, 0, REACH))
    # 40 deg ramp on the outboard side of each stem (push-on lead-in, prints without support)
    u_top = U_RAMP - (Z_R - STACK) / np.tan(np.radians(RAMP_DEG))
    ramp = [(U_RAMP, STACK - 1), (U_RAMP, STACK), (u_top, Z_R), (-T - 1, Z_R), (-T - 1, STACK - 1)]
    a, b = V_TIP - R_NUB - R_FIL - .3, V_END + .3
    for x0, x1 in ((a, b), (-b, -a)):
        c = c.cut(prism_vu(ramp, x0, x1))
    # 45 deg lead-in on the top edge of the back-lip tip
    lead = [(REACH - LEAD - 1, 1), (REACH + 1, 1), (REACH + 1, -LEAD - 1)]
    c = c.cut(prism_vu(lead, -V_END - 1, V_END + 1))
    return c


def to_mesh(w, f):
    cq.exporters.export(w, str(f), tolerance=.01, angularTolerance=.08)
    m = trimesh.load(f); f.unlink()
    return m


# ---------------------------------------------------------------- spring
def beam_w(x, d):
    xi = np.clip(x / L, 0, 1)
    return d * xi ** 2 * (3 - xi) / 2


def deform(m, d):
    """Deflect both fingers of the flat clip (local frame) so their tips rise by d (d<0: down)."""
    v = m.vertices.copy()
    sel = (v[:, 2] > 10) & (np.abs(v[:, 0]) > B / 2)
    s = np.sign(v[:, 0]); x = np.abs(v[:, 0]) - B / 2; z = v[:, 2]
    beam = sel & (x <= X_RIGID)
    v[beam, 2] += beam_w(x[beam], d)
    rig = sel & (x > X_RIGID)
    th = np.arctan(1.5 * d / L)                          # tip slope of a tip-loaded cantilever
    dx, dz = x[rig] - L, z[rig] - Z_AX
    xn = L + dx * np.cos(th) - dz * np.sin(th)
    zn = Z_AX + dx * np.sin(th) + dz * np.cos(th) + d
    v[rig, 0] = s[rig] * (xn + B / 2); v[rig, 2] = zn
    return trimesh.Trimesh(v, m.faces, process=False)


def nub_bottom(m):
    v = m.vertices
    return v[(v[:, 2] > 10) & (np.abs(v[:, 0]) > B / 2 + X_RIGID), 2].min()


def solve_d(m, target):
    lo, hi = -6., 8.
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if nub_bottom(deform(m, mid)) < target else (lo, mid)
    return hi


def spring(d):
    I = WF * TF ** 3 / 12
    return {'force_per_finger_N': round(3 * E * I * d / L ** 3, 2),
            'root_strain_pct': round(100 * 3 * TF * d / (2 * L ** 2), 2),
            'tip_deflection_mm': round(d, 3)}


# ---------------------------------------------------------------- placement
def place_matrix(side):
    """Local -> board frame. side -1: wall X=-12 (inward +X), +1: wall X=102 (inward -X)."""
    ang = -np.pi / 2 if side == -1 else np.pi / 2
    M = trimesh.transformations.rotation_matrix(ang, [0, 0, 1])
    M[:3, 3] = [CX + side * W / 2, YC, 0]
    return M


def placed(m_local, side):
    m = m_local.copy(); m.apply_transform(place_matrix(side)); return m


def print_pose(m_local):
    m = m_local.copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))  # u -> +Z
    m.apply_translation(-m.bounds[0])
    return m


def print_check(m):
    n = m.face_normals; up = m.triangles_center[:, 2] > 1e-3
    steep = up & (n[:, 2] < -np.cos(np.radians(45.5)))      # > 44.5 deg overhang from vertical
    return {'extents_mm': m.extents.round(2).tolist(), 'watertight': bool(m.is_watertight),
            'bodies': len(m.split(only_watertight=False)), 'volume_cm3': round(m.volume / 1000, 3),
            'mass_g_solid': round(m.volume / 1000 * RHO, 2),
            'steepest_down_face_deg_from_vertical': round(float(np.degrees(np.arcsin(
                np.clip(-n[up, 2].min(), 0, 1)))), 1),
            'steep_overhang_area_mm2': round(float(m.area_faces[steep].sum()), 3)}


def slice_set(f):
    g = SCRATCH / f'clips_{NAME}_set.gcode'; SCRATCH.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([SLICER, '--export-gcode', '--load', str(ROOT / 'print/profiles/printer_p1s.ini'),
                        '--load', str(ROOT / 'print/profiles/meebo_common.ini'), '-o', str(g), str(f)],
                       check=True, capture_output=True, timeout=300)
        txt = g.read_text(errors='ignore')
        t = re.search(r'estimated printing time \(normal mode\) = (.+)', txt)
        gr = re.search(r'filament used \[g\] = ([\d.]+)', txt)
        return {'printer': 'P1S', 'time': t.group(1).strip() if t else None,
                'filament_g': float(gr.group(1)) if gr else None, 'gcode': str(g)}
    except Exception as e:  # slicer missing / failed: report, do not hide
        return {'error': repr(e)}


# ---------------------------------------------------------------- main
def main():
    shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')
    back = trimesh.load(ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl')
    assert shell.is_watertight and back.is_watertight
    flat = to_mesh(clip_flat(), OUT / '_flat.stl')
    fine = trimesh.Trimesh(*trimesh.remesh.subdivide_to_size(flat.vertices, flat.faces, max_edge=1.5))
    assert fine.is_watertight
    d_free = solve_d(fine, Z_NB)                         # pre-curve: free nubs 1.5 below the face
    free = deform(fine, d_free)
    assert free.is_watertight and abs(nub_bottom(free) - Z_NB) < .01

    rep = {'variant': NAME, 'pieces_per_box': 2, 'pieces_identical': True,
           'sites_board': [[CX - W / 2, YC], [CX + W / 2, YC]],
           'clip_span_board_Y': [YC - V_END, YC + V_END],
           'geometry_mm': {'finger_length_root_to_nub': L, 'finger_thickness_Z': TF,
                           'finger_width_u': WF, 'nub_radius': R_NUB, 'nub_contact_band_inward': [U_RAMP, U_IN],
                           'spine_width': B, 'spine_thickness': T, 'back_lip_thickness': BACK_T,
                           'back_lip_reach': REACH, 'back_lip_length_along_edge': 2 * V_END,
                           'header_underside_Z': Z_R, 'finger_top_Z': Z_TOP, 'header_top_Z': Z_TOP + BOSS,
                           'height_above_face_fingers': round(Z_TOP - STACK, 2),
                           'height_above_face_header': round(Z_TOP + BOSS - STACK, 2),
                           'free_nub_bottom_Z': round(float(nub_bottom(free)), 3),
                           'free_finger_precurve_tip_drop': round(-d_free, 3)},
           'spring_model': {'formula': 'F = 3*E*I*d/L^3, I = w*t^3/12, strain = 3*t*d/(2*L^2)',
                            'assumptions': 'uniform finger clamped rigidly at the header, point load at the '
                                           'nub, small deflection; E = 2500 MPa; d solved on the deflected '
                                           'mesh so the nub sits on the face (+0.02 mm)',
                            'E_MPa': E, 'w_mm': WF, 't_mm': TF, 'L_mm': L},
           'interference_mm3': {}, 'clearance_mm': {}}

    cases = {'nominal': 0., 'shell_2.5_proud': MAX_EXTRA, 'stack_21.6': -.5}
    springs = {}
    for name, dz in cases.items():
        face = STACK + dz
        dp = solve_d(fine, face + .02)                   # relative to the flat (nominal) shape
        sp = spring(dp - d_free); springs[name] = sp     # deflection from the free shape
        sp['force_per_clip_N'] = round(2 * sp['force_per_finger_N'], 2)
        sp['force_per_box_N'] = round(4 * sp['force_per_finger_N'], 2)
        m = deform(fine, dp)
        rep['clearance_mm'][f'top_of_clip_above_face_{name}'] = round(m.bounds[1, 2] - face, 2)
        v = m.vertices
        body = (v[:, 2] > 10) & (np.abs(v[:, 0]) < B / 2 + X_RIGID - .5) & (v[:, 1] > 0)
        rep['clearance_mm'][f'finger_and_header_underside_above_face_{name}'] = round(v[body, 2].min() - face, 3)
        stem = (v[:, 2] > 10) & (np.abs(v[:, 0]) > B / 2 + X_RIGID)
        rep['clearance_mm'][f'nub_bottom_above_face_{name}'] = round(v[stem, 2].min() - face, 3)
        for side in (-1, 1):
            pm = placed(m, side)
            sh = shell.copy(); sh.apply_translation([0, 0, dz])
            vol = {k: round(float(pm.intersection(t).volume), 4) for k, t in (('shell', sh), ('back', back))}
            rep['interference_mm3'][f'x{0 if side == -1 else 1}_{name}'] = vol
    rep['spring'] = springs
    rep['spring']['max_extra_before_strain_limit_mm'] = round(EPS_MAX * 2 * L ** 2 / (3 * TF) - PRELOAD, 2)

    # Placed copies for the viewer, at the nominal stack.
    d_nom = springs['nominal']['tip_deflection_mm']
    m_nom = deform(fine, solve_d(fine, STACK + .02))
    for side, tag in ((-1, 'x0'), (1, 'x1')):
        placed(m_nom, side).export(OUT / f'placed_{tag}.stl')

    # Print set: both clips lying on their outside, side by side.
    pr = print_pose(free)
    pr.export(OUT / f'{NAME}_clip_print.stl')
    rep['print_piece'] = print_check(pr)
    two = [pr.copy() for _ in range(2)]
    two[1].apply_translation([0, pr.extents[1] + 6, 0])
    st = trimesh.util.concatenate(two)
    st.export(OUT / f'{NAME}_set_print.stl')
    rep['print_set'] = {'file': str(OUT / f'{NAME}_set_print.stl'), 'pieces': 2,
                        'extents_mm': st.extents.round(2).tolist(), 'z_min': float(st.bounds[0, 2]),
                        'slice': slice_set(OUT / f'{NAME}_set_print.stl')}

    (OUT / 'report.json').write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))

    # ---- checks
    p = rep['print_piece']
    assert p['watertight'] and p['bodies'] == 1 and p['steep_overhang_area_mm2'] < .5, p
    assert abs(rep['print_set']['z_min']) < 1e-6
    assert max(x for v in rep['interference_mm3'].values() for x in v.values()) < .05, 'clip hits the case'
    assert min(v for k, v in rep['clearance_mm'].items() if k.startswith('finger')) >= .3
    assert rep['clearance_mm']['top_of_clip_above_face_nominal'] <= 6
    assert all(0 < v < .05 for k, v in rep['clearance_mm'].items() if k.startswith('nub'))
    assert springs['shell_2.5_proud']['root_strain_pct'] <= 100 * EPS_MAX
    assert 1.5 <= springs['nominal']['force_per_finger_N'] <= 3.
    assert springs['stack_21.6']['force_per_finger_N'] > .5          # still preloaded on a thin stack
    assert 17 <= rep['clip_span_board_Y'][0] and rep['clip_span_board_Y'][1] <= 105
    assert U_IN <= 5 and Z_NB + 1e-9 >= STACK - PRELOAD
    print(f'nominal d={d_nom}')
    print('PASS clips_fingers')


if __name__ == '__main__':
    main()
