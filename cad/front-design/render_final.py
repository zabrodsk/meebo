"""Blender product renders of the final landscape Meebo built in cad/out/ (board frame):
writes out/final_render.json and renders/final_*.png, then copies the compare-page files
(final_front.png, final_three_quarter_graphite.png, final_front_shell.stl,
final_back_plate.stl) into cad/compare/.

Run from cad/ after build.py:
  .venv/bin/python front-design/render_final.py                    # all six renders
  .venv/bin/python front-design/render_final.py final_desk.png     # only these
  .venv/bin/python front-design/render_final.py --test-l3 [--samples N]
      quick low-sample set from the L3 concept meshes (already landscape) into
      renders/test_l3_*.png; nothing is copied to compare/.

Key glow emitters are generated here (front-design/out/glow_*.stl, same frame as the
caps): a thin disc on the floor of each cap's dome cavity and a ring at the foot of the
halo gap. Heights come from rays cast down through the cap mesh, so they follow the build.
"""
import json, math, shutil, subprocess, sys
from pathlib import Path
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
CAD = HERE.parent
sys.path[:0] = [str(CAD), str(HERE)]
import meebo_layout as ml

OUT = CAD / 'out'
REND = HERE / 'renders'
L3 = CAD / 'layouts' / 'L3' / 'out'
A_WHITE, B_INK = '#ECE8E1', '#24292C'
GLOW = {'left': ('#E2733B', 120), 'right': ('#FFFFFF', 45)}   # warm orange key, white key
CAP_R, HOLE_R, SKIN = 7., 7.5, .8
JOBS = [('front', 'two_tone', 'front.png'),
        ('front', 'mono', 'front_single_colour.png'),
        ('three_quarter', 'two_tone', 'three_quarter.png'),
        ('three_quarter', 'graphite', 'three_quarter_graphite.png'),
        ('desk', 'two_tone', 'desk.png'),
        ('detail', 'two_tone', 'keys_lit.png')]


def swap_depths():
    try:
        import front_art as fa
        return fa.SWAP_DEPTH, fa.SWAP_BACK_DEPTH
    except Exception:
        return .8, 1.2


def glow_mesh(cap_stl, face_out):
    """Disc in the dome cavity + ring in the halo gap, in the cap's own frame (Z = face normal)."""
    cap = trimesh.load(cap_stl)
    (x0, y0, _), (x1, y1, z1) = cap.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def hits(r):  # Z of every surface a downward ray at radius r meets, top first (8 rays, median)
        a = np.radians(np.arange(8) * 45 + 22.5)
        o = np.column_stack((cx + r * np.cos(a), cy + r * np.sin(a), np.full(8, z1 + 5)))
        loc, idx, _ = cap.ray.intersects_location(o, np.tile([0, 0, -1.], (8, 1)), multiple_hits=True)
        per = [sorted(loc[idx == i, 2], reverse=True) for i in range(8)]
        n = min(len(p) for p in per)
        return [float(np.median([p[k] for p in per])) for k in range(n)]

    dome = hits(4.5)            # outer skin, inner skin, cavity floor
    floor = dome[2] if len(dome) >= 3 else face_out - 1.8
    gap = hits((CAP_R + HOLE_R) / 2)
    ring_z = gap[0] if gap and gap[0] < face_out else face_out - 1.8
    disc = trimesh.creation.cylinder(CAP_R - SKIN - .3, .15, sections=64)
    disc.apply_translation((cx, cy, floor + .15 + .075))
    ring = trimesh.creation.annulus(CAP_R + .03, HOLE_R - .03, .08, sections=96)
    ring.apply_translation((cx, cy, ring_z + .02 + .04))
    return trimesh.util.concatenate([disc, ring]), (floor, ring_z)


def glows(caps, face_out):
    g = {}
    for name, path in caps.items():
        side = 'left' if 'left' in name else 'right'
        mesh, (floor, ring_z) = glow_mesh(path, face_out)
        dst = HERE / 'out' / f'glow_{Path(path).stem}.stl'
        mesh.export(dst)
        print(f'glow {name}: disc on Z{floor:.2f}, ring on Z{ring_z:.2f}')
        g[name] = [str(dst), *GLOW[side]]
    return g


def keys_target(landscape_frame=True):
    """Detail-view target: just right of and above the key pair, toward the display (as L3)."""
    pts = [ml.to_land(*k) for k in ml.KEYS.values()] if landscape_frame else list(ml.KEYS.values())
    mx, my = np.mean(pts, axis=0)
    return [round(float(mx) + 15.4, 2), round(float(my) + 7., 2)]


def final_cfg(only, samples):
    L = json.loads((OUT / 'layout.json').read_text())
    face_out = ml.FACE_OUT
    swap, swap_back = swap_depths()
    caps = {f'cap_{k}': str(OUT / f'key_cap_{k}.stl') for k in ('left', 'right')}
    cfg = {'shell': str(OUT / 'front_shell.stl'), 'back': str(OUT / 'back_plate.stl'),
           'hardware': {h: str(OUT / f'reference_placed_{h}.stl') for h in [*L['port_map'], 'motherboard']},
           'caps': caps, 'glows': glows(caps, face_out),
           'stands': [str(p) for p in (OUT / 'desk_stand_left.stl', OUT / 'desk_stand_right.stl') if p.exists()],  # none: lies flat
           'center': list(ml.to_land(*L.get('case_center_mm', (ml.CX, ml.CY)))), 'face_out': face_out,
           'swap': swap, 'swap_back': swap_back, 'colours': {'a': A_WHITE, 'b': B_INK},
           'landscape': True, 'tilt_deg': L.get('stand', {}).get('tilt_deg', 18.)}
    if 'desk_matrix' in L.get('stand', {}):
        cfg['desk'] = L['stand']['desk_matrix']
    if samples:
        cfg['samples'] = samples
    cfg['jobs'] = [job(v, p, 'final_' + png) for v, p, png in JOBS if not only or 'final_' + png in only]
    return cfg


def test_cfg(samples):
    """L3 concept meshes: already in the landscape frame, so no landscape turn; no feet."""
    caps = {f'cap_{k}': str(L3 / f'cap_{k}.stl') for k in ('left', 'right')}
    swap, swap_back = swap_depths()
    cfg = {'shell': str(L3 / 'landscape_front_shell.stl'), 'back': str(L3 / 'landscape_back_plate.stl'),
           'hardware': {p.stem[len('placed_'):]: str(p) for p in sorted(L3.glob('placed_*.stl'))},
           'caps': caps, 'glows': glows(caps, ml.FACE_OUT), 'center': [60., 45.], 'face_out': ml.FACE_OUT,
           'swap': swap, 'swap_back': swap_back, 'colours': {'a': A_WHITE, 'b': B_INK},
           'landscape': False, 'samples': samples or 24, 'resolution_pct': 50}
    cfg['jobs'] = [job(v, p, 'test_l3_' + png) for v, p, png in JOBS]
    return cfg


def job(view, palette, png):
    j = {'out': str(REND / png), 'view': view, 'palette': palette}
    if png.endswith('keys_lit.png'):
        j.update(target=keys_target(), lit=True)
    return j


def main():
    args = sys.argv[1:]
    samples = None
    if '--samples' in args:
        i = args.index('--samples'); samples = int(args[i + 1]); del args[i:i + 2]
    test = '--test-l3' in args
    cfg = test_cfg(samples) if test else final_cfg([a for a in args if a.endswith('.png')], samples)
    (HERE / 'out').mkdir(exist_ok=True)
    path = HERE / 'out' / ('test_l3_render.json' if test else 'final_render.json')
    path.write_text(json.dumps(cfg, indent=1))
    subprocess.run(['blender', '-b', '--factory-startup', '-P', str(HERE / 'blender_render.py'), '--', str(path)],
                   check=True, stdout=subprocess.DEVNULL)
    print('rendered', [j['out'] for j in cfg['jobs']])
    if test:
        return
    cmp = CAD / 'compare'
    for src, dst in [(REND / 'final_front.png', 'final_front.png'),
                     (REND / 'final_three_quarter_graphite.png', 'final_three_quarter_graphite.png'),
                     (OUT / 'front_shell.stl', 'final_front_shell.stl'), (OUT / 'back_plate.stl', 'final_back_plate.stl')]:
        if src.exists():
            shutil.copy2(src, cmp / dst)
            print('copied', cmp / dst)


if __name__ == '__main__':
    main()
