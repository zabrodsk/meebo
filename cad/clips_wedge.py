"""Meebo edge clips, variant `wedge`: a rigid printed C-frame plus a sliding locking wedge.

No spring, so the clamp does not depend on a pre-bent PLA flexure. Each frame hooks a 1.2 lip
under the back and reaches 5 mm over the face with a stiff lip whose underside is a 1:8 ramp.
A separate wedge slides ALONG the edge between the face and that ramp; pushing it in takes up
whatever gap the stack leaves (the shell may sit up to 2.5 proud). Matching shallow sawtooth on
the wedge top and on the ramp let it slide in and stop it backing out.

The lip underside is V-shaped along the edge (an 8 mm ramp from each end, flat in the middle),
so the frame is symmetric and one part works for both insertion directions: on each wall the
Y30 wedge goes in from the Y20 end (toward +Y) and the Y90 wedge from the Y100 end (toward -Y),
so the wedges never meet and only reach toward the corners when the shell sits proud.

Frames: 4 per box, both long walls at Y30 and Y90 (clear of the snap windows at Y -9..16 and
106..131). Wedges: 4 per box.
Print: frames lie on an end face (the C-profile in the layer plane, so the lips and spine bend
in-plane, not across layers); wedges lie on a side face (the taper and teeth in the layer plane).
No supports.
Run from cad/: .venv/bin/python clips_wedge.py
"""
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import Polygon

from meebo_layout import W, CX, FACE_OUT

ROOT = Path(__file__).resolve().parent
NAME = 'wedge'
OUT = ROOT / 'out' / f'clips_{NAME}'; OUT.mkdir(parents=True, exist_ok=True)
SCRATCH = Path('/private/tmp/claude-501/-Users-dusanzabrodsky-Developer-JUNCTION/'
               'a1bc3754-e5c9-47f9-a569-358c888e49e0/scratchpad')
SLICER = Path('/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer')

E, EPS_MAX = 2500., .018                  # printed PLA modulus (MPa), strain limit
FACE = FACE_OUT                           # 22.1, nominal face height (back underside Z0)
PROUD, LOW = 2.5, -.5                     # shell offsets the clip must take
SITES = [(-1, 30.), (-1, 90.), (1, 30.), (1, 90.)]   # (wall side, board Y of the frame centre)

# ---- frame (local: x along the edge, y outward from the wall face, z = box Z) ----
B = 20.                                   # frame width along the edge
C = .15                                   # spine clearance off the wall
TS = 4.                                   # spine thickness (outward)
BACK_T, BACK_REACH, BACK_LEAD = 1.2, 4., .6
LIP_REACH = 5.                            # front lip reaches 5 mm in from the wall
Z_TOP = 29.0                              # top of the front lip
Z_LIPBOT = 25.0                           # lip block bottom before the channel is cut
CORNER = .6                               # 45-degree fill in the spine / front lip corner
ROOT_FILLET = (.5, .4)                    # back lip root fill (up the spine, along the lip)

# ---- taper / teeth ----
TAPER = 1 / 8.                            # 1:8, 7.1 degrees
PAD = 8.                                  # ramp length from each frame end
G_E, G_F = 4.3, 3.3                       # nominal gap face->ramp at the entry / inner end of the ramp
P, HT, RISE = 2.0, .25, .3                # tooth pitch along x, tooth height, run of the steep flank
MID_RELIEF = .1                           # middle flat sits this much above the highest tooth
X_E = -B / 2                              # entry end for a left-entry wedge

# ---- wedge (left-entry, nominal) ----
T0, T1 = .7, 4.4                          # nominal taper thickness at the thin / thick end
LAND, TAB_L, TAB_H = 3.5, 2.5, 3.5        # flat land behind the taper, grip tab length and rise
WY0, WY1 = -4.75, -.9                     # wedge across the face: 0.9 .. 4.75 mm in from the edge


def G(x):
    """Nominal taper line: gap above the face along x for the left-entry ramp."""
    return G_E - (x - X_E) * TAPER


def saw_pts(x0, x1):
    """Interface polyline (x, gap) = taper line + sawtooth between x0 and x1 (x increasing).
    Teeth: a steep rise of HT over RISE at every pitch start (anchored at the entry), then a
    gentle descent; the steep flanks face the back-out direction."""
    def saw(x):
        ph = (x - X_E) % P
        return -HT / 2 + HT * ph / RISE if ph < RISE else HT / 2 - HT * (ph - RISE) / (P - RISE)
    xs = {x0, x1}
    k0, k1 = math.floor((x0 - X_E) / P), math.ceil((x1 - X_E) / P)
    for k in range(k0, k1 + 1):
        for xx in (X_E + k * P, X_E + k * P + RISE):
            if x0 < xx < x1:
                xs.add(xx)
    xs = sorted(xs)
    return [(x, G(x) + saw(x)) for x in xs]


def prism(poly2d, axis, a0, a1):
    """Extrude a 2D polygon. axis='y': poly in (x,z), extruded y=a0..a1.
    axis='x': poly in (y,z), extruded x=a0..a1."""
    m = trimesh.creation.extrude_polygon(Polygon(poly2d), a1 - a0)   # (u,v,w), w = extrusion
    if axis == 'y':      # (u,v,w) -> (x=u, y=a0+w, z=v)
        T = np.array([[1, 0, 0, 0], [0, 0, 1, a0], [0, 1, 0, 0], [0, 0, 0, 1.]])
    else:                # (u,v,w) -> (x=a0+w, y=u, z=v)
        T = np.array([[0, 0, 1, a0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])
    m.apply_transform(T)       # trimesh flips the winding itself when T is a reflection
    m.fix_normals()
    return m


def channel_profile():
    """Lip underside (x, z) at nominal, from x=-B/2 to B/2: ramp + teeth, flat middle, mirrored ramp."""
    left = saw_pts(X_E, X_E + PAD)
    mid = G_F + HT / 2 + MID_RELIEF
    pend = left[-1]
    ramp_run = .5                          # 0.5 run 35-degree step up into the flat middle (printable)
    left = left + [(pend[0] + ramp_run, mid)]
    right = [(-x, g) for x, g in reversed(left)]
    pts = left + right
    return [(x, FACE + g) for x, g in pts]


def frame():
    yo = C + TS
    # C-profile in (y, z), extruded along the edge.
    cprof = [(-BACK_REACH, -BACK_T), (yo, -BACK_T), (yo, Z_TOP), (-LIP_REACH, Z_TOP), (-LIP_REACH, Z_LIPBOT),
             (C - CORNER, Z_LIPBOT), (C, Z_LIPBOT - CORNER), (C, ROOT_FILLET[0]), (C - ROOT_FILLET[1], 0.),
             (-BACK_REACH + BACK_LEAD, 0.), (-BACK_REACH, -BACK_LEAD)]
    f = prism(cprof, 'x', -B / 2, B / 2)
    # Channel under the lip: everything below the V-ramp, across the wedge band.
    u = channel_profile()
    u[0] = (u[0][0] - .2, u[0][1]); u[-1] = (u[-1][0] + .2, u[-1][1])
    ch = [(u[0][0], Z_LIPBOT - 1.)] + u + [(u[-1][0], Z_LIPBOT - 1.)]
    cut = prism(ch, 'y', -LIP_REACH - .3, C - CORNER)
    f = f.difference(cut)
    return f


def wedge_profile():
    """Left-entry wedge (x, z) at its nominal installed position on the nominal face."""
    x_thin = X_E + (G_E - T0) / TAPER
    x_thick = X_E - (T1 - G_E) / TAPER
    top = saw_pts(x_thick, x_thin)
    land_z = FACE + T1 - HT / 2
    x_land = x_thick - LAND
    x_tab = x_land - TAB_L
    poly = [(x_tab, FACE), (x_thin, FACE)]
    poly += [(x, FACE + g) for x, g in reversed(top)]
    poly += [(x_thick, land_z), (x_land, land_z), (x_land, land_z + TAB_H), (x_tab, land_z + TAB_H)]
    return poly, dict(x_thin=x_thin, x_thick=x_thick, x_tab=x_tab, length=x_thin - x_tab)


def wedge():
    poly, info = wedge_profile()
    return prism(poly, 'y', WY0, WY1), info


MIRROR_X = np.diag([-1., 1, 1, 1])


def wedge_at(w, d, hand):
    """Wedge pushed to contact for a face offset d (shell d mm proud); hand +1 left-entry, -1 right-entry."""
    m = w.copy()
    m.apply_translation([-d / TAPER, 0, d])
    if hand < 0:
        m.apply_transform(MIRROR_X)
    return m


def to_board(m, side, yc):
    m = m.copy()
    if side == -1:   # X = -12 - y, Y = yc + x
        T = np.array([[0, -1, 0, CX - W / 2], [1, 0, 0, yc], [0, 0, 1, 0], [0, 0, 0, 1.]])
    else:            # X = 102 + y, Y = yc - x
        T = np.array([[0, 1, 0, CX + W / 2], [-1, 0, 0, yc], [0, 0, 1, 0], [0, 0, 0, 1.]])
    m.apply_transform(T)
    return m


def hand_of(side, yc):
    """+1: wedge inserted toward local +x. Entries face the nearer corner."""
    want_plus_y = yc < 60
    local_plus_is_plus_y = side == -1
    return 1 if want_plus_y == local_plus_is_plus_y else -1


def vol_int(a, b):
    try:
        v = a.intersection(b).volume
    except Exception:
        return float('nan')
    return float(abs(v))


def print_check(m):
    n = m.face_normals
    above = m.triangles_center[:, 2] > 1e-3
    steep = above & (n[:, 2] < -math.sin(math.radians(45)) - 1e-3)
    return {'extents_mm': m.extents.round(2).tolist(), 'watertight': bool(m.is_watertight),
            'bodies': len(m.split(only_watertight=False)), 'volume_cm3': round(m.volume / 1000, 3),
            'mass_g_solid': round(m.volume / 1000 * 1.24, 2),
            'down_facing_steeper_than_45_area_mm2': round(float(m.area_faces[steep].sum()), 3)}


def mechanics():
    """Clamp force from a thumb push on the wedge (classic wedge with friction on both faces).
    Push F, clamp N:  F = N [tan(a + phi2) + tan(phi1)]   (phi1 face/wedge, phi2 wedge/lip)
    Back-out (self-locking) holds while a < phi1 + phi2; holding force to pull it back out:
    F_out = N [tan(phi2 - a) + tan(phi1)].
    Teeth: contact can sit on the tooth ramps, effective taper atan(TAPER + HT/(P-RISE))."""
    a = math.atan(TAPER)
    a_tooth = math.atan(TAPER + HT / (P - RISE))
    res = {'taper': '1:8', 'taper_deg': round(math.degrees(a), 2),
           'tooth_ramp_effective_taper_deg': round(math.degrees(a_tooth), 2),
           'travel_mm_per_mm_of_gap': 1 / TAPER,
           'formula': 'F_push = N*(tan(alpha+phi)+tan(phi)); self-locking while alpha < 2*phi '
                      '(even alpha < phi with friction on one face only)',
           'cases': []}
    for mu in (.2, .3, .4):
        phi = math.atan(mu)
        for F in (30., 50.):
            for nm, aa in (('smooth_taper', a), ('on_tooth_ramps', a_tooth)):
                N = F / (math.tan(aa + phi) + mu)
                res['cases'].append({'mu': mu, 'friction_angle_deg': round(math.degrees(phi), 1), 'push_N': F,
                                     'contact': nm, 'clamp_N': round(N, 1),
                                     'pull_out_force_N': round(N * (math.tan(phi - aa) + mu), 1),
                                     'self_locking': aa < 2 * phi})
    res['note'] = ('No spring: the clamp is whatever the thumb push sets (it does not depend on the stack '
                   'height, so it is the same at the nominal 22.1 and at +2.5 proud). Firm thumb push 30 N at '
                   'mu 0.3 gives ~40 N per clip, ~160 N per box. Teeth stop back-out after at most one pitch '
                   f'({P} mm travel = {P * TAPER:.2f} mm of gap).')
    return res


def frame_stiffness(N_list):
    """Beam estimate of the frame opening under clamp N (all in mm, N, MPa).
    Spine: constant moment M = N*a_f over its length -> opening N*a_f^2*Ls/(E*I_s).
    Lips: cantilevers from the spine inner face. Spine axial stretch added."""
    a_f = C + TS / 2 - (WY0 + WY1) / 2           # spine axis -> wedge contact centroid
    a_fl = C - (WY0 + WY1) / 2                   # spine inner face -> wedge contact centroid
    a_bl = C - (-.4 + (-BACK_REACH + BACK_LEAD)) / 2   # spine face -> back contact centroid
    t_f = Z_TOP - (FACE + G_E + HT / 2)          # thinnest front lip (at the entry teeth)
    Ls = (Z_TOP + Z_LIPBOT) / 2 + BACK_T / 2
    I_s, I_f, I_b = B * TS ** 3 / 12, B * t_f ** 3 / 12, B * BACK_T ** 3 / 12
    comp = (a_f ** 2 * Ls / (E * I_s) + a_fl ** 3 / (3 * E * I_f) + a_bl ** 3 / (3 * E * I_b)
            + Ls / (E * B * TS))
    K = 1 / comp
    out = {'spine_lever_mm': round(a_f, 2), 'front_lip_lever_mm': round(a_fl, 2), 'back_lip_lever_mm': round(a_bl, 2),
           'front_lip_min_thickness_mm': round(t_f, 2), 'spine_thickness_mm': TS, 'width_mm': B,
           'frame_stiffness_N_per_mm': round(K, 0), 'by_clamp': []}
    for N in N_list:
        s_sp = N * a_f / (B * TS ** 2 / 6) + N / (B * TS)
        s_fl = N * a_fl / (B * t_f ** 2 / 6)
        s_bl = N * a_bl / (B * BACK_T ** 2 / 6)
        pk = max(s_sp, s_fl, s_bl)
        out['by_clamp'].append({'clamp_N': N, 'frame_opening_mm': round(N / K, 3),
                                'stress_MPa': {'spine': round(s_sp, 1), 'front_lip_root': round(s_fl, 1),
                                               'back_lip_root': round(s_bl, 1)},
                                'peak_strain_pct': round(100 * pk / E, 2)})
    out['clamp_at_strain_limit_N'] = round(EPS_MAX * E * B * BACK_T ** 2 / 6 / a_bl, 0)
    return out


def slice_set(stl):
    if not SLICER.exists():
        return {'error': 'PrusaSlicer not found'}
    SCRATCH.mkdir(parents=True, exist_ok=True)
    g = SCRATCH / f'clips_{NAME}_set.gcode'
    cmd = [str(SLICER), '--export-gcode', '--load', str(ROOT / 'print/profiles/printer_p1s.ini'),
           '--load', str(ROOT / 'print/profiles/meebo_common.ini'), '-o', str(g), str(stl)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not g.exists():
        return {'error': (r.stderr or r.stdout)[-400:]}
    txt = g.read_text(errors='ignore')
    t = re.search(r'; estimated printing time \(normal mode\) = ([^\n]+)', txt)
    gr = re.search(r'; filament used \[g\] = ([0-9.]+)', txt)
    return {'printer': 'Bambu P1S profile', 'time': t.group(1) if t else None,
            'filament_g': float(gr.group(1)) if gr else None}


def main():
    fr = frame()
    wd, winfo = wedge()
    shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')
    back = trimesh.load(ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl')

    rep = {'variant': NAME, 'pieces_per_box': {'frames': 4, 'wedges': 4, 'total': 8},
           'sites_board_xy': [[CX + s * W / 2, y] for s, y in SITES],
           'geometry': {'frame_width_mm': B, 'spine_thickness_mm': TS, 'spine_clearance_mm': C,
                        'back_lip': {'thickness_mm': BACK_T, 'reach_mm': BACK_REACH},
                        'front_lip_reach_mm': LIP_REACH, 'front_lip_top_z': Z_TOP,
                        'ramp': {'length_each_end_mm': PAD, 'nominal_gap_entry_mm': G_E, 'nominal_gap_inner_mm': G_F,
                                 'middle_flat_gap_mm': G_F + HT / 2 + MID_RELIEF},
                        'teeth': {'pitch_mm': P, 'height_mm': HT, 'steep_flank_run_mm': RISE},
                        'wedge': {'thin_end_mm': T0, 'thick_end_mm': T1, 'length_mm': round(winfo['length'], 2),
                                  'width_mm': WY1 - WY0, 'band_from_edge_mm': [-WY1, -WY0],
                                  'land_mm': LAND, 'tab_mm': [TAB_L, TAB_H]},
                        'gap_range_covered_mm': [round(G_F - PROUD, 2), round(G_E - LOW, 2)]},
           'mechanics': mechanics(), 'interference_mm3': {}, 'wedge_travel_sweep_mm3': {}}
    rep['frame'] = frame_stiffness([20., 40., 60., 94.])

    # Wedge positions: contact position for each stack offset (shift -8 mm per mm proud).
    offsets = {'nominal': 0., 'shell_2.5_proud': PROUD, 'shell_0.5_low': LOW}
    for side, yc in SITES:
        h = hand_of(side, yc)
        fb = to_board(fr, side, yc)
        for nm, d in offsets.items():
            sh = shell.copy(); sh.apply_translation([0, 0, d])
            wb = to_board(wedge_at(wd, d, h), side, yc)
            key = f'{side:+d}_{yc:g}_{nm}'
            rep['interference_mm3'][key] = {
                'frame_vs_shell': round(vol_int(fb, sh), 4), 'frame_vs_back': round(vol_int(fb, back), 4),
                'wedge_vs_shell': round(vol_int(wb, sh), 4), 'wedge_vs_back': round(vol_int(wb, back), 4),
                'wedge_vs_frame': round(vol_int(wb, fb), 4)}
        # Sweep: at every stack offset in the range, every wedge position from fully withdrawn
        # (the proud-case contact point) to contact must be free.
        worst = 0.
        for d in np.arange(LOW, PROUD + 1e-6, .5):
            sh = shell.copy(); sh.apply_translation([0, 0, d])
            for back_off in np.arange(0., (PROUD - d) / TAPER + 1e-6, 4.):
                w = wd.copy(); w.apply_translation([-d / TAPER - back_off, 0, d])
                if h < 0: w.apply_transform(MIRROR_X)
                wb = to_board(w, side, yc)
                worst = max(worst, vol_int(wb, sh), vol_int(wb, back), vol_int(wb, fb))
        rep['wedge_travel_sweep_mm3'][f'{side:+d}_{yc:g}'] = round(worst, 4)

    # Wedge footprint along the edge (board Y) at each extreme, for the keep-out note.
    span = {}
    for side, yc in SITES[:2]:
        h = hand_of(side, yc)
        for nm, d in offsets.items():
            wb = to_board(wedge_at(wd, d, h), side, yc)
            span[f'{side:+d}_{yc:g}_{nm}'] = [round(wb.bounds[0][1], 1), round(wb.bounds[1][1], 1)]
    rep['wedge_board_Y_span'] = span

    # Placed copies (nominal stack) for the viewer.
    for tag, s in (('x0', -1), ('x1', 1)):
        parts = []
        for side, yc in SITES:
            if side != s:
                continue
            parts += [to_board(fr, side, yc), to_board(wedge_at(wd, 0., hand_of(side, yc)), side, yc)]
        trimesh.util.concatenate(parts).export(OUT / f'placed_{tag}.stl')

    # Print orientation.
    # Frame on its x=-B/2 end face: print (X,Y,Z) = (y, z, x).
    Pf = np.array([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0], [0, 0, 0, 1.]])
    fp = fr.copy(); fp.apply_transform(Pf); fp.apply_translation(-fp.bounds[0])
    # Wedge on its y=WY0 side face: print (X,Y,Z) = (z, x, y).
    Pw = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])
    wp = wd.copy(); wp.apply_transform(Pw); wp.apply_translation(-wp.bounds[0])
    fp.export(OUT / 'frame_print.stl'); wp.export(OUT / 'wedge_print.stl')
    rep['print'] = {'frame': print_check(fp), 'wedge': print_check(wp),
                    'orientation': {'frame': 'on its end face (C-profile in the layer plane; lips and spine '
                                             'load in-plane, ramp and teeth near-vertical walls)',
                                    'wedge': 'on its side face (taper, teeth and tab in the layer plane)'}}
    gap = 6.
    pieces = []
    for i in range(4):
        m = fp.copy(); m.apply_translation([i * (fp.extents[0] + gap), 0, 0]); pieces.append(m)
    y0 = fp.extents[1] + gap
    for i in range(4):
        m = wp.copy(); m.apply_translation([i * (wp.extents[0] + gap), y0, 0]); pieces.append(m)
    st = trimesh.util.concatenate(pieces)
    st.apply_translation([0, 0, -st.bounds[0][2]])
    set_path = OUT / f'{NAME}_set_print.stl'
    st.export(set_path)
    rep['print']['set'] = {'file': str(set_path.relative_to(ROOT)), 'extents_mm': st.extents.round(1).tolist(),
                           'pieces': len(pieces), 'bodies': len(st.split(only_watertight=False)),
                           'mass_g_solid': round(st.volume / 1000 * 1.24, 2)}
    rep['print']['slice'] = slice_set(set_path)

    (OUT / 'report.json').write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))

    # ---- checks ----
    for nm in ('frame', 'wedge'):
        p = rep['print'][nm]
        assert p['watertight'] and p['bodies'] == 1, f'{nm} not a single watertight body'
        assert p['down_facing_steeper_than_45_area_mm2'] < .5, f'{nm} has overhangs'
    assert rep['print']['set']['bodies'] == 8
    for k, v in rep['interference_mm3'].items():
        assert all(x < .05 for x in v.values()), f'interference at {k}: {v}'
    assert max(rep['wedge_travel_sweep_mm3'].values()) < .05, 'wedge fouls along its travel'
    assert all(c['self_locking'] for c in rep['mechanics']['cases'])
    worst_strain = max(c['peak_strain_pct'] for c in rep['frame']['by_clamp'])
    assert worst_strain <= 100 * EPS_MAX, 'frame strain over the limit'
    assert LIP_REACH <= 5. and -WY0 <= 5., 'face reach over 5 mm'
    print('PASS clips_wedge')


if __name__ == '__main__':
    main()
