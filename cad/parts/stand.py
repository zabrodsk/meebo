"""Meebo desk feet: two identical clip-on feet over the landscape-bottom long edge
(board X -12 side wall), in the FEET_Y bands. Board frame (meebo_layout).

Profile in board XZ, extruded along Y over the band less 0.2 per side (7.6 wide), so
each foot is a prism and prints on its broad side with every wall vertical.

  cradle  spine under the X-12 wall + back rail under the back plate, 0.1 clear of the
          case on every face (no preload; PLA creeps). 1.8 webs throughout.
  truss   table chord, rear outrigger (strut + post) and two posts under the spine.
  clip    1.6 front leaf over the face, rooted on the toe; hook 0.5 deep in a 0.6 face
          recess, vertical lock face, 45 deg entry ramp. Lift the tip 0.8, slide off -X.
  tilt    18 deg: the face looks 18 deg up, the sight line of a seated reader 1-1.5 m away
          (eyes ~0.4 above the table), so the 160 x 80 display and lit keys are read near
          their axis. It moves the centre 2.4 mm back (vs 15 deg), taken by the outrigger.

Table frame in the board XZ plane: h toward the room, v up.
"""
import math
import numpy as np
import cadquery as cq
import trimesh
from shapely.geometry import Polygon, LineString, Point, box as sbox
from shapely.affinity import rotate, translate
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
import meebo_layout as L

STAND_ANGLE = 18.
S, C = math.sin(math.radians(STAND_ANGLE)), math.cos(math.radians(STAND_ANGLE))
T, LEAF_T, GAP, SLOT, SIDE = 1.8, 1.6, .1, .8, .2   # web, leaf, case clearance, slot under the leaf, band inset
X0, FACE = L.FOOT_FACE_X[0], L.FACE_OUT
RECESS = (-6.2, -4.0, .6)                            # face recess x0, x1, depth (inside FOOT_FACE_X)
LOCK_X, HOOK_Z, HOOK_W = RECESS[0] + .15, FACE - .5, .8   # vertical lock face, hook floor (0.1 off the recess floor)
TIP_X = L.FOOT_FACE_X[1] - .1                        # leaf tip, -3.7
LEAF_Z = FACE + GAP
RELEASE = .8                                         # hook lift to clear (0.3 over the 0.5 hook)
X_B, H_REAR = 0., -28.                               # back rail end; outrigger tip (table h)
SLIDE = 40.

def hv(x, z): return -S * x + C * z, C * x + S * z
def xz(h, v): return C * v - S * h, S * v + C * h

A = (X0 - GAP - T, -GAP - T)                         # outer cradle corner, sits on the chord
V0 = hv(*A)[1] - T                                   # table plane (board v)
X_ROOT = (hv(*A)[1] - S * (LEAF_Z - SLOT)) / C       # slot floor meets the chord top: leaf root
LEAF_L = LOCK_X - X_ROOT

def tpoly(pts): return Polygon([xz(h, V0 + v) for h, v in pts])
def bar(*pts): return unary_union([LineString(pts).buffer(T / 2, cap_style=2, join_style=2), *[Point(p).buffer(T / 2) for p in pts]])
def close(p, r): return p.buffer(r, quad_segs=6).buffer(-r, quad_segs=6)
def opn(p, r): return p.buffer(-r, quad_segs=6).buffer(r, quad_segs=6)

def _profile():
 cx = X0 - GAP - T / 2
 Cn, Mn, Bn = (cx, LEAF_Z - SLOT - T / 2), (cx, 10.), (X_B - T / 2, -GAP - T / 2)
 Tn = xz(H_REAR + T / 2, V0 + T / 2)
 down = lambda p: xz(hv(*p)[0], V0 + T / 2)
 mid = ((Bn[0] + Tn[0]) / 2, (Bn[1] + Tn[1]) / 2)
 h_front = hv(X_ROOT, LEAF_Z + LEAF_T)[0] + .5
 body = unary_union([
  sbox(A[0], A[1], X0 - GAP, LEAF_Z - SLOT),                 # spine
  sbox(A[0], A[1], X_B, -GAP),                               # back rail
  tpoly([(H_REAR, 0), (h_front, 0), (h_front, T), (H_REAR, T)]),   # chord on the table
  bar(Bn, Tn), bar(mid, down(mid)),                          # outrigger strut + post
  bar(Cn, down(Cn)), bar(Mn, down(Mn)),                      # posts under the spine
  sbox(X_ROOT - 3, LEAF_Z - SLOT, X_ROOT, LEAF_Z + LEAF_T)])  # leaf root block
 body = opn(close(body, 1.), .5).intersection(sbox(-200, -200, 200, LEAF_Z + LEAF_T))
 body = body.difference(sbox(X0 - GAP, -GAP, 200, LEAF_Z))   # case + 0.1
 body = body.difference(unary_union([sbox(X_ROOT, LEAF_Z - SLOT, 200, 200), Point(X_ROOT, LEAF_Z - SLOT / 2).buffer(SLOT / 2)]))
 leaf = Polygon([(X_ROOT - 3, LEAF_Z), (TIP_X - .8, LEAF_Z), (TIP_X, LEAF_Z + .8), (TIP_X, LEAF_Z + LEAF_T), (X_ROOT - 3, LEAF_Z + LEAF_T)])
 hook = Polygon([(LOCK_X, LEAF_Z + .01), (LOCK_X, HOOK_Z), (LOCK_X + HOOK_W, HOOK_Z), (LOCK_X + HOOK_W + LEAF_Z - HOOK_Z, LEAF_Z + .01)])
 table = tpoly([(-300, 0), (300, 0), (300, 300), (-300, 300)])
 prof = unary_union([body, leaf, hook]).intersection(table).simplify(.003)
 assert prof.geom_type == 'Polygon', prof.geom_type
 return orient(prof, -1), hook

PROFILE, HOOK = _profile()
FREE = sbox(X_ROOT, LEAF_Z - SLOT + .05, 200, 200)            # leaf + hook, free of the root
PHI = math.degrees(math.atan(RELEASE / LEAF_L))
PIVOT = (X_ROOT, LEAF_Z + LEAF_T / 2)
def lifted(deg=PHI): return orient(unary_union([PROFILE.difference(FREE), rotate(PROFILE.intersection(FREE), deg, PIVOT)]).buffer(0), -1)

def prism(p, y0, y1):
 """Shapely polygon in board XZ -> solid over board Y y0..y1."""
 p = orient(p, -1)
 wire = lambda r: cq.Wire.makePolygon([cq.Vector(x, y0, z) for x, z in list(r.coords)[:-1]], close=True)
 s = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire(p.exterior), [wire(i) for i in p.interiors]), cq.Vector(0, y1 - y0, 0))
 return cq.Workplane('XY').newObject([s])

BANDS = {'desk_stand_left': L.FEET_Y[1], 'desk_stand_right': L.FEET_Y[0]}   # landscape left = board Y 86..94

def cut_foot_recesses(shell):
 x0, x1, d = RECESS
 for y0, y1 in L.FEET_Y: shell = shell.cut(L.box(x0, y0, FACE - d, x1 - x0, y1 - y0, d + 1))
 return shell

def feet():
 return {n: prism(PROFILE, y0 + SIDE, y1 - SIDE) for n, (y0, y1) in BANDS.items()}

def print_feet():
 """Broad side down: board +Y becomes +Z, min corner at the origin."""
 out = {}
 for n, s in feet().items():
  s = s.rotate((0, 0, 0), (1, 0, 0), 90); b = s.val().BoundingBox()
  out[n] = s.translate((-b.xmin, -b.ymin, -b.zmin))
 return out

def desk_transform():
 """LANDSCAPE (after LAND) -> table: X along the edge, face toward -Y and up, table Z0."""
 return np.array([[1, 0, 0, 0], [0, S, -C, 0], [0, C, S, -V0], [0, 0, 0, 1.]])

# ---------------- checks ----------------
def _vol(a, b):
 ba, bb = a.val().BoundingBox(), b.val().BoundingBox()
 if ba.xmin > bb.xmax or bb.xmin > ba.xmax or ba.ymin > bb.ymax or bb.ymin > ba.ymax or ba.zmin > bb.zmax or bb.zmin > ba.zmax: return 0.
 return round(sum(s.Volume() for s in a.intersect(b).solids().vals()), 6)

def sweep2d(p, dx, dz):
 parts = [p, translate(p, dx, dz)]
 for r in [p.exterior, *p.interiors]:
  c = list(r.coords)
  parts += [Polygon([a, b, (b[0] + dx, b[1] + dz), (a[0] + dx, a[1] + dz)]).buffer(0) for a, b in zip(c, c[1:])]
 return unary_union(parts)

def _mesh(s, tol=.02):
 v, f = s.val().tessellate(tol, .1)
 return trimesh.Trimesh([p.toTuple() for p in v], f)

def check_stand(shell, back, envelopes):
 r = {'tilt_deg': STAND_ANGLE, 'parts': {}}
 for n, (y0, y1) in BANDS.items():
  ya, yb = y0 + SIDE, y1 - SIDE
  win = L.box(-80, y0 - 1, -60, X_B + 90, y1 - y0 + 2, 120)
  case = {'front_shell': shell.intersect(win), 'back_plate': back.intersect(win)}
  allc = {**case, **{k: e for k, e in envelopes.items() if _vol(e, win) > 0}}
  foot = prism(PROFILE, ya, yb)
  installed = {k: _vol(foot, q) for k, q in allc.items()}
  release = {'straight': _vol(prism(sweep2d(HOOK, 0, RELEASE), ya, yb), case['front_shell']),
             'arc': sum(_vol(prism(rotate(HOOK, PHI * k / 6, PIVOT), ya, yb), case['front_shell']) for k in range(1, 7))}
  relaxed = lifted()
  poses = {str(t): sum(_vol(prism(translate(relaxed, -t, 0), ya, yb), q) for q in allc.values()) for t in [0, .1, .25, .5, 1, 2, 4, 8, 16, SLIDE]}
  sweep = prism(sweep2d(relaxed, -SLIDE, 0), ya, yb)
  swept = {k: _vol(sweep, q) for k, q in allc.items()}
  locked = _vol(foot.translate((-1, 0, 0)), case['front_shell'])
  assert max(installed.values()) == 0, (n, installed)
  assert release['straight'] == 0 and release['arc'] == 0, (n, release)
  assert max(poses.values()) == 0 and max(swept.values()) == 0, (n, poses, swept)
  assert locked > 0, (n, 'hook does not catch')
  m = _mesh(foot); hz = np.array([hv(x, z) for x, _, z in m.vertices])
  vol = foot.val().Volume() / 1000
  assert vol <= 5., (n, vol)
  r['parts'][n] = {'band_y_mm': [ya, yb], 'volume_cm3': round(vol, 3), 'mass_g_PLA': round(vol * 1.24, 2),
   'installed_interference_mm3': installed, 'hook_release_sweep_interference_mm3': release,
   'removal_pose_interference_mm3': poses, 'continuous_removal_sweep_interference_mm3': swept,
   'locked_withdrawal_1mm_obstruction_mm3': locked, 'table_v_min_mm': float(hz[:, 1].min()),
   'contact_h_mm': [float(hz[hz[:, 1] < V0 + 1e-3, 0].min()), float(hz[hz[:, 1] < V0 + 1e-3, 0].max())]}
 v_min = [p['table_v_min_mm'] for p in r['parts'].values()]
 assert max(abs(v - V0) for v in v_min) < 1e-4, (v_min, V0)
 # Leaf: cantilever from the slot root to the lock face (load at the hook: conservative).
 eps = 1.5 * LEAF_T * RELEASE / LEAF_L ** 2
 assert 150 * eps <= 1.5, 150 * eps
 r['leaf'] = {'length_mm': round(LEAF_L, 2), 'thickness_mm': LEAF_T, 'width_mm': round(L.FEET_Y[0][1] - L.FEET_Y[0][0] - 2 * SIDE, 2),
  'release_lift_mm': RELEASE, 'install_lift_mm': round(LEAF_Z - HOOK_Z, 2), 'hook_depth_in_face_mm': round(FACE - HOOK_Z, 2),
  'release_angle_deg': round(PHI, 3), 'nominal_strain_percent': round(100 * eps, 3), 'local_strain_percent_PLA_x1.5': round(150 * eps, 3),
  'install_local_strain_percent': round(150 * eps * (LEAF_Z - HOOK_Z) / RELEASE, 3), 'installed_preload_mm': 0., 'clearance_mm': GAP}
 # Uniform-density geometric centre of the case and module envelopes (no feet).
 vs, cs = [], []
 for s in [shell, back, *envelopes.values()]:
  for q in s.solids().vals(): vs.append(q.Volume()); cs.append(cq.Shape.centerOfMass(q).toTuple())
 c = np.average(np.array(cs), axis=0, weights=vs); hc, vc = hv(c[0], c[2])
 span = r['parts']['desk_stand_left']['contact_h_mm']
 assert span[0] < hc < span[1], (span, hc)
 low = min(float(np.min([hv(x, z)[1] for x, _, z in _mesh(s, .05).vertices])) for s in [shell, back])
 assert low - V0 > 0
 x_rear = xz(span[0], V0)[0]
 r['stability'] = {'centre_board_mm': [round(float(v), 2) for v in c], 'centre_h_mm': round(hc, 2), 'centre_height_mm': round(vc - V0, 2),
  'contact_span_h_mm': [round(v, 2) for v in span], 'margin_rear_mm': round(hc - span[0], 2), 'margin_front_mm': round(span[1] - hc, 2),
  'case_clearance_to_table_mm': round(low - V0, 3), 'table_plane_board_v_mm': round(V0, 4),
  # Push normal to the face at board x tips the box back about the rear contact when
  # F > W * margin_rear / (x - x_rear) (exact for any tilt).
  'tip_force_per_N_weight': {k: round((hc - span[0]) / (x - x_rear), 3) for k, x in [('keys_x10', 10.), ('display_x10', 10.), ('knob_x60', 60.)]},
  'limitation': 'Uniform-density bounding-box centre; real mass, desk friction, cable pull and knob push loads need a physical test.'}
 return r
