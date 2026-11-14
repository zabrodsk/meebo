"""Meebo keys: round glow caps on ports 1 and 2 (board frame, Z toward room).

Separate printed caps in light PLA (body filament), fitted from inside before the back
plate closes. Each is a thin revolved shell; the module's RGB LED shines up past two
contact bars into the hollow dome. Return is the module's own switch. No flexures and no
preload at rest (PLA creeps): the cap floats 0.2 between its flange seat and the push cap.

  face  d15 hole (0.5 halo round the d14 cap); d18.5 x 0.4 counterbore in the face
        underside (Z19.9..20.3) for the d18 flange; 0.8 debossed bezel ring r7.5..8.8
        (floor Z21.3), leaving 1.0 solid over the counterbore.
  cap   dome top Z23.6 (1.5 proud), edge Z23.1, 0.8 side skin, flat cavity roof Z22.45
        (0.85 at its rim, 1.15 at the apex), 38.7 deg roof chamfer.
        Flange top Z20.3 seats on the counterbore roof (captive).
        Skirt r7.4..8.4 at Z18.5 = stop ring: lands on the module frame (Z18.0) after
        0.5 travel. Two 1.2 x 0.8 bars, bottom Z18.7, span the pocket over the push cap
        (top Z18.5): 0.2 rest gap, so the switch sees 0.3 overtravel at the stop.
  print dome up, as assembled: the stop ring is the only bed face; the outer and inner skirt
        and the roof corner are 38.7 deg cones; the bars (<=13.8) and the cavity roof (d11.2)
        are the only bridges.
"""
import math
import numpy as np
import cadquery as cq
import trimesh
import meebo_layout as L

HOLE_R, CB_R, CB_TOP = 7.5, 9.25, L.FACE_IN + .4              # face hole, counterbore r, roof Z20.3
BEZEL_R, BEZEL_D = 8.8, .8
CAP_R, FLANGE_R, SKIN = 7., 9., .8
CAP_TOP, CAP_EDGE, EDGE_F = L.FACE_OUT + 1.5, L.FACE_OUT + 1.0, .5
STOP_Z, STOP_RI, STOP_RO = 18.5, 7.4, 8.4                       # stop ring on the bed
BAR_Z0, BAR_T, BAR_W, BAR_Y = 18.7, .8, 1.2, 2.8                # bars at |y| = 2.8..4.0
ROOF_Z, ROOF_C = CAP_TOP - 1.15, .8                             # flat cavity roof, chamfered corner
SLOPE = .8                                                      # all cones: dr/dz 0.8 = 38.7 deg off vertical
CAV_R = CAP_R - SKIN
PUSH_TOP, FRAME_TOP, TRAVEL = 18.5, 18.0, .5
RS = (CAP_R ** 2 + (CAP_TOP - CAP_EDGE) ** 2) / (2 * (CAP_TOP - CAP_EDGE)); ZC = CAP_TOP - RS


def _cyl(x, y, z, r, h):
    return cq.Workplane('XY').circle(r).extrude(h).translate((x, y, z))


def cut_keys(shell):
    for x, y in L.KEYS.values():
        shell = shell.cut(_cyl(x, y, L.FACE_IN - 1, HOLE_R, L.WALL + 3)).cut(_cyl(x, y, L.FACE_IN - 1, CB_R, CB_TOP - L.FACE_IN + 1))
        shell = shell.cut(_cyl(x, y, L.FACE_OUT - BEZEL_D, BEZEL_R, 2))
    return shell


def _outer():
    """Cylinder + dome above the flange, filleted edge. The sphere's poles lie on X, far
    outside the cap, so the apex tessellates cleanly."""
    sph = cq.Workplane('XY').newObject([cq.Solid.makeSphere(RS, cq.Vector(0, 0, ZC), cq.Vector(1, 0, 0), -90, 90, 360)])
    b = _cyl(0, 0, CB_TOP, CAP_R, CAP_TOP - CB_TOP + 1).intersect(sph)
    return b.edges(cq.selectors.BoxSelector((-8, -8, CAP_EDGE - .05), (8, 8, CAP_EDGE + .05))).fillet(EDGE_F)


def _rev(pts):
    return cq.Workplane('XZ').polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))


def _cap(x, y):
    skirt = _rev([(0, STOP_Z), (STOP_RO, STOP_Z), (FLANGE_R, STOP_Z + (FLANGE_R - STOP_RO) / SLOPE), (FLANGE_R, CB_TOP),
                  (CAP_R, CB_TOP), (CAP_R, CB_TOP + .2), (0, CB_TOP + .2)])
    void = _rev([(0, STOP_Z - .1), (STOP_RI + .1 * SLOPE, STOP_Z - .1), (CAV_R, STOP_Z + (STOP_RI - CAV_R) / SLOPE),
                 (CAV_R, ROOF_Z - ROOF_C / SLOPE), (CAV_R - ROOF_C, ROOF_Z), (0, ROOF_Z)])
    cap = _outer().union(skirt).cut(void)
    for s in (-1, 1):
        cap = cap.union(cq.Workplane('XY').box(2 * STOP_RI, BAR_W, BAR_T, centered=False)
                        .translate((-STOP_RI, s * (BAR_Y + BAR_W / 2) - BAR_W / 2, BAR_Z0))
                        .intersect(_cyl(0, 0, BAR_Z0, STOP_RI, BAR_T)))
    return cap.translate((x, y, 0))


def caps():
    return {f'key_cap_{k}': _cap(x, y) for k, (x, y) in L.KEYS.items()}


def print_caps():
    """Dome up, exactly as assembled; centred on the origin, stop ring on Z0."""
    return {k: c.translate((-L.KEYS[k[8:]][0], -L.KEYS[k[8:]][1], -STOP_Z)) for k, c in caps().items()}


# ---------------- checks ----------------
def _hull(m):
    h = m if isinstance(m, trimesh.Trimesh) and m.is_convex else trimesh.Trimesh(m).convex_hull
    f = [cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*p) for p in t], close=True)) for t in h.triangles]
    return cq.Workplane('XY').newObject([cq.Solid.makeSolid(cq.Shell.makeShell(f))])


def _vol(a, b):
    return round(sum(s.Volume() for s in a.intersect(b).solids().vals()), 6)


def _dist(a, b):
    return round(a.val().distance(b.val()), 4)


def envelopes(button):
    """Button envelopes: full convex hull, and the hull split at the frame top (Z18.0):
    frame = hull of everything at or below Z18.0; push = hull of the push-cap top, extruded
    down to Z18.0. The full hull bridges the frame edge (+-9.75 at Z18.0) to the push-cap
    top (+-4.5 at Z18.5) with a slope that does not exist, so the stop is checked on the split."""
    v = button.vertices; lo, hi = v[v[:, 2] <= FRAME_TOP + 1e-3], v[v[:, 2] > FRAME_TOP + 1e-3]
    top = np.vstack((hi, np.column_stack((hi[:, :2], np.full(len(hi), FRAME_TOP)))))
    return {'full': _hull(button.convex_hull), 'frame': _hull(trimesh.Trimesh(lo).convex_hull),
            'push': _hull(trimesh.Trimesh(top).convex_hull)}


def check_keys(shell, hardware):
    cs = caps(); env = {n: envelopes(hardware[n]) for n in ('button_a', 'button_b')}
    screen = _hull(hardware['screen'].convex_hull)
    own = {'key_cap_left': 'button_a', 'key_cap_right': 'button_b'}
    R = {'method': 'CadQuery Boolean volume (mm3) and exact BRep distance (mm). Button envelopes: convex hull of '
                   'the reference mesh; the stop and push contact use the hull split at the frame top Z18.0 '
                   '(frame hull + push-cap prism). Full-hull numbers are reported for reference.'}
    # face: footprints and solid over the counterbore under the bezel step
    for k, (x, y) in L.KEYS.items():
        fp = L.FOOTPRINTS[f'key_{k}']
        bez = (x - BEZEL_R, y - BEZEL_R, x + BEZEL_R, y + BEZEL_R)
        ring = _cyl(x, y, L.FACE_IN - .5, BEZEL_R, 3).cut(_cyl(x, y, L.FACE_IN - .5, HOLE_R, 3))
        solid = sum(s.Volume() for s in shell.intersect(ring).solids().vals()) / (math.pi * (BEZEL_R ** 2 - HOLE_R ** 2))
        outer = _cyl(x, y, L.FACE_IN - .5, CB_R + .3, 3).cut(_cyl(x, y, L.FACE_IN - .5, CB_R + .05, 3))
        face = sum(s.Volume() for s in shell.intersect(outer).solids().vals()) / (math.pi * ((CB_R + .3) ** 2 - (CB_R + .05) ** 2))
        R[f'face_{k}'] = {'outer_face_features_bbox': [round(b, 3) for b in bez], 'footprint': fp,
                          'outer_face_inside_footprint': bool(bez[0] >= fp[0] - 1e-6 and bez[1] >= fp[1] - 1e-6 and bez[2] <= fp[2] + 1e-6 and bez[3] <= fp[3] + 1e-6),
                          'counterbore_bbox_inner_face': [round(x - CB_R, 3), round(y - CB_R, 3), round(x + CB_R, 3), round(y + CB_R, 3)],
                          'solid_over_counterbore_under_bezel_mm': round(solid, 4), 'face_beyond_counterbore_mm': round(face, 4)}
        assert R[f'face_{k}']['outer_face_inside_footprint'] and solid >= 1.0 - 1e-3
    for n, c in cs.items():
        b = own[n]; e = env[b]; x, y = L.KEYS[n[8:]]; other = cs[[m for m in cs if m != n][0]]
        r = {'volume_cm3': round(c.val().Volume() / 1000, 4), 'solids': len(c.solids().vals())}
        # rest
        r['rest'] = {'shell_mm3': _vol(c, shell), 'own_button_full_hull_mm3': _vol(c, e['full']),
                     'other_button_full_hull_mm3': _vol(c, env[[m for m in env if m != b][0]]['full']),
                     'other_cap_mm3': _vol(c, other), 'screen_hull_mm3': _vol(c, screen),
                     'gap_to_push_cap_mm': _dist(c, e['push']), 'gap_to_frame_mm': _dist(c, e['frame']),
                     'gap_to_full_hull_mm': _dist(c, e['full']), 'gap_to_other_cap_mm': _dist(c, other),
                     'gap_to_screen_hull_mm': _dist(c, screen)}
        q = r['rest']
        assert q['shell_mm3'] == q['own_button_full_hull_mm3'] == q['other_button_full_hull_mm3'] == q['other_cap_mm3'] == q['screen_hull_mm3'] == 0
        assert abs(q['gap_to_push_cap_mm'] - .2) < .01 and q['gap_to_frame_mm'] >= TRAVEL - .01
        # PLA creeps: at rest the cap must be free. Its only contact is the flange touching the
        # counterbore roof with zero overlap; the switch (0.2 below) cannot push it there.
        q['shell_contact_mm'] = _dist(c, shell)
        q['preload_free'] = bool(q['shell_mm3'] == 0 and q['gap_to_push_cap_mm'] > .1 and q['gap_to_frame_mm'] > .1)
        assert q['preload_free']
        # first contact (-0.2)
        c2 = c.translate((0, 0, -.2))
        r['first_contact'] = {'shell_mm3': _vol(c2, shell), 'push_cap_mm3': _vol(c2, e['push']), 'frame_mm3': _vol(c2, e['frame']),
                              'gap_to_push_cap_mm': _dist(c2, e['push']), 'gap_to_frame_mm': _dist(c2, e['frame'])}
        q = r['first_contact']
        assert q['shell_mm3'] == q['frame_mm3'] == 0 and q['push_cap_mm3'] < 1e-3 and q['gap_to_push_cap_mm'] < 1e-3
        # pressed (-0.5): stop ring on the frame, push cap overlapped by the bars only
        c5 = c.translate((0, 0, -TRAVEL)); ov = c5.intersect(e['push'])
        bb = ov.val().BoundingBox() if ov.solids().vals() else None
        r['pressed'] = {'shell_mm3': _vol(c5, shell), 'frame_mm3': _vol(c5, e['frame']), 'gap_to_frame_mm': _dist(c5, e['frame']),
                        'push_cap_overlap_mm3': _vol(c5, e['push']), 'push_cap_overlap_depth_mm': round(bb.zlen, 4) if bb else 0,
                        'full_hull_mm3_reference': _vol(c5, e['full']), 'other_cap_mm3': _vol(c5, other)}
        q = r['pressed']
        assert q['shell_mm3'] == q['frame_mm3'] == 0 and q['gap_to_frame_mm'] < 1e-3 and q['push_cap_overlap_depth_mm'] <= .3 + 1e-3
        # the stop really lands on the frame: rays down through the stop ring hit Z18.0 first
        I = trimesh.ray.ray_triangle.RayMeshIntersector(hardware[b])
        a = np.radians(np.arange(0, 360, 15)); rr = (STOP_RI + STOP_RO) / 2
        o = np.column_stack((x + rr * np.cos(a), y + rr * np.sin(a), np.full(len(a), 30.)))
        loc, ir, _ = I.intersects_location(o, np.tile([0, 0, -1.], (len(a), 1)))
        q['stop_ring_lands_on_z'] = round(float(min(loc[ir == i][:, 2].max() for i in range(len(a)))), 4)
        assert abs(q['stop_ring_lands_on_z'] - FRAME_TOP) < 1e-3
        # captive: +1 Z hits the face (counterbore roof)
        r['captive_plus1z_shell_mm3'] = _vol(c.translate((0, 0, 1)), shell); assert r['captive_plus1z_shell_mm3'] > 1
        # halo, skin, light path
        top = c.intersect(_cyl(x, y, CB_TOP + .01, 9, 5))
        r['halo_gap_mm'] = _dist(top, shell); assert abs(r['halo_gap_mm'] - (HOLE_R - CAP_R)) < .01
        r['flange_radial_clearance_mm'] = round(CB_R - FLANGE_R, 3)
        dome = _cyl(x, y, CB_TOP, CAP_R + 1, 5).cut(_outer().translate((x, y, 0)))
        cav = _cyl(x, y, CB_TOP + .5, CAV_R + .3, 5).cut(c).intersect(_outer().translate((x, y, 0)))
        r['skin_min_mm'] = _dist(cav, dome); assert r['skin_min_mm'] >= SKIN - 1e-3
        r['skin_apex_mm'] = round(CAP_TOP - ROOF_Z, 3)
        bore = _cyl(x, y, PUSH_TOP, .5, ROOF_Z - PUSH_TOP - .01)
        open_frac = 1 - 2 * BAR_W * 9 / 81                          # bars cross the 9 x 9 push-cap top
        r['light_path'] = {'axis_bore_hits_cap_mm3': _vol(bore, c), 'push_cap_top_open_fraction': round(open_frac, 3),
                           'path': 'push-cap top -> pocket between and beside the bars -> dome cavity -> 0.8 skin'}
        assert r['light_path']['axis_bore_hits_cap_mm3'] == 0 and r['solids'] == 1
        R[n] = r
    R['stack_z'] = {'push_cap_top': PUSH_TOP, 'frame_top': FRAME_TOP, 'bar_bottom': BAR_Z0, 'stop_ring': STOP_Z,
                    'face_in': L.FACE_IN, 'counterbore_roof': CB_TOP, 'bezel_floor': L.FACE_OUT - BEZEL_D,
                    'face_out': L.FACE_OUT, 'cap_edge': CAP_EDGE, 'cap_top': CAP_TOP, 'cavity_roof': ROOF_Z}
    return R


def check_print(m, bed=1e-3, span_max=15., over=math.cos(math.radians(45)) + .01):
    """Print mesh rules: Z0, watertight, one body, no down-facing face steeper than 45 deg
    off the bed except flat bridges, every bridge patch <= span_max (hull diameter)."""
    n, zc = m.face_normals, m.triangles_center[:, 2]
    up = zc > bed
    flat = up & (n[:, 2] < -.999); steep = up & (n[:, 2] < -over) & ~flat
    spans = []
    if flat.any():
        idx = np.where(flat)[0]
        for g in trimesh.graph.connected_components(m.face_adjacency[np.all(np.isin(m.face_adjacency, idx), 1)], nodes=idx):
            p = m.vertices[np.unique(m.faces[g])][:, :2]
            d = np.sqrt(((p[:, None] - p[None]) ** 2).sum(-1)).max()
            spans.append({'z': round(float(zc[g].mean()), 3), 'area_mm2': round(float(m.area_faces[g].sum()), 3), 'span_mm': round(float(d), 3)})
    return {'z_min': round(float(m.bounds[0, 2]), 6), 'watertight': bool(m.is_watertight), 'bodies': len(m.split(only_watertight=False)),
            'volume_cm3': round(m.volume / 1000, 4), 'steep_overhang_area_mm2': round(float(m.area_faces[steep].sum()), 4),
            'min_downward_normal_z_non_bridge': round(float(n[up & ~flat, 2].min()), 4), 'bridges': spans,
            'bed_contact_mm2': round(float(m.area_faces[(zc <= bed) & (n[:, 2] < -.999)].sum()), 3)}
