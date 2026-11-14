"""Meebo bottom v2: a minimal back plate for the already-printed front shell.

The printed shell fits the board but would not clip shut: the old back held the
board and knob up on tall pads, fences and ribs, and the shell's own board springs
(S1, S2, now pulled off) pressed down with zero gap. Its corner snap hooks also
printed fused to the walls, so they cannot flex. This back therefore:

- keeps the 2 mm outer band, same outline, so the shell rim still lands at Z2;
- has no snap ledges: a low lip slides just inside the shell walls and four small
  crush bumps hold it by friction (Meebo lies face up, so gravity does the rest);
- supports the stack on six low posts DROP below the lowest module or board
  underside above them, with optional printed shims to take up the play.

Nothing else rises from the plate, and nothing locates the board sideways: the
shell already does that. Run from cad/: .venv/bin/python bottom_v2.py [DROP]
"""
import json, sys
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from meebo_layout import box, cyl, rrect, W, H, CX, CY, RADIUS, BACK

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out' / 'bottom_v2'; OUT.mkdir(parents=True, exist_ok=True)

DROP = float(sys.argv[1]) if len(sys.argv) > 1 else .5    # gap under the stack, mm
SNAP_Y = [-5.5, 125.]                 # from build.py; the lip skips the hook pockets
SIDE_WALL = 2.                        # shell side wall, from meebo_layout
LIP_GAP, LIP_T, LIP_TOP = .25, 1.2, 5.  # lip clearance to the wall, thickness, top Z
BUMP = .35                            # crush bump reach past the lip face (0.10 mm grip)
POST_R, POST_HOLE_R = 5., 3.2         # hollow posts; shims peg into the hole
POSTS = [(10, 100), (10, 20), (30, 60), (50, 100), (55, 20), (72, 20)]
SHIMS = [.5, 1., 1.5]

hw = {n: trimesh.load(ROOT / 'out' / f'reference_placed_{n}.stl') for n in
      ['motherboard', 'knob', 'speaker', 'button_a', 'button_b', 'screen', 'microphone',
       'light', 'usb_c', 'temp_humidity']}
shell = trimesh.load(ROOT / 'out' / 'front_shell.stl')


def floor_under(x, y, r):
    """Lowest hardware point over a post footprint (rays straight up)."""
    g = np.linspace(-r, r, 25)
    pts = [(x + a, y + b) for a in g for b in g if a * a + b * b <= r * r]
    z = []
    for m in hw.values():
        o = np.array([[px, py, 0.] for px, py in pts])
        loc, _, _ = m.ray.intersects_location(o, np.tile([0, 0, 1.], (len(o), 1)))
        if len(loc): z.append(loc[:, 2].min())
    return min(z)


SKIN = 1.2                            # interior skin; the outer band stays BACK thick
BAND = 6.                             # width of the full-height band the shell rim sits on
back = rrect(CX, CY, W, H, RADIUS, 0, BACK).faces('<Z').edges().chamfer(.4)
back = back.cut(rrect(CX, CY, W - 2 * BAND, H - 2 * BAND, RADIUS - BAND, SKIN, BACK))

posts = []
for x, y in POSTS:
    top = floor_under(x, y, POST_R + .5) - DROP   # +0.5 mm footprint margin
    p = cyl(x, y, SKIN - .01, POST_R, top - SKIN + .01).cut(cyl(x, y, SKIN + .6, POST_HOLE_R, top))
    back = back.union(p)
    posts.append({'x': x, 'y': y, 'top_z': round(top, 3), 'height_above_skin': round(top - BACK, 3)})

# Replacement stops for shell features the user pulled off (T5 USB-C, T6 light).
# They stand beside each module's unplug face, outside its footprint, and stay
# clear of the USB plug path (X23.5-36.5, Z10.6-18.1).
lb, ub = hw['light'].bounds, hw['usb_c'].bounds
STOPS = [('light', box(22., lb[1][1] + .4, SKIN - .01, 16., 1.2, 15. - SKIN)),
         ('usb_c', box(20.5, ub[0][1] - 1.6, SKIN - .01, 2., 1.2, 16. - SKIN)),
         ('usb_c', box(37.5, ub[0][1] - 1.6, SKIN - .01, 2., 1.2, 16. - SKIN))]
for _, st in STOPS: back = back.union(st)

# Friction lip just inside the shell walls, Z BACK..LIP_TOP, with a 45-degree
# lead-in. It skips the four fused hook pockets (shell X -10.8..-5.8, Y y-1..y+21).
iw, ih, ir = W - 2 * SIDE_WALL - 2 * LIP_GAP, H - 2 * SIDE_WALL - 2 * LIP_GAP, RADIUS - SIDE_WALL - LIP_GAP
lip = rrect(CX, CY, iw, ih, ir, BACK - .01, LIP_TOP - BACK + .01).cut(
      rrect(CX, CY, iw - 2 * LIP_T, ih - 2 * LIP_T, ir - LIP_T, BACK - 1, LIP_TOP))
for y in SNAP_Y:
    y0, y1 = (y - 2., y + 22.) if y < 100 else (y - 18., y + 6.)
    for x in (-13., CX + (CX + 13.) - 8.):
        lip = lip.cut(box(x, y0, 0, 8., y1 - y0, 20))
# Crush bumps: two on each long side, one on each short side, outside the gaps.
bx = CX - iw / 2; by = CY - ih / 2
for x, y in [(bx, 40.), (bx, 80.), (bx + iw, 40.), (bx + iw, 80.), (CX - 25., by), (CX + 25., by + ih)]:
    lip = lip.union(cyl(x, y, BACK, BUMP + .25, LIP_TOP - BACK - .6))
lip = lip.intersect(rrect(CX, CY, iw + 2 * BUMP, ih + 2 * BUMP, ir + BUMP, BACK - .01, 10))
back = back.union(lip)

assert len(back.solids().vals()) == 1, 'bottom is not one solid'
cq.exporters.export(back, str(OUT / 'back_plate_v2.stl'), tolerance=.03, angularTolerance=.1)
cq.exporters.export(back, str(OUT / 'back_plate_v2.step'))
m = trimesh.load(OUT / 'back_plate_v2.stl')
m.apply_translation(-m.bounds[0]); m.export(OUT / 'back_plate_v2_print.stl')

# Shims: disc plus a peg that drops into a post's hole.
shim_files = []
for t in SHIMS:
    # Print disc-down, peg up (no overhang); flip it over to drop the peg into a post.
    s = cyl(0, 0, 0, POST_R, t).union(cyl(0, 0, t - .01, POST_HOLE_R - .25, 1.21))
    f = OUT / f'shim_{str(t).replace(".", "p")}mm.stl'
    cq.exporters.export(s, str(f), tolerance=.03, angularTolerance=.1)
    sm = trimesh.load(f); sm.apply_translation(-sm.bounds[0]); sm.export(f); shim_files.append(f.name)

# Checks: printed shell and hardware must not touch the new back, at the nominal
# stack height and with the stack lowered onto the posts.
b = trimesh.load(OUT / 'back_plate_v2.stl')
def overlap(a, c):
    # Reference module meshes are open, so count their vertices plus 60k surface samples inside
    # the watertight back instead of a boolean volume.
    if not a.is_watertight:
        v = np.vstack([a.vertices, trimesh.sample.sample_surface(a, 60000, seed=1)[0]])
        return int(c.contains(v).sum())
    return round(float(a.intersection(c).volume), 4)
report = {'drop_mm': DROP, 'posts': posts,
          'lip': {'top_z': LIP_TOP, 'gap_to_wall_mm': LIP_GAP, 'thickness_mm': LIP_T, 'bump_grip_mm': round(BUMP - LIP_GAP, 2)},
          'replacement_stops': [{'module': n, 'bbox': [round(v, 2) for v in st.val().BoundingBox().__dict__.values() if isinstance(v, float)][:6]} for n, st in STOPS],
          'shell_overlap_mm3': overlap(shell, b), 'hardware_overlap_mm3': {}, 'lowered_overlap_mm3': {},
          'tallest_feature_z': round(float(b.bounds[1][2]), 3), 'volume_cm3': round(b.volume / 1000, 2),
          'shims': shim_files}
for n, h in hw.items():
    report['hardware_overlap_mm3'][n] = overlap(h, b)
    low = h.copy(); low.apply_translation([0, 0, -DROP + .02])
    report['lowered_overlap_mm3'][n] = overlap(low, b)
(OUT / 'report.json').write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1))
bad = [v for d in ('hardware_overlap_mm3', 'lowered_overlap_mm3') for v in report[d].values() if v]
# Only the six crush bumps may touch the shell: 6 x ~0.1 mm x ~2.4 mm x ~1 mm.
assert report['shell_overlap_mm3'] < 2. and not bad, 'interference'
print('PASS bottom v2')
