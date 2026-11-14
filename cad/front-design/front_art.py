"""Debossed front-face art for Meebo final (landscape).

The art is drawn in the LANDSCAPE frame, the way the face is read from the room
(meebo_layout: landscape (X_L, Y_L) = (120 - y, x), case 156 x 114 centred at
(60, 45)). It is then turned into the BOARD frame, in which build.py cuts.

    shell_art_land = art_geometry_land(knob_mode)    # shapely, landscape mm
    shell_art      = art_geometry(knob_mode)         # shapely, board mm (what is cut)
    report, shell  = run_checks(shell, FACE_OUT, knob_mode)   # on the uncut shell

The art is the "meebo." wordmark (the reset bore is its full stop), five rating
bars round the knob and a speech waveform between the two desk feet. Everything,
lettering included, is hand-drawn geometry: round-capped strokes in shapely, so
every line is at least STROKE_MIN wide by construction. No font file is used. The
art is cut ART_DEPTH into the outside face.

Keep-outs come from meebo_layout.FOOTPRINTS grown by CLEARANCE (round features as
circles), plus the two desk-foot face regions. `.venv/bin/python front-design/front_art.py`
from cad/ runs the 2D checks for both knob modes; the 3D check runs in build.py.
"""
from pathlib import Path
import math
import sys
import cadquery as cq
from shapely.geometry import LineString, Point, Polygon, box as sbox
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely import affinity

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import meebo_layout as ml

ART_DEPTH = .8        # 4 layers at 0.2 mm; face is 2.2 mm, so 1.4 mm stays solid
STROKE = 1.0          # main line width
STROKE_MIN = .8       # nothing narrower than this (2 extrusion widths at 0.4 nozzle)
GAP_MIN = .8          # nothing between two grooves narrower than this
CLEARANCE = 2.        # solid face kept round every footprint
EDGE_MARGIN = 4.      # kept clear inside the outer edge for snaps and the soft edge
SWAP_DEPTH = ART_DEPTH  # optional colour change at this print height (face is on the bed)
SWAP_BACK_DEPTH = 1.2   # optional change back to the body colour
QS = 16               # segments per quarter circle in round caps and arcs
KNOB_MODES = ('round', 'square')

# Round footprints are kept out as circles: (board centre, radius).
KEY_BEZEL_R = 8.8
KNOB_R = 16.5
ROUND = {'key_left': (ml.KEYS['left'], KEY_BEZEL_R), 'key_right': (ml.KEYS['right'], KEY_BEZEL_R),
         'knob_round': (ml.KNOB_C, KNOB_R), 'reset': (ml.RESET_C, ml.RESET_R)}


# ---------- frames ----------

def to_board_geom(g):
    """Landscape shapely geometry -> board frame: (x, y) = (Y_L, 120 - X_L)."""
    return affinity.affine_transform(g, [0, 1, -1, 0, 0, 120])


def to_land_geom(g):
    """Board shapely geometry -> landscape frame: (X_L, Y_L) = (120 - y, x)."""
    return affinity.affine_transform(g, [0, -1, 1, 0, 120, 0])


def _rect(cx, cy, w, h):
    return sbox(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def rounded_rect(cx, cy, w, h, r):
    return _rect(cx, cy, w - 2 * r, h - 2 * r).buffer(r, QS)


def face_outline(inset=0.):
    """Case outline (board frame), optionally inset."""
    w, h, r = ml.W - 2 * inset, ml.H - 2 * inset, ml.RADIUS - inset
    return _rect(ml.CX, ml.CY, w - 2 * r, h - 2 * r).buffer(r, QS)


def allowed_region():
    return face_outline(EDGE_MARGIN)


def _knob_keys(knob_mode):
    assert knob_mode in KNOB_MODES, knob_mode
    return [k for k in ml.FOOTPRINTS if not k.startswith('knob_') or k == f'knob_{knob_mode}']


def footprints(knob_mode='round'):
    """Face footprint of every feature (board frame), as the owner part draws it:
    round features as circles, the 41.2 r3 openings rounded, the rest as boxes."""
    out = {}
    for k in _knob_keys(knob_mode):
        x0, y0, x1, y1 = ml.FOOTPRINTS[k]
        if k in ROUND:
            c, r = ROUND[k]
            out[k] = Point(c).buffer(r, QS)
        elif k in ('speaker', 'knob_square'):
            out[k] = rounded_rect((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, ml.SPEAKER_OPEN_R)
        else:
            out[k] = sbox(x0, y0, x1, y1)
    for i, (y0, y1) in enumerate(ml.FEET_Y):
        out[f'foot_{i}'] = sbox(ml.FOOT_FACE_X[0], y0, ml.FOOT_FACE_X[1], y1)
    return out


def keep_outs(knob_mode='round'):
    """Footprints grown by CLEARANCE (board frame). Round features grow as circles;
    every other footprint is its full bounding box grown with mitred (square) corners,
    which is conservative."""
    out = {}
    for k in _knob_keys(knob_mode):
        if k in ROUND:
            c, r = ROUND[k]
            out[k] = Point(c).buffer(r + CLEARANCE, QS)
        else:
            out[k] = sbox(*ml.FOOTPRINTS[k]).buffer(CLEARANCE, join_style='mitre')
    for i, (y0, y1) in enumerate(ml.FEET_Y):
        out[f'foot_{i}'] = sbox(ml.FOOT_FACE_X[0], y0, ml.FOOT_FACE_X[1], y1).buffer(CLEARANCE, join_style='mitre')
    return out


# ---------- stroke drawing ----------

def arc_pts(cx, cy, r, a0, a1, step=4.):
    n = max(2, int(abs(a1 - a0) / step) + 1)
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1))),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))) for i in range(n)]


def stroke(pts, w=STROKE):
    assert w >= STROKE_MIN
    if len(pts) == 1:
        return Point(pts[0]).buffer(w / 2, QS)
    return LineString(pts).buffer(w / 2, QS, cap_style='round', join_style='round')


def dot(x, y, d):
    assert d >= STROKE_MIN
    return Point(x, y).buffer(d / 2, QS)


# Monoline geometric lowercase, x-height = 1 at the stroke centreline.
# Each glyph: (advance, [polyline or ('arc', cx, cy, r, a0, a1)]).
GLYPHS = {
    'm': (1.4, [[(0, 0), (0, 1)], ('arc', .35, .6, .35, 180, 0), [(.7, .6), (.7, 0)],
                ('arc', 1.05, .6, .35, 180, 0), [(1.4, .6), (1.4, 0)]]),
    'o': (1., [('arc', .5, .5, .5, 0, 360)]),
    'e': (1., [[(0, .5), (1, .5)], ('arc', .5, .5, .5, 0, 318)]),
    'b': (1., [[(0, 0), (0, 1.45)], ('arc', .5, .5, .5, 0, 360)]),
    ' ': (.2, []),
}

LETTER_LAND = 1.0     # solid face left between neighbouring letters


def text(s, x, y, xh, w=STROKE):
    """Left baseline at (x, y); xh = x-height of the stroke centreline in mm."""
    track = (w + LETTER_LAND) / xh
    parts, pen = [], 0.
    for ch in s:
        adv, strokes = GLYPHS[ch]
        for st in strokes:
            pts = arc_pts(*st[1:], step=6) if st[0] == 'arc' else st
            parts.append(stroke([(x + (pen + px) * xh, y + py * xh) for px, py in pts], w))
        pen += adv + track
    return unary_union(parts)


def text_width(s, xh, w=STROKE):
    return sum(GLYPHS[c][0] for c in s) * xh + (w + LETTER_LAND) * (len(s) - 1)


# ---------- the art (landscape frame) ----------

LAND_C = ml.to_land(ml.CX, ml.CY)                  # (60, 45)
RESET_L = ml.to_land(*ml.RESET_C)                  # (69.75, 30): the full stop
KNOB_L = ml.to_land(*ml.KNOB_C)                    # (100, 60)

# Wordmark: middle row, right of the Light Grid, over the ESP32. The reset bore
# sits after the 'o' as its full stop, so the baseline is the bottom of the bore.
WORD = 'meebo'
WORD_XH = 5.8         # x-height at the stroke centreline; 6.8 mm visible with the stroke
STOP_GAP = 2.4        # 'o' outer edge to the bore edge (the keep-out needs 2.0)


def wordmark_origin(xh=WORD_XH):
    x1 = RESET_L[0] - ml.RESET_R - STOP_GAP - STROKE / 2
    return x1 - text_width(WORD, xh), RESET_L[1] - ml.RESET_R


def wordmark_land():
    return text(WORD, *wordmark_origin(), WORD_XH)


# Rating scale: a 1-3-5 gauge of five radial bars growing 1 to 5 round the knob:
# 1 left, 3 straight up, 5 right. The same angles serve both knob modes; with the
# square knob they land on the edge normals and the two upper corner diagonals, so
# every bar sits square to the opening, and each starts RATING_LAND off its keep-out.
RATING_ANGLES = [180, 135, 90, 45, 0]
RATING_LENGTHS = [1.5, 2.5, 3.5, 4.5, 5.5]
RATING_LAND = 1.5     # solid face between a bar's round cap and the knob keep-out


def rating_angles(knob_mode='round'):
    return RATING_ANGLES


def rating_starts(knob_mode='round'):
    """Centreline start radius of each bar (landscape, from the knob centre): where
    the ray leaves the knob keep-out grown by RATING_LAND + half a stroke."""
    kx, ky = KNOB_L
    ring = to_land_geom(keep_outs(knob_mode)[f'knob_{knob_mode}']).buffer(RATING_LAND + STROKE / 2, QS).exterior
    out = []
    for a in rating_angles(knob_mode):
        far = (kx + 80 * math.cos(math.radians(a)), ky + 80 * math.sin(math.radians(a)))
        out.append(Point(KNOB_L).distance(LineString([KNOB_L, far]).intersection(ring)))
    return out


def rating_bars_land(knob_mode='round'):
    kx, ky = KNOB_L
    bars = []
    for a, l, r0 in zip(rating_angles(knob_mode), RATING_LENGTHS, rating_starts(knob_mode)):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        bars.append(stroke([(kx + r0 * c, ky + r0 * s), (kx + (r0 + l) * c, ky + (r0 + l) * s)]))
    return unary_union(bars)


# Speech waveform between the two desk feet, under the display.
WAVE_PITCH = 2.4
WAVE_ENV = [.1, .3, .2, .5, .35, .7, .45, .9, .6, 1., .7, .85, .5, .75, .4, .55, .25, .35, .1]
WAVE_YC = -4.6        # band centre (landscape Y)
WAVE_H = (1.4, 5.4)   # overall bar height incl. the round caps, min and max


def waveform_land():
    x0 = LAND_C[0] - (len(WAVE_ENV) - 1) / 2 * WAVE_PITCH
    bars = []
    for i, a in enumerate(WAVE_ENV):
        h = WAVE_H[0] + a * (WAVE_H[1] - WAVE_H[0]) - STROKE
        x = x0 + i * WAVE_PITCH
        bars.append(stroke([(x, WAVE_YC - h / 2), (x, WAVE_YC + h / 2)]))
    return unary_union(bars)


# Speech bubble round the speaker and the T&H vents: Meebo's voice. The Light Grid sits
# 0.8 mm under the speaker opening, so no line fits beneath the speaker: the bubble is
# open on its lower left, toward the light, and its tail points down-right into the room.
BUBBLE = (-4.5, 39.4, 67., 86.)   # centreline x0, y0, x1, y1 (landscape)
BUBBLE_R = 7.
BUBBLE_OPEN = (44., 43.3)         # left side ends at this Y; bottom side ends at this X
BUBBLE_TAIL = [(67., 53.), (75., 45.), (67., 48.)]


def bubble_land():
    x0, y0, x1, y1 = BUBBLE; r = BUBBLE_R; ly, bx = BUBBLE_OPEN
    upper = [(x0, ly)] + arc_pts(x0 + r, y1 - r, r, 180, 90, 3) + arc_pts(x1 - r, y1 - r, r, 90, 0, 3) + [BUBBLE_TAIL[0]]
    lower = [BUBBLE_TAIL[-1]] + arc_pts(x1 - r, y0 + r, r, 0, -90, 3) + [(bx, y0)]
    return unary_union([stroke(upper), stroke(BUBBLE_TAIL), stroke(lower)])


def parts_land(knob_mode='round'):
    return {'wordmark': wordmark_land(), 'rating_bars': rating_bars_land(knob_mode), 'waveform': waveform_land(), 'bubble': bubble_land()}


def art_geometry_land(knob_mode='round'):
    """Everything to deboss, landscape frame (as read from the room)."""
    return unary_union(list(parts_land(knob_mode).values()))


def art_geometry(knob_mode='round'):
    """Everything to deboss, board frame (what build.py cuts)."""
    return to_board_geom(art_geometry_land(knob_mode))


def wordmark():
    """Wordmark in the board frame."""
    return to_board_geom(wordmark_land())


# ---------- cutting ----------

def _face(poly, z):
    outer = cq.Wire.makePolygon([cq.Vector(x, y, z) for x, y in poly.exterior.coords[:-1]], close=True)
    inner = [cq.Wire.makePolygon([cq.Vector(x, y, z) for x, y in r.coords[:-1]], close=True) for r in poly.interiors]
    return cq.Face.makeFromWires(outer, inner)


def polygons(geom):
    return [geom] if geom.geom_type == 'Polygon' else list(geom.geoms)


def art_tool(geom, face_out_z, depth=ART_DEPTH, overshoot=.5):
    """Prism from face_out_z - depth up to face_out_z + overshoot (board frame)."""
    geom = geom.simplify(.005)
    solids = [cq.Solid.extrudeLinear(_face(p, face_out_z - depth), cq.Vector(0, 0, depth + overshoot))
              for p in polygons(geom)]
    return cq.Workplane('XY').add(cq.Compound.makeCompound(solids))


def apply_front_art(shell: cq.Workplane, face_out_z: float, geom=None, depth=ART_DEPTH, knob_mode='round') -> cq.Workplane:
    """Cut the debossed art into the outside face. Only removes material."""
    geom = art_geometry(knob_mode) if geom is None else geom
    return shell.cut(art_tool(geom, face_out_z, depth))


# ---------- checks ----------

def check_2d(geom, knob_mode='round', label='art'):
    """Keep-outs, edge margin, minimum line width and minimum land width (board frame)."""
    res = {'knob_mode': knob_mode}
    kos = keep_outs(knob_mode)
    res['keep_out_overlap_mm2'] = {k: round(geom.intersection(g).area, 6) for k, g in kos.items()}
    res['min_distance_to_keep_out_mm'] = {k: round(geom.distance(g), 3) for k, g in kos.items()}
    res['outside_margin_mm2'] = round(geom.difference(allowed_region()).area, 6)
    # morphological opening removes anything thinner than STROKE_MIN
    h = STROKE_MIN / 2 - .01
    thin = geom.difference(geom.buffer(-h, QS).buffer(h, QS))
    res['thinner_than_min_mm2'] = round(thin.area, 4)
    # separate grooves must leave a land >= GAP_MIN between them; enclosed counters
    # (inside o, e, b) must keep a core at least GAP_MIN wide. Acute wedges where
    # two strokes of one glyph meet are normal lettering joints.
    pieces = polygons(geom)
    tree = STRtree(pieces)
    gaps = [pieces[i].distance(pieces[j]) for i, j in zip(*tree.query(pieces, predicate='dwithin', distance=GAP_MIN - 1e-3)) if i < j]
    res['min_gap_between_grooves_mm'] = round(min(gaps), 3) if gaps else None
    counters = [Polygon(r) for p in pieces for r in p.interiors]
    res['counters'] = len(counters)
    res['counters_without_core'] = sum(c.buffer(-(GAP_MIN / 2 - .01), QS).is_empty for c in counters)
    res['area_mm2'] = round(geom.area, 2)
    res['pieces'] = len(pieces)
    assert all(v == 0 for v in res['keep_out_overlap_mm2'].values()), (label, res['keep_out_overlap_mm2'])
    assert res['outside_margin_mm2'] == 0, (label, 'edge margin', res['outside_margin_mm2'])
    # curved round-capped strokes lose a sliver to polygon facets; allow 0.5 % of the area
    assert res['thinner_than_min_mm2'] <= .005 * geom.area, (label, 'thin lines', res['thinner_than_min_mm2'])
    assert not gaps, (label, 'grooves closer than GAP_MIN', res['min_gap_between_grooves_mm'])
    assert res['counters_without_core'] == 0, (label, 'counter too small')
    return res


def lettering_report(geom):
    """Stroke width, letter spacing and counter cores of a piece of lettering."""
    from shapely import maximum_inscribed_circle
    pieces = polygons(geom)
    h = STROKE_MIN / 2 - .01
    thin = geom.difference(geom.buffer(-h, QS).buffer(h, QS)).area
    gaps = sorted(pieces[i].distance(pieces[j]) for i in range(len(pieces)) for j in range(i + 1, len(pieces)))
    cores = [2 * maximum_inscribed_circle(Polygon(r), .01).length for p in pieces for r in p.interiors]
    res = {'stroke_mm': STROKE, 'area_thinner_than_0p8_mm2': round(thin, 4),
           'min_land_between_letters_mm': round(gaps[0], 3) if gaps else None,
           'closed_counters': len(cores), 'smallest_counter_core_mm': round(min(cores), 3) if cores else None,
           'bbox_mm': [round(v, 2) for v in geom.bounds]}
    assert thin <= .005 * geom.area and (not gaps or gaps[0] >= GAP_MIN - 1e-3)
    assert not cores or min(cores) >= GAP_MIN
    return res


def check_3d(shell, face_out_z, geom, knob_mode='round', depth=ART_DEPTH, wall=ml.WALL):
    """geom in the board frame. Every cut must land in solid, flat face and miss
    every keep-out prism; returns (report, shell with art)."""
    res = {}
    tool = art_tool(geom, face_out_z, depth)
    bb = tool.val().BoundingBox()
    res['deboss_depth_mm'] = round(face_out_z - bb.zmin, 4)
    assert res['deboss_depth_mm'] <= 1.0 + 1e-6, res
    assert depth < wall, 'would cut through the face'
    # removed volume == area x depth proves no cut crosses an opening, recess or the edge
    removed = shell.intersect(tool).val().Volume()
    res['removed_mm3'] = round(removed, 3)
    res['expected_mm3'] = round(geom.simplify(.005).area * depth, 3)
    assert abs(removed - res['expected_mm3']) <= 1e-3 * res['expected_mm3'] + .01, res
    # 3D keep-out prisms through the whole wall
    ko = {}
    for k, g in keep_outs(knob_mode).items():
        prism = cq.Workplane('XY').add(cq.Solid.extrudeLinear(_face(g.simplify(.001), face_out_z - 3), cq.Vector(0, 0, 4)))
        hit = tool.intersect(prism)
        ko[k] = round(sum(s.Volume() for s in hit.solids().vals()), 6)
    res['keep_out_intersection_mm3'] = ko
    assert all(v == 0 for v in ko.values()), ko
    out = shell.cut(tool)
    res['solids_after'] = len(out.solids().vals())
    assert res['solids_after'] == len(shell.solids().vals()), res
    res['volume_before_mm3'] = round(shell.val().Volume(), 3)
    res['volume_after_mm3'] = round(out.val().Volume(), 3)
    res['min_face_left_mm'] = round(wall - depth, 3)
    return res, out


def layout_report(knob_mode='round'):
    """Landscape positions and sizes of the art, for docs and the build report."""
    ox, oy = wordmark_origin()
    w = wordmark_land().bounds
    wave = waveform_land().bounds
    return {'frame': 'landscape mm, X_L right, Y_L up, case centre (60, 45)',
            'wordmark': {'text': WORD + '.', 'baseline_y': round(oy, 2), 'x_height_centreline_mm': WORD_XH,
                         'x_height_visible_mm': WORD_XH + STROKE, 'bbox': [round(v, 2) for v in w],
                         'full_stop': 'reset bore d%.1f at (%.2f, %.2f)' % (2 * ml.RESET_R, *RESET_L)},
            'rating_bars': {'knob_centre': KNOB_L, 'angles_deg': rating_angles(knob_mode), 'lengths_mm': RATING_LENGTHS,
                            'start_radii_mm': [round(r, 2) for r in rating_starts(knob_mode)]},
            'waveform': {'bars': len(WAVE_ENV), 'pitch_mm': WAVE_PITCH, 'bbox': [round(v, 2) for v in wave],
                         'height_mm': list(WAVE_H)},
            'speech_bubble': None}


def run_checks(shell, face_out_z, knob_mode='round'):
    """Full self-test on the uncut shell; returns (report, shell with art)."""
    g = art_geometry(knob_mode)
    r2 = check_2d(g, knob_mode)
    r2['wordmark'] = lettering_report(wordmark())
    r3, out = check_3d(shell, face_out_z, g, knob_mode)
    report = {'concept': 'conversation', 'version': 'final-landscape', 'depth_mm': ART_DEPTH, 'stroke_mm': STROKE,
              'swap_print_z_mm': SWAP_DEPTH, 'swap_model_z_mm': round(face_out_z - SWAP_DEPTH, 3),
              'swap_back_print_z_mm': SWAP_BACK_DEPTH, 'swap_back_model_z_mm': round(face_out_z - SWAP_BACK_DEPTH, 3),
              'layout': layout_report(knob_mode), **r2, **r3}
    return report, out


if __name__ == '__main__':
    import json
    for mode in KNOB_MODES:
        r2 = check_2d(art_geometry(mode), mode, mode)
        r2['wordmark'] = lettering_report(wordmark())
        r2['layout'] = layout_report(mode)
        print(json.dumps(r2, indent=1))
    print('PASS: front art 2D self-test, both knob modes (3D runs in build.py)')
