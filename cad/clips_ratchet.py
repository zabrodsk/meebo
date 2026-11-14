"""Meebo ratchet clips: a cable-tie style two-piece clip, set to any stack height, no spring preload.

Base piece: a 1.2 lip under the back (it is also a desk foot) and a flat toothed strap rising up
the outside of the long wall, 1.45 off the wall. Sawtooth teeth (pitch 0.6, depth 0.4) on the
strap's two side edges: ramps face up, steps face down, so the slider goes down and cannot go up.
Slider piece: a 1.8 lip over the face (4 mm reach) on top of a tunnel that encloses the strap.
Inside the tunnel two in-plane cantilever pawls (rooted at the top, so they are in tension under
load) carry three teeth each; the right pawl is offset half a pitch from the left one, so the
slider catches every 0.3 mm. The pawl tails run out of the tunnel bottom into ears: spread the
ears ~0.7 mm apart to release. The tunnel side walls stop the pawls before the strain limit.

Placement: both long walls at board Y30 and Y90 (clear of the fused snap windows).
Print: both pieces lie on their outer face (away from the box wall), lips standing up; teeth and
pawls are in the layer plane and rise from the bed. The slider's inner plate is a 11.4 mm bridge
between the tunnel side walls, the only down-facing surface.
Run from cad/: .venv/bin/python clips_ratchet.py
"""
import json, re, subprocess
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
from meebo_layout import W, CX, FACE_OUT

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out' / 'clips_ratchet'; OUT.mkdir(parents=True, exist_ok=True)
SCRATCH = Path('/private/tmp/claude-501/-Users-dusanzabrodsky-Developer-JUNCTION/'
               'a1bc3754-e5c9-47f9-a569-358c888e49e0/scratchpad')

E, EPS_MAX, RHO = 2500., .018, 1.24     # printed PLA modulus (MPa), strain limit, g/cm3
STACK, S_MIN, S_MAX = FACE_OUT, FACE_OUT - .5, FACE_OUT + 2.5   # 22.1, 21.6, 24.6
SITES = [(-1, 30.), (-1, 90.), (1, 30.), (1, 90.)]               # (wall side, board Y of the clip)

# Local frame: x along the edge (centred), y out of the wall (0 = wall), z = box Z.
P, D, CL = .6, .4, .05          # tooth pitch, depth, pawl-tip clearance to the strap core
A = 3.                          # strap core half-width (teeth reach to A + D)
REACH = 4.                      # lip reach over the face / under the back
BACK_T, FRONT_T = 1.2, 1.8      # lip thicknesses
# base
BW = 20.                        # base lip / root block width along the edge
ROOT_H = 2.5                    # root block height above the back underside (stiffens the corner)
SY0, SY1 = 1.45, 3.45           # strap y range (2.0 thick, 1.45 off the wall)
Z_LO, N_T = 10.5, 12            # first tooth step (board Z) and tooth count
Z_HI = Z_LO + N_T * P           # 17.7
Z_TOP = 22.2                    # strap top (stays inside the slider's pocket)
TOP_CORE = A - .1               # strap half-width above the teeth (pawls slide on freely)
# slider (z = 0 at the lip underside = face)
XW, SW_IN = 7., 5.7             # tunnel outer half-width, side-wall inner face
YI, YO = 1.2, 5.05              # inner plate thickness (wall side), slider outer face
CH, CH_Y1 = 3.7, 3.7            # channel half-width (strap + teeth + 0.3) and outer y
POCKET = .8                     # channel goes this far up into the lip
OP = 2.5                        # outer plate half-width (bed side; clear of the pawl tips)
HH, LT = 1.5, 11.               # head height under the lip, tunnel length
PB0, PT = CH, 1.2               # pawl beam inner x, beam width (bending thickness)
PY0 = YI + .4                   # pawl y start (0.4 clear of the inner plate bridge)
L_MID = 8.                      # root to the middle of the tooth group
ZG_A = -HH - L_MID - 1.5 * P    # right pawl tooth group start (local z), 3 teeth
ZG_B = ZG_A + P / 2             # left pawl, half a pitch higher
BEAM_BOT, EAR_Z, EAR_X = -12., 1.2, 9.
LEAD = .6                       # lip-tip chamfers

assert abs((STACK + ZG_A - Z_LO) / P - round((STACK + ZG_A - Z_LO) / P)) < 1e-9, 'right pawl engaged at nominal'


def frac(v):
    return v - np.floor(v)


def prism(pts, y0, y1):
    """XZ polygon extruded over local y0..y1."""
    s = cq.Workplane('XZ').polyline(pts).close().extrude(y1 - y0).translate((0, y1, 0))
    bb = s.val().BoundingBox(); assert abs(bb.ymin - y0) < 1e-6 and abs(bb.ymax - y1) < 1e-6
    return s


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def strap_profile():
    r = [(A + D, 0.), (A + D, Z_LO)]
    for k in range(N_T):
        z = Z_LO + (k + 1) * P
        r.append((A, z))                       # up-facing ramp
        if k < N_T - 1: r.append((A + D, z))   # down-facing step
    r += [(TOP_CORE, Z_HI), (TOP_CORE, Z_TOP - .8), (TOP_CORE - .8, Z_TOP)]
    return r + [(-x, z) for x, z in reversed(r)]


def strap_w(z):
    """Strap half-width at board height z (vectorised)."""
    z = np.asarray(z, float)
    w = np.where(z < Z_LO, A + D, np.where(z < Z_HI, A + D * (1 - frac((z - Z_LO) / P)), TOP_CORE))
    return w


def base():
    b = box(-BW / 2, BW / 2, -REACH, SY1, -BACK_T, 0)                 # back lip (desk foot)
    b = b.union(box(-BW / 2, BW / 2, .1, SY1, -.01, ROOT_H))           # root block (0.1 off the wall)
    b = b.union(prism(strap_profile(), SY0, SY1))                     # toothed strap
    wedge = (cq.Workplane('YZ').polyline([(-REACH - .01, .01), (-REACH + LEAD, .01), (-REACH - .01, -LEAD)])
             .close().extrude(BW + 2).translate((-BW / 2 - 1, 0, 0)))
    return b.cut(wedge)                                                # lead-in on the lip tip


def pawl_teeth(zg):
    pts = [(PB0 + .01, zg), (A + D + CL, zg)]
    for k in range(3):
        z = zg + (k + 1) * P
        pts.append((A + CL, z))
        pts.append((A + D + CL, z) if k < 2 else (PB0 + .01, z))
    return pts


def pawl(zg, side, defl=0.):
    """Right (side +1) or left (-1) pawl: beam rooted in the head, 3 teeth, tail and ear."""
    p = box(PB0, PB0 + PT, PY0, YO, BEAM_BOT, -HH + .01)
    p = p.union(prism(pawl_teeth(zg), PY0, YO))
    p = p.union(box(PB0, EAR_X, PY0, YO, BEAM_BOT - EAR_Z, BEAM_BOT + .01))
    p = p.translate((defl, 0, 0))
    return p if side > 0 else p.mirror('YZ')


def slider(dA=0., dB=0.):
    s = box(-XW, XW, 0, YO, -LT, 0).union(box(-XW, XW, -REACH, YO, 0, FRONT_T))
    s = s.cut(box(-SW_IN, SW_IN, YI, YO + 1, -LT - 1, -HH))             # pawl/strap cavity (open to the outer face)
    s = s.cut(box(-CH, CH, YI, CH_Y1, -LT - 1, POCKET))                 # strap channel + pocket in the lip
    s = s.union(box(-OP, OP, CH_Y1, YO, -LT, -HH + .01))                # outer plate (bed side)
    s = s.union(pawl(ZG_A, 1, dA)).union(pawl(ZG_B, -1, dB))
    wedge = (cq.Workplane('YZ').polyline([(-REACH - .01, -.01), (-REACH + LEAD, -.01), (-REACH - .01, LEAD)])
             .close().extrude(2 * XW + 2).translate((-XW - 1, 0, 0)))
    return s.cut(wedge)


def ride(S, zg):
    """Outward deflection a pawl (group start zg, local) needs at slider height S to clear the strap."""
    z = S + zg + np.linspace(1e-4, 3 * P - 1e-4, 6001)
    xp = A + CL + D * (1 - frac((z - (S + zg)) / P))
    return float(max(0., (strap_w(z) - xp).max()))


def place(c, side, yc):
    """Local -> board frame on a long wall (side -1: x = CX - W/2, +1: x = CX + W/2)."""
    if side == -1:
        return c.rotate((0, 0, 0), (0, 0, 1), 90).translate((CX - W / 2, yc, 0))
    return c.rotate((0, 0, 0), (0, 0, 1), -90).translate((CX + W / 2, yc, 0))


def export(w, f):
    cq.exporters.export(w, str(f), tolerance=.02, angularTolerance=.1)
    return trimesh.load(f)


def to_print(m):
    """Outer face (max local y) on the bed, local -y up."""
    m = m.copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))   # z' = -y
    m.apply_translation(-m.bounds[0])
    return m


def inscribed_d(poly):
    lo, hi = 0., 50.
    for _ in range(30):
        r = (lo + hi) / 2
        if poly.buffer(-r).is_empty: hi = r
        else: lo = r
    return 2 * lo


def print_check(m):
    n, c = m.face_normals, m.triangles_center
    above = c[:, 2] > .05
    down = above & (n[:, 2] < -.72)
    steep = down & (n[:, 2] > -.999)
    flat = down & ~steep
    bridges = []
    for h in sorted(set(np.round(c[flat, 2], 2))):
        sel = flat & (np.abs(c[:, 2] - h) < .006)
        region = unary_union([Polygon(t[:, :2]).buffer(1e-4) for t in m.triangles[sel]])
        for poly in getattr(region, 'geoms', [region]):
            if poly.area < .05: continue
            ring = poly.buffer(.3).exterior
            pts = [ring.interpolate(t) for t in np.arange(0, ring.length, .25)]
            sup = m.contains(np.array([[p.x, p.y, h - .2] for p in pts]))
            bridges.append({'height_mm': float(h), 'area_mm2': round(poly.area, 2),
                            'span_mm': round(inscribed_d(poly), 2), 'edge_supported_frac': round(float(sup.mean()), 2)})
    return {'extents_mm': m.extents.round(2).tolist(), 'watertight': bool(m.is_watertight),
            'bodies': len(m.split(only_watertight=False)), 'volume_cm3': round(m.volume / 1000, 3),
            'grams_est': round(m.volume / 1000 * RHO, 2),
            'steep_overhang_area_mm2': round(float(m.area_faces[steep].sum()), 3), 'bridges': bridges}


def numbers():
    I = (YO - PY0) * PT ** 3 / 12                       # pawl beam, bending in-plane (about local y)
    L_min = -HH - (ZG_B + 3 * P)                        # root to the top (closest) tooth
    k = 3 * E * I / L_MID ** 3
    d_ride = D - CL
    eps = 3 * PT * d_ride / (2 * L_min ** 2)
    tan_a, mu = D / P, .3
    push = k * d_ride * (tan_a + mu) / (1 - mu * tan_a)
    L_ear = -HH - (BEAM_BOT - EAR_Z / 2)
    d_rel = D + .05                                     # tooth must clear the tips by 0.05
    P_rel = d_rel * 6 * E * I / (L_MID ** 2 * (3 * L_ear - L_MID))
    eps_rel = P_rel * L_ear * (PT / 2) / I / E
    h_e = min(SY1, YO) - max(SY0, PY0)                  # engaged tooth depth across the layers
    tau, teeth_eff = 20., 1.5
    tooth = tau * P * h_e * teeth_eff                   # one pawl holds (the other is half a pitch off)
    sig_layer, e_lip = 15., 2.
    base_lip = sig_layer * BW * BACK_T ** 2 / (6 * e_lip)
    slider_lip = sig_layer * 2 * XW * FRONT_T ** 2 / (6 * e_lip)
    strap_bend = 45. * (2 * (A + D)) * (SY1 - SY0) ** 2 / (6 * (e_lip + (SY0 + SY1) / 2))
    hold = min(tooth, base_lip, slider_lip, strap_bend)
    return {
        'formulae': {
            'pawl_strain': 'eps = 3*t*delta/(2*L^2), cantilever with tip deflection; t = beam width 1.2, '
                           'delta = tooth depth - tip clearance, L = root to the closest tooth (worst case)',
            'pawl_stiffness': 'k = 3*E*I/L^3, I = h*t^3/12 (h = beam depth across layers), L = root to the tooth-group middle',
            'push_force': 'F_z = k*delta*(tan a + mu)/(1 - mu*tan a) per pawl, tan a = depth/pitch, mu = 0.3',
            'release': 'ear load giving tooth deflection depth+0.05 at L_mid: P = d*6EI/(L^2(3L_ear - L)); root strain = P*L_ear*(t/2)/(E*I)',
            'holding': 'min of: tooth shear tau*pitch*engaged_depth*1.5 effective teeth on ONE pawl (tau 20 MPa in-layer), '
                       'base / slider lip bending across layers (sigma 15 MPa, load centroid 2 mm in from the wall), '
                       'strap out-of-plane bending at the root (45 MPa in-layer, arm = lip load to strap centre). '
                       'Rough hand estimates, not FEA.',
            'clamp': 'positive lock, no spring: preload = 0 N at any stack; play after release of the hand = '
                     'distance to the next catch, 0..pitch/2'},
        'E_MPa': E, 'pawl_beam_t_mm': PT, 'pawl_beam_depth_mm': round(YO - PY0, 2),
        'pawl_L_min_mm': round(L_min, 2), 'pawl_L_mid_mm': L_MID, 'pawl_ride_deflection_mm': d_ride,
        'pawl_strain_ride_pct': round(100 * eps, 2), 'pawl_stiffness_N_per_mm': round(k, 2),
        'push_on_force_per_pawl_peak_N': round(push, 2), 'push_on_force_clip_peak_N': round(2 * push, 2),
        'release_ear_spread_each_mm': round(P_rel * L_ear ** 3 / (3 * E * I), 2),
        'release_force_per_ear_N': round(P_rel, 2), 'release_root_strain_pct': round(100 * eps_rel, 2),
        'release_overtravel_stop': f'side wall {SW_IN - PB0 - PT:.1f} mm outside the pawl beam',
        'engaged_tooth_depth_mm': round(h_e, 2),
        'holding_limits_per_clip_N': {'tooth_shear_one_pawl': round(tooth, 1), 'base_lip_layer_bending': round(base_lip, 1),
                                      'slider_lip_layer_bending': round(slider_lip, 1), 'strap_root_bending': round(strap_bend, 1)},
        'holding_per_clip_N_est': round(hold, 1), 'holding_per_box_N_est': round(4 * hold, 0),
        'clamp_preload_at_nominal_N': 0., 'clamp_preload_at_+2.5_N': 0.,
        'resolution_mm': P / 2, 'max_play_mm': P / 2, 'mean_play_mm': P / 4,
    }


def rng():
    """Stack range in which the slider is fully engaged and the strap stays below the lip top."""
    lo_stop = Z_TOP - POCKET                                   # strap top hits the pocket roof
    lo_teeth = Z_LO - ZG_A                                     # lowest full engagement of the right pawl
    hi_teeth = Z_HI - (ZG_B + 3 * P)                           # highest full engagement of the left pawl
    return {'min_stack_mm': round(max(lo_stop, lo_teeth), 2), 'max_stack_mm': round(hi_teeth, 2),
            'strap_top_above_face_at_min_mm': round(Z_TOP - S_MIN, 2), 'lip_top_above_face_mm': FRONT_T,
            'strap_top_below_head_at_max_mm': round(S_MAX - HH - Z_TOP, 2)}


def mesh_inter(a, b):
    return float(a.intersection(b).volume)


def main():
    num, r = numbers(), rng()
    assert num['pawl_strain_ride_pct'] <= 100 * EPS_MAX and num['release_root_strain_pct'] <= 100 * EPS_MAX
    assert r['min_stack_mm'] <= S_MIN - .1 and r['max_stack_mm'] >= S_MAX + P / 2, r
    assert Z_TOP < S_MIN + POCKET and POCKET < FRONT_T - .8, 'strap must stay inside the lip'
    shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')
    back = trimesh.load(ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl')
    rep = {'variant': 'ratchet', 'pieces_per_box': {'base': 4, 'slider': 4, 'total': 8},
           'sites_board_xy': [[CX + s * W / 2, y] for s, y in SITES], 'numbers': num, 'range': r,
           'pawl_ride_mm': {}, 'interference_mm3': {}}
    tmp = OUT / '_tmp.stl'
    b_local = base()
    cases = (('nominal', STACK, 0.), ('shell_2.5_proud', S_MAX, 2.5), ('stack_21.6', S_MIN, -.5))
    placed = {}
    for name, S, dz in cases:
        dA, dB = ride(S, ZG_A), ride(S, ZG_B)
        rep['pawl_ride_mm'][name] = [round(dA, 3), round(dB, 3)]
        assert max(dA, dB) <= D - CL + 1e-6
        s_local = slider(dA + .01 * (dA > 0), dB + .01 * (dB > 0)).translate((0, 0, S))
        sh = shell.copy(); sh.apply_translation([0, 0, dz])
        for side, yc in SITES:
            mb = export(place(b_local, side, yc), tmp)
            ms = export(place(s_local, side, yc), tmp)
            if name == 'nominal': placed[(side, yc)] = (mb, ms)
            v = {'shell': mesh_inter(mb, sh) + mesh_inter(ms, sh), 'back': mesh_inter(mb, back) + mesh_inter(ms, back),
                 'base_vs_slider': mesh_inter(mb, ms)}
            rep['interference_mm3'][f'{side:+d}_{yc:g}_{name}'] = {k: round(x, 4) for k, x in v.items()}
            if name != 'nominal': break        # sites are symmetric copies; nominal checks all four
    tmp.unlink()
    for side, f in ((-1, 'placed_x0.stl'), (1, 'placed_x1.stl')):
        trimesh.util.concatenate([m for (s, _), pair in placed.items() if s == side for m in pair]).export(OUT / f)
    # Print orientation and checks.
    pb, ps = to_print(export(b_local, tmp)), to_print(export(slider(), tmp)); tmp.unlink()
    rep['print'] = {'base': print_check(pb), 'slider': print_check(ps)}
    items, x = [], 0.
    for m in (pb, ps):
        for i in range(4):
            c = m.copy(); c.apply_translation([x, i * (m.extents[1] + 5), 0]); items.append(c)
        x += m.extents[0] + 5
    st = trimesh.util.concatenate(items); st.apply_translation([0, 0, -st.bounds[0][2]])
    st.export(OUT / 'ratchet_set_print.stl')
    rep['print']['set'] = {'extents_mm': st.extents.round(1).tolist(), 'grams_est': round(st.volume / 1000 * RHO, 1)}
    SCRATCH.mkdir(parents=True, exist_ok=True)
    g = SCRATCH / 'ratchet_set.gcode'
    slicer = '/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer'
    try:
        subprocess.run([slicer, '--export-gcode', '--load', 'print/profiles/printer_p1s.ini', '--load',
                        'print/profiles/meebo_common.ini', '-o', str(g), str(OUT / 'ratchet_set_print.stl')],
                       cwd=ROOT, check=True, capture_output=True, timeout=600)
        txt = g.read_text(errors='ignore')
        rep['print']['set']['slicer_time'] = re.search(r'estimated printing time \(normal mode\) = (.+)', txt).group(1).strip()
        rep['print']['set']['slicer_grams'] = float(re.search(r'filament used \[g\] = ([\d.]+)', txt).group(1))
    except Exception as e:
        rep['print']['set']['slicer_error'] = str(e)[:300]
    (OUT / 'report.json').write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))
    for k, p in rep['print'].items():
        if k == 'set': continue
        assert p['watertight'] and p['bodies'] == 1, (k, p)
        assert p['steep_overhang_area_mm2'] < .5, (k, p)
        for b in p['bridges']:
            assert b['span_mm'] <= 15 and b['edge_supported_frac'] >= .5, (k, b)
    for k, v in rep['interference_mm3'].items():
        assert max(v.values()) < .05, ('clip hits', k, v)
    assert 'slicer_time' in rep['print']['set'], rep['print']['set']
    print('PASS clips_ratchet')


if __name__ == '__main__':
    main()
