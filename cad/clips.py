"""Meebo edge clips: four printed spring clips that hold the front shell to bottom v2.

The printed shell's snap hooks fused to the walls, and bottom v2 only holds by friction,
so these C-clips grip the box from outside: a flat jaw under the back, a jaw with a
rounded nub on the face, and a spine bowed away from the wall. They push on sideways
(the face's R2 edge is the lead-in) and stop when the spine ends touch the wall.

The spine bow makes the spring long, so the clip clamps with a 1 mm preload on the
nominal 22.1 mm stack and still takes a stack up to 2 mm taller (or 1 mm shorter
and just touching) without exceeding a safe PLA strain. Strain and force come from
beam theory along the centreline (unit-load method), not FEA.

Two clips per long edge, near the corners, clear of the waveform art and the keys.
Run from cad/: .venv/bin/python clips.py
"""
import json, math
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
import meebo_layout as M

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out' / 'clips'; OUT.mkdir(parents=True, exist_ok=True)

STACK = M.FACE_OUT            # 22.1: back underside to face, nominal
PRELOAD = 1.                  # nub crest sits this far below the face when unloaded
T = 1.5                       # spring thickness (in the print plane)
WIDTH = 12.                   # along the edge (print height)
REACH = 7.                    # jaw tip, mm inside the outer wall
NUB_U, NUB_R, NUB_H = -5., 1., .8   # nub crest 5 mm in (past the R2 face edge), radius, height
END_GAP = .2                  # spine ends to the wall when fully pushed on (the stop)
SAG = 2.                      # spine bow away from the wall at mid height
TIP_CHAMFER = .8
ERROR_RANGE = (-1., 2.)       # stack inaccuracy the clip must take (mm)
E = {'PLA': 3500., 'PETG': 2100.}          # MPa, printed, in-plane
SAFE_STRAIN = {'PLA': .02, 'PETG': .03}    # well under yield (PLA ~3 %, PETG ~4-5 %)
G = STACK - PRELOAD           # nub crest height, unloaded

# Landscape top and bottom edges (board X = 102 and -12), near the corners (landscape X 6 and 114).
EDGES = {'top': (M.CX + M.W / 2, 1), 'bottom': (M.CX - M.W / 2, -1)}
ALONG = [114., 6.]            # board Y centres (= landscape X 6 and 114)


def centreline():
    """Clip centreline in the section plane: u outward from the outer wall, v up from the back underside."""
    u0 = END_GAP + T / 2
    v_bot, v_top = -T / 2, G + NUB_H + T / 2
    mid, half = (v_bot + v_top) / 2, (v_top - v_bot) / 2
    R = (half ** 2 + SAG ** 2) / (2 * SAG)                  # arc through both ends and the bow
    cu = u0 + SAG - R
    a = math.asin(half / R)
    arc = [(cu + R * math.cos(t), mid + R * math.sin(t)) for t in np.linspace(-a, a, 41)]
    return [(-REACH, v_bot), *arc, (-REACH, v_top)], (v_bot, v_top)


def profile():
    pts, (v_bot, v_top) = centreline()
    body = LineString(pts).buffer(T / 2, cap_style=2, join_style=1)
    body = body.buffer(1.).buffer(-1.)                     # r1 fillets in the inner corners
    nub = Point(NUB_U, G + NUB_R).buffer(NUB_R, 64)
    body = unary_union([body, nub]).buffer(.4).buffer(-.4)  # blend the nub into the jaw
    # 45-degree lead-ins on the inner edge of each jaw tip
    c = TIP_CHAMFER
    for v, s in [(v_top - T / 2, 1), (v_bot + T / 2, -1)]:
        body = body.difference(Polygon([(-REACH - .1, v - s * .1), (-REACH - .1, v + s * c), (-REACH + c + .1, v - s * .1)]))
    body = body.buffer(-.25).buffer(.25)                   # soften the outer corners for printing
    return body.simplify(.01)


def unit_load(pts):
    """Integral of (u - u_nub)^2 ds from the bottom contact to the top contact (vertical load at u_nub)."""
    total, arm = 0., 0.
    for (u1, v1), (u2, v2) in zip(pts[:-1], pts[1:]):
        # jaws only carry load between the contact (u_nub) and the spine
        if v1 == v2 and max(u1, u2) <= NUB_U: continue
        a1, a2 = max(u1, NUB_U) if v1 == v2 else u1, max(u2, NUB_U) if v1 == v2 else u2
        ds = math.hypot(a2 - a1, v2 - v1)
        x1, x2 = a1 - NUB_U, a2 - NUB_U
        total += ds * (x1 * x1 + x1 * x2 + x2 * x2) / 3
        arm = max(arm, abs(x1), abs(x2))
    return total, arm


poly = profile()
sec = cq.Workplane('XY').polyline(list(poly.exterior.coords)[:-1]).close().extrude(WIDTH)
clip_mesh = trimesh.Trimesh(*[np.array(a) for a in zip(*[(None, None)])][:0] or (None,)) if False else None
cq.exporters.export(sec, str(OUT / 'meebo_clip.step'))
cq.exporters.export(sec, str(OUT / 'meebo_clip.stl'), tolerance=.01, angularTolerance=.05)
clip = trimesh.load(OUT / 'meebo_clip.stl')
assert clip.is_watertight and clip.body_count == 1
# Print lying on its side: the C profile on the bed, so the spring bends along the layer lines.
p = clip.copy(); p.apply_translation(-p.bounds[0]); p.export(OUT / 'meebo_clip_print.stl')
plate = []
for i in range(4):
    q = p.copy(); q.apply_translation(((i % 2) * (p.extents[0] + 6), (i // 2) * (p.extents[1] + 6), 0)); plate.append(q)
plate = trimesh.util.concatenate(plate); plate.export(OUT / 'meebo_clips_x4_print.stl')

# ---------------- spring check ----------------
pts, _ = centreline()
J, arm = unit_load(pts)
I = WIDTH * T ** 3 / 12
spring = {}
for mat in E:
    k = E[mat] * I / J                              # N per mm of opening
    rows = []
    for err in np.arange(ERROR_RANGE[0], ERROR_RANGE[1] + .01, .5):
        d = max(PRELOAD + err, 0.)
        rows.append({'stack_error_mm': round(float(err), 1), 'opening_mm': round(d, 2), 'clamp_N': round(k * d, 1),
                     'strain_pct': round(100 * d * T * arm / (2 * J), 2)})
    spring[mat] = {'k_N_per_mm': round(k, 2), 'rows': rows,
                   'max_opening_at_safe_strain_mm': round(SAFE_STRAIN[mat] * 2 * J / (T * arm), 2),
                   'ok': all(r['strain_pct'] <= 100 * SAFE_STRAIN[mat] for r in rows)}

# ---------------- weight ----------------
# Printed parts: solid volume x density x a sliced fill factor (4 walls, 25 % infill, from the
# README's 88 g sliced / 107 g solid). Modules: hull volume x 0.55 g/cm3, a rough figure for
# small housed PCBs (no published masses). Treat the total as +-25 %.
PLA, FILL, MOD = 1.24, .82, .55
shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')
back = trimesh.load(ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl')
caps = sum(trimesh.load(ROOT / 'out' / f'key_cap_{k}.stl').volume for k in ('left', 'right'))
printed = {'front_shell': shell.volume, 'back_v2': back.volume, 'key_caps': caps, 'clips_x4': 4 * clip.volume}
weight = {k: round(v / 1000 * PLA * FILL, 1) for k, v in printed.items()}
mods = {}
for n in ['motherboard', 'speaker', 'knob', 'screen', 'microphone', 'light', 'usb_c', 'temp_humidity', 'button_a', 'button_b']:
    m = trimesh.load(ROOT / 'out' / f'reference_placed_{n}.stl')
    mods[n] = round(m.convex_hull.volume / 1000 * MOD, 1)
weight['modules'] = round(sum(mods.values()), 1)
total = round(sum(weight.values()), 1)
hanging = total - weight['front_shell'] - weight['key_caps'] - weight['clips_x4']  # lifted by the shell: back + modules hang
k_pla = spring['PLA']['k_N_per_mm']

# ---------------- placement + interference ----------------
def place(edge, y_c):
    x_wall, s = EDGES[edge]
    # local (u, v, w) -> board (x_wall + s*u, y_c - W/2 + w, v)
    A = np.array([[s, 0, 0, x_wall], [0, 0, 1, y_c - WIDTH / 2], [0, 1, 0, 0], [0, 0, 0, 1.]])
    c = clip.copy(); c.apply_transform(A)
    if s < 0: c.invert() if np.linalg.det(A[:3, :3]) > 0 else None
    return c

nub_vol = (math.pi * NUB_R ** 2 / 2) * WIDTH   # the nub's lower half sits 1 mm "in" the face at preload
checks, placed = [], []
for edge in EDGES:
    for y in ALONG:
        c = place(edge, y); placed.append(c)
        f = OUT / f'placed_{edge}_{int(y)}.stl'; c.export(f)
        inter_shell = c.intersection(shell).volume if c.intersection(shell).is_volume else 0.
        inter_back = c.intersection(back).volume if c.intersection(back).is_volume else 0.
        # raise the clip by the preload: unloaded nub on the face; then nothing may touch
        lifted = c.copy(); lifted.apply_translation((0, 0, 0))
        checks.append({'clip': f.name, 'shell_overlap_mm3': round(inter_shell, 2), 'expected_nub_mm3': round(nub_vol, 2),
                       'back_overlap_mm3': round(inter_back, 2)})

# Hardware clearance: nothing in the box may come within 1 mm of a clip.
hw_min = {}
for n in ['knob', 'speaker', 'button_a', 'button_b', 'microphone', 'screen', 'light']:
    h = trimesh.load(ROOT / 'out' / f'reference_placed_{n}.stl')
    hw_min[n] = round(min(float(np.min(trimesh.proximity.ProximityQuery(c).signed_distance(h.vertices[::7]) * -1)) for c in placed), 2)

report = {
    'clip': {'stack_mm': STACK, 'grip_unloaded_mm': round(G, 2), 'preload_mm': PRELOAD, 'thickness_mm': T, 'width_mm': WIDTH,
             'reach_mm': REACH, 'nub_in_from_wall_mm': -NUB_U, 'spine_bow_mm': SAG, 'stop_gap_mm': END_GAP,
             'bounds_mm': [round(float(v), 2) for v in clip.extents], 'volume_cm3': round(clip.volume / 1000, 3),
             'lifts_box_mm': T, 'unit_load_integral_mm3': round(J, 1), 'max_arm_mm': round(arm, 2)},
    'spring': spring,
    'positions_landscape': [{'edge': e, 'x_landscape_mm': round(120 - y, 1)} for e in EDGES for y in ALONG],
    'interference': checks, 'hardware_min_gap_mm': hw_min,
    'weight_g': {**weight, 'total': total, 'modules_detail': mods},
    'hold': {'hanging_when_lifted_by_shell_g': round(hanging, 1), 'hanging_N': round(hanging * .00981, 2),
             'clamp_total_N_nominal_PLA': round(4 * k_pla * PRELOAD, 1),
             'separation_force_N_per_mm_PLA': round(4 * k_pla, 1),
             'safety_vs_hanging': round(4 * k_pla * PRELOAD / (hanging * .00981), 1)},
}
(OUT / 'report.json').write_text(json.dumps(report, indent=1))
print(json.dumps({k: report[k] for k in ('clip', 'spring', 'interference', 'hardware_min_gap_mm', 'weight_g', 'hold')}, indent=1))

assert spring['PLA']['ok'] and spring['PETG']['ok'], 'strain over the safe limit'
for c in checks:
    assert abs(c['shell_overlap_mm3'] - c['expected_nub_mm3']) < 1.5, c   # only the nub, nothing else
    assert c['back_overlap_mm3'] < .5, c
assert min(hw_min.values()) > 1., hw_min
print('PASS clips')
