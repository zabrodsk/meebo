"""Meebo knob (rotary encoder + push + LED ring, ports 13-14, centred board (60, 20)).

Board frame (meebo_layout). Measured from reference/stl/knob.stl as placed by
meebo_layout.place('knob'): housing 40 x 40 (X40.2-79.75, Y-0.3-39.75), housing top
Z18.46, shaft Z18.46-19.6, cap to Z37.99 (r <= 10.64 about (60, 20)), LED ring
light guide r <= 14.5 inside the housing (Z13-18.46), underside Z8.46-8.62 over the
motherboard overhang (X > 60), a low nub (Z8.13) at Y19-21 near X39.
A taller housing (KNOB_BODY_TOP_Z > 18.46) is modelled by extruding the housing top
footprint up and lifting shaft, cap and LED ring with it.

Spring roof bridge: does NOT fit (18.46 + 0.4 + 0.3 + 0.8 + 0.15 = 20.11 > FACE_IN 19.9).
Retention = face capture (round) / skirt (square, tall housing) + a +X stop rib.
"""
from functools import lru_cache
import math
import numpy as np
import cadquery as cq
import meebo_layout as L

KNOB_MODE = 'round'          # 'round' d33 through-hole | 'square' 41.2 r1 opening + skirt
KNOB_BODY_TOP_Z = 18.46      # measured housing top; set to the real part (tall: 28.66)
PUSH_TRAVEL = .5
LATERAL_BODY_CLEAR = .5
CAP_CLEAR = 1.
MEASURED_TOP = 18.46         # split plane of the reference mesh (housing / moving shaft+cap)
KX, KY = L.KNOB_C
ROUND_R = 16.5
SQ, SQ_R, SKIRT_T = 41.2, 1., 1.2   # r1, not the speaker's r3: housing corners are square (r3 leaves 0.12)
STOP_GAP, STOP_T, STOP_Z, STOP_Y = .6, 1.2, 16.5, (4., 36.)   # +X stop rib hanging from the face
PAD_GAP, RIB_T, RIB_X = .3, 1.6, (61., 75.)                    # back support boss
RIB_Y = (8., 16., 24., 32.)  # 2 mm strip centres; clear of the Y19-21 nub's removal path
TIE_T, TIE_TOP = 1.2, 5.     # low Y ties brace the X ribs; stay under the Z8.13 nub
STRIP = 2.
BANDS = (16., 17., 17.5, 18.)   # fine Z bands near the top: the mesh lip at Y-0.23 sits at Z16.5-18


def _wp(s): return cq.Workplane('XY').newObject([s])
def _box(lo, hi): return cq.Solid.makeBox(*(np.asarray(hi) - lo), pnt=cq.Vector(*lo))
def _vol(a, b): return round(sum(s.Volume() for s in a.intersect(b).solids().vals()), 6)
def _dist(a, b): return round(a.val().distance(b.val()), 4)
def _fuse(ss): return _wp(ss[0].fuse(*ss[1:]).clean() if len(ss) > 1 else ss[0])


def _clip(m, lo, hi, ax):
    n = np.eye(3)[ax]; o = np.zeros(3); o[ax] = lo
    m = m.slice_plane(o, n)
    if m is None or not len(m.faces): return None
    o[ax] = hi; m = m.slice_plane(o, -n)
    return m if m is not None and len(m.faces) else None


@lru_cache(None)
def _ref():
    """Housing cells (Y strip x Z band bounding boxes, bound every triangle), strip floors,
    cap radial profile, LED radius. All from the reference mesh."""
    k = L.place('knob'); z0 = float(k.bounds[0, 2])
    cells, floors = [], {}
    low = _clip(k, z0 - 1, MEASURED_TOP + 1e-6, 2)
    for y in np.arange(-1., 41., STRIP):
        s = _clip(low, y, y + STRIP, 1)
        if s is None: continue
        floors[y + STRIP / 2] = float(s.bounds[0, 2])
        for a, b in zip((z0 - 1, *BANDS), (*BANDS, MEASURED_TOP + 1e-6)):
            c = _clip(s, a, b, 2)
            if c is not None: cells.append(c.bounds.copy())
    high = _clip(k, MEASURED_TOP + .01, 99, 2); zt = float(high.bounds[1, 2]); prof = []  # +.01: skip the housing top face
    for a in np.arange(MEASURED_TOP, zt, .5):
        c = _clip(high, max(a, MEASURED_TOP + .01), min(a + .5, zt + 1e-6), 2)
        if c is not None: prof.append((a, min(a + .5, zt), float(np.hypot(*(c.vertices[:, :2] - (KX, KY)).T).max())))
    v = k.vertices; r = np.hypot(v[:, 0] - KX, v[:, 1] - KY)
    led_r = float(r[(v[:, 2] > 12.5) & (v[:, 2] < MEASURED_TOP + .1) & (r < 15.5)].max())
    return cells, floors, prof, led_r, float(k.bounds[1, 0])


def envelopes(top=None):
    """Knob envelopes for a housing top Z: body (fixed), cap (shaft+cap revolved 360 deg),
    led (ring), light (column above the ring that must stay open)."""
    top = KNOB_BODY_TOP_Z if top is None else top; dz = top - MEASURED_TOP
    cells, _, prof, led_r, _ = _ref()
    boxes = [_box(lo, hi) for lo, hi in cells]
    if dz > 0:  # tall housing: extrude the top-band footprint of every strip
        boxes += [_box((lo[0], lo[1], hi[2] - 1e-3), (hi[0], hi[1], top)) for lo, hi in cells if hi[2] > MEASURED_TOP - 1e-3]
    pts = [(0, prof[0][0])]
    for a, b, r in prof: pts += [(r, a), (r, b)]
    pts.append((0, prof[-1][1]))
    cap = cq.Workplane('XZ').polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0)).translate((KX, KY, dz))
    led = L.cyl(KX, KY, 13., led_r, top - 13.)
    light = L.cyl(KX, KY, top, led_r, L.FACE_OUT + 1 - top)
    return {'body': _fuse(boxes), 'cap': cap, 'led': led, 'light': light,
            'cap_r': max(p[2] for p in prof), 'cap_top': prof[-1][1] + dz, 'led_r': led_r}


def cut_knob(shell, mode=None):
    """Face opening (+ skirt for 'square') and the +X stop rib. Call after the face exists,
    before front art."""
    mode = mode or KNOB_MODE
    if mode == 'round':
        shell = shell.cut(L.cyl(KX, KY, L.FACE_IN - 1, ROUND_R, 6))
    else:
        skirt = L.rrect(KX, KY, SQ + 2 * SKIRT_T, SQ + 2 * SKIRT_T, SQ_R + SKIRT_T, L.SKIRT_Z, L.FACE_IN - L.SKIRT_Z + .1)
        shell = shell.union(skirt).cut(L.rrect(KX, KY, SQ, SQ, SQ_R, L.SKIRT_Z - 1, 10))
    x = _ref()[4] + STOP_GAP; e = KX + SQ / 2
    shell = shell.union(L.box(x, STOP_Y[0], STOP_Z, STOP_T, STOP_Y[1] - STOP_Y[0], L.FACE_IN - STOP_Z + .1))
    if mode != 'round' and x < e:  # rib lip inside the open square: steep chamfer, prints face-down unsupported
        z = L.FACE_IN + .1
        shell = shell.cut(cq.Workplane('XZ', origin=(0, STOP_Y[1] + .1, 0)).polyline(
            [(x - .01, z - (e - x) - .01), (x - .01, z + .1), (e, z + .1), (e, z)]).close().extrude(STOP_Y[1] - STOP_Y[0] + .2))
    return shell


def _pad():
    """Ribbed boss: four 1.6 mm X rails under the motherboard overhang plus two low Y ties.
    Each rail top sits PAD_GAP under the lowest point of the whole module in its 2 mm Y
    strip, so the module slides off +X over them."""
    _, floors, *_ = _ref(); z0 = L.BACK - .5; ribs = []
    for y in RIB_Y:
        ribs.append(_box((RIB_X[0], y - RIB_T / 2, z0), (RIB_X[1], y + RIB_T / 2, floors[y] - PAD_GAP)))
    for x in (RIB_X[0], RIB_X[1] - TIE_T):
        ribs.append(_box((x, RIB_Y[0], z0), (x + TIE_T, RIB_Y[-1], TIE_TOP)))
    return _fuse(ribs)


def support_knob(back):
    """Back plate + support boss under the knob (skin must stay solid at X40-80, Y-2-42)."""
    return back.union(_pad())


def knob_coupon(mode=None):
    """Printable test pieces: face corner with the exact opening/skirt/stop, and back piece
    with the boss. Both one solid, flat, support-free."""
    shell, back = L.bare_case()
    s = cut_knob(shell, mode).intersect(L.box(37, -3, STOP_Z - 1, 46, 46, L.FACE_OUT - STOP_Z + 2))
    b = support_knob(back).intersect(L.box(58, 5, -1, 20, 30, 20))
    return {'knob_coupon_face': s, 'knob_coupon_back': b}


def check_knob(shell, back, mode=None):
    mode = mode or KNOB_MODE; top = KNOB_BODY_TOP_Z
    e = envelopes(top); body, cap, led, light = e['body'], e['cap'], e['led'], e['light']
    _, floors, prof, led_r, xmax = _ref(); P = {'shell': shell, 'back': back}
    r = {'mode': mode, 'body_top_z': top, 'cap_r_max': round(e['cap_r'], 3), 'cap_top_z': round(e['cap_top'], 3),
         'led_r': round(led_r, 3), 'cap_profile': [[round(a, 2), round(b, 2), round(q, 3)] for a, b, q in prof]}
    r['roof_bridge'] = {'needed_face_in': round(MEASURED_TOP + .4 + .3 + .8 + .15, 2), 'face_in': L.FACE_IN,
                        'fits': MEASURED_TOP + 1.65 <= L.FACE_IN, 'used': False}
    r['rest'] = {n: {'body_mm3': _vol(body, p), 'cap_mm3': _vol(cap, p), 'led_mm3': _vol(led, p),
                     'body_clear': _dist(body, p), 'cap_clear': _dist(cap, p), 'led_clear': _dist(led, p)} for n, p in P.items()}
    r['rest']['light_path_obstruction_mm3'] = _vol(light, shell)
    open_half = ROUND_R if mode == 'round' else SQ / 2
    r['rest']['radial_cap_gap'] = round(open_half - e['cap_r'], 3)
    r['rest']['radial_led_gap'] = round(open_half - led_r, 3)
    r['rest']['vertical_led_to_face'] = round(L.FACE_IN - top, 3)
    moved = cap.translate((0, 0, -PUSH_TRAVEL))   # revolved cap = rotation sweep; push it too
    r['push'] = {n: {'mm3': _vol(moved, p), 'clear': _dist(moved, p)} for n, p in P.items()}
    r['rotation_sweep'] = {n: {'mm3': _vol(cap, p), 'clear': _dist(cap, p)} for n, p in P.items()}
    sw = [_box((lo[0], lo[1], lo[2]), (hi[0] + 45, hi[1], hi[2])) for lo, hi in _ref()[0]]
    cb = cap.val().BoundingBox()
    sw.append(_box((cb.xmin, cb.ymin, cb.zmin), (cb.xmax + 45, cb.ymax, cb.zmax)))
    if top > MEASURED_TOP:
        bb = body.val().BoundingBox(); sw.append(_box((bb.xmin, bb.ymin, MEASURED_TOP - 1), (bb.xmax + 45, bb.ymax, top)))
    sweep = _fuse(sw)
    r['removal'] = {'direction': [45, 0, 0], 'back_mm3': _vol(sweep, back), 'back_clear': _dist(sweep, back)}
    gap = round(shell.cut(L.box(0, -30, 0, xmax, 190, 40)).val().distance(body.val()), 4)  # body to stop, +X side
    r['capture'] = {'stop_gap': gap, 'at_gap_minus_0.05_mm3': _vol(body.translate((gap - .05, 0, 0)), shell),
                    'at_plus_1_mm3': _vol(body.translate((1, 0, 0)), shell)}
    under = {y: floors[y] for y in RIB_Y}
    r['pad'] = {'volume_mm3_above_skin': round(_pad().intersect(L.box(0, -10, L.BACK, 120, 60, 20)).val().Volume(), 1), 'back_z': L.BACK,
                'rib_tops': {y: round(f - PAD_GAP, 3) for y, f in under.items()},
                'gap_to_sweep_floor': PAD_GAP,
                'gap_to_underside_above': {y: round(_local_underside(y) - (f - PAD_GAP), 3) for y, f in under.items()}}
    assert all(v[k] == 0 for v in r['rest'].values() if isinstance(v, dict) for k in v if k.endswith('mm3')), r['rest']
    assert r['rest']['light_path_obstruction_mm3'] == 0, r['rest']
    assert r['rest']['shell']['body_clear'] >= LATERAL_BODY_CLEAR, r['rest']
    assert r['rest']['back']['body_clear'] >= .2, r['rest']   # vertical pad gap, by design
    assert all(r['rest'][n][k] >= CAP_CLEAR for n in P for k in ('cap_clear', 'led_clear')), r['rest']
    assert all(v['mm3'] == 0 and v['clear'] >= CAP_CLEAR for v in r['push'].values()), r['push']
    assert all(v['mm3'] == 0 and v['clear'] >= CAP_CLEAR for v in r['rotation_sweep'].values()), r['rotation_sweep']
    assert r['removal']['back_mm3'] == 0, r['removal']
    assert gap <= 1 and r['capture']['at_gap_minus_0.05_mm3'] == 0 and r['capture']['at_plus_1_mm3'] > 0, r['capture']
    return r


def _local_underside(y):
    """Module underside directly over the boss rib at Y (X within RIB_X)."""
    k = L.place('knob'); s = _clip(_clip(k, y - RIB_T / 2, y + RIB_T / 2, 1), *RIB_X, 0)
    return float(s.bounds[0, 2])
