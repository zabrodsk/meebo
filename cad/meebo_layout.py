"""Meebo final (landscape, slim): single source of truth for frame, port map,
hardware placement and the face footprint of every feature.

Geometry is built and checked in the BOARD frame used since v1 (portrait):
millimetres, X right, Y up with the board upright (port 1 top-left), Z toward
the room, motherboard datum Z11. The product hangs/stands LANDSCAPE, with the
portrait top pointing left:

    landscape (X_L, Y_L) = (120 - y, x)        board (x, y) = (Y_L, 120 - X_L)

Viewed from the room in landscape: top row speaker (left), T&H, knob (right);
light at the left edge; bottom row key L, key R, display, mic (bottom right);
USB-C leaves the right side.

Every part module (parts/*.py, front-design/front_art.py) imports this file and
must keep its features inside the FOOTPRINTS reserved for it below.
"""
from pathlib import Path
import math
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent
REF = ROOT.parent / 'reference'

# ---------------- case ----------------
W, H = 114., 156.            # board frame outline (landscape 156 x 114)
CX, CY = 45., 60.            # board-frame case centre; landscape centre (60, 45)
WALL, RADIUS, BACK = 2.2, 12., 2.   # WALL = face thickness; BACK = back-plate skin (print-time budget)
SIDE_WALL = 2.0               # case side walls (print-time budget; snap beams are cut to 1.2 inside them)
BOARD_DATUM = 11.
FACE_IN = 19.9               # microphone top 19.3 + 0.6 roof gap
FACE_OUT = FACE_IN + WALL    # 22.1 = overall case depth (back exterior at Z0)
EDGE_R = 2.                  # soft front edge, trimmed at its 45 deg tangent
SKIRT_Z = 18.6               # hanging walls stop 0.6 above the 18.0 module tops
FIT_CLEARANCE = .4

PORTS = {1: (0, 100), 2: (0, 80), 3: (0, 60), 4: (0, 40), 5: (0, 20), 6: (0, 0), 7: (20, 100), 8: (20, 0),
         9: (40, 100), 10: (40, 80), 11: (40, 60), 12: (40, 40), 13: (40, 20), 14: (40, 0)}
# Final map, portrait names; validated by the Atech SDK (layouts/L3/metrics.json).
PLACEMENT = {'button_a': (1,), 'button_b': (2,), 'screen': (3, 4), 'microphone': (5, 6), 'light': (7,),
             'usb_c': (8,), 'speaker': (9, 10), 'temp_humidity': (11,), 'knob': (13, 14)}
# Module unplug direction in the board frame (left column -X, right column +X).
UNPLUG = {'button_a': (-1, 0), 'button_b': (-1, 0), 'screen': (-1, 0), 'microphone': (-1, 0),
          'light': (0, 1), 'usb_c': (0, -1), 'speaker': (1, 0), 'temp_humidity': (1, 0), 'knob': (1, 0)}
LABELS = {'button_a': 'Key L (button) · port 1', 'button_b': 'Key R (button) · port 2',
          'screen': 'Color Display ST7735 · ports 3–4', 'microphone': 'Microphone · ports 5–6',
          'light': 'Light Grid · port 7', 'usb_c': 'USB-C · port 8', 'speaker': 'Speaker · ports 9–10',
          'temp_humidity': 'Temp & Humidity · port 11', 'knob': 'Knob · ports 13–14',
          'motherboard': 'ESP32-S3 motherboard'}


def to_land(x, y):
    return 120. - y, x


def to_board(xl, yl):
    return yl, 120. - xl


# 4x4 board->landscape matrix (rotate +90 deg about Z, then X += 120)
LAND = trimesh.transformations.rotation_matrix(math.pi / 2, [0, 0, 1])
LAND[0, 3] = 120.


# ---------------- hardware placement (board frame) ----------------
def _glb(name):
    m = trimesh.load(REF / 'glb-decoded' / f'{name}.glb').to_geometry(); m.apply_scale(1000); return m


def place(name):
    """Reference module mesh in the board frame (same transforms as v8/v9/L3)."""
    if name == 'usb_c':
        m = _glb('usb-c'); v = m.vertices.copy()
        m.vertices = np.column_stack((29.85 - v[:, 0], 9.875 + v[:, 2], 8.46 + v[:, 1]))
        m.fix_normals(multibody=True); return m
    if name == 'screen':        # ports 3-4
        s = trimesh.load(REF / 'glb-decoded/screen.glb')
        m = trimesh.util.concatenate([q for q in s.dump() if q.extents.max() > 1e-5])
        m.apply_scale(1000); v = m.vertices.copy()
        m.vertices = np.column_stack((10 + v[:, 2], 60.15 + v[:, 0], v[:, 1] + 8.46))
        m.fix_normals(multibody=True); return m
    if name == 'motherboard':
        m = trimesh.load(REF / 'stl/motherboard_14_port.stl'); v = m.vertices.copy()
        m.vertices = np.column_stack((v[:, 0], 120 - v[:, 2], v[:, 1] + BOARD_DATUM))
        m.fix_normals(multibody=True); return m
    m = trimesh.load(REF / 'stl' / f'{"button" if name.startswith("button_") else name}.stl'); v = m.vertices.copy()
    ports = PLACEMENT[name]; col, row = PORTS[ports[-1]]
    if col == 20:               # centre top port 7, header faces -Y
        p = np.column_stack((col + v[:, 0], row + 20 - v[:, 2], v[:, 1] + BOARD_DATUM))
    elif col == 0:
        p = np.column_stack((v[:, 2], row + (40 - v[:, 0] if len(ports) == 2 else 20 - v[:, 0]), v[:, 1] + BOARD_DATUM))
    else:
        p = np.column_stack((60 - v[:, 2], row + v[:, 0], v[:, 1] + BOARD_DATUM))
    if name == 'speaker':
        p[:, 2] -= 26.8         # native STL height correction (measure_speaker.py)
    m.vertices = p; m.fix_normals(multibody=True); return m


def hardware():
    return {n: place(n) for n in [*PLACEMENT, 'motherboard']}


# ---------------- feature centres (board frame) ----------------
SPEAKER_C = (60., 100.); SPEAKER_OPEN, SPEAKER_OPEN_R = 41.2, 2.1   # r2.1: concentric with the measured r1.5 housing corners, uniform 0.6 gap
KNOB_C = (60., 20.)
SCREEN_C = (9.999025, 59.25017); SCREEN_WIN = (13.8, 25.5)      # (board X, board Y)
SCREEN_PANEL_Z, SCREEN_RIM_Z = 14.62984, 18.09932
MIC_C = (9.8182, 20.)
LIGHT_C = (30., 110.)
TH_C = (50., 70.)
RESET_C, RESET_R = (30., 50.25), 1.2
KEYS = {'left': (10., 110.), 'right': (10., 90.)}             # port 1 = landscape left key
USB_Z = 14.35015

# ---------------- reserved face footprints (board frame, xmin, ymin, xmax, ymax) ----------------
# Each owner keeps every through-cut, frame groove and recess on the outside face
# inside its footprint. front_art grows these by 2 mm for its keep-outs.
FOOTPRINTS = {
    'speaker': (39.4, 79.4, 80.6, 120.6),        # 41.2 r3 opening (core)
    'knob_round': (43.5, 3.5, 76.5, 36.5),       # d33 hole (parts/knob.py)
    'knob_square': (39.4, -0.6, 80.6, 40.6),     # 41.2 r3 opening (parts/knob.py)
    'screen': (1.1, 44.5, 18.9, 74.0),           # 13.8 x 25.5 window + chamfer + 17.8 x 29.5 frame (core)
    'mic': (2.1, 10.3, 17.6, 29.7),              # slots + 15.4 x 19.4 frame (core)
    'light': (20.6, 99.0, 38.6, 121.0),          # widest window the speaker web allows (parts/sensors.py)
    'th_vents': (42.0, 62.0, 58.0, 78.0),        # face vents over the AHT20 (parts/sensors.py)
    'key_left': (1.2, 101.2, 18.8, 118.8),       # d17.6 bezel ring at (10,110) (parts/keys.py)
    'key_right': (1.2, 81.2, 18.8, 98.8),        # d17.6 bezel ring at (10,90) (parts/keys.py)
    'reset': (28.8, 49.05, 31.2, 51.45),         # d2.4 service bore (core)
}
# Landscape desk feet clip over the landscape-bottom long edge = board X -12 wall.
# Each foot occupies a board-Y band; its face recess and front leaf stay in
# board X -12..-3.6 (parts/stand.py). Snap beams own board Y -6.3..15.3 and
# 108.2..129.8 on both side walls; feet must stay clear of them.
FEET_Y = [(26., 34.), (86., 94.)]
FOOT_FACE_X = (-12., -3.6)
SNAP_BANDS_Y = [(-6.3, 15.3), (108.2, 129.8)]


# ---------------- bare slim case for part-level tests ----------------
def box(x, y, z, dx, dy, dz):
    import cadquery as cq
    return cq.Workplane('XY').box(dx, dy, dz, centered=False).translate((x, y, z))


def cyl(x, y, z, r, h):
    import cadquery as cq
    return cq.Workplane('XY').circle(r).extrude(h).translate((x, y, z))


def rrect(cx, cy, w, h, r, z, d):
    import cadquery as cq
    return cq.Workplane('XY').rect(w, h).extrude(d).edges('|Z').fillet(r).translate((cx, cy, z))


def bare_case():
    """(front_shell, back_plate) with outline, soft edge and cavity only: no openings,
    snaps or features. build.py starts from exactly this; part tests may use it."""
    trim = EDGE_R * (1 - 1 / math.sqrt(2))
    shell = rrect(CX, CY, W, H, RADIUS, BACK, FACE_OUT + trim - BACK).faces('>Z').edges().fillet(EDGE_R)
    shell = shell.intersect(box(-20, -30, BACK, 150, 190, FACE_OUT - BACK))
    shell = shell.cut(rrect(CX, CY, W - 2 * SIDE_WALL, H - 2 * SIDE_WALL, RADIUS - SIDE_WALL, BACK - 1, FACE_IN - BACK + 1))
    back = rrect(CX, CY, W, H, RADIUS, 0, BACK).faces('<Z').edges().chamfer(.4)
    return shell, back
