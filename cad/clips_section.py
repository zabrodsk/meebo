"""Section through one Meebo edge clip on the box (landscape top edge, board Y 114): out/clips/section.png.
Run from cad/ after clips.py."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'out' / 'clips'
R = json.loads((OUT / 'report.json').read_text())
X0 = 102.  # outer wall, landscape top edge

fig, ax = plt.subplots(figsize=(7, 7.5), dpi=200)
for path, colour in [(ROOT / 'out' / 'front_shell.stl', '#d9d5ce'), (ROOT / 'out' / 'bottom_v2' / 'back_plate_v2.stl', '#c7c2b9'),
                     (OUT / 'placed_top_114.stl', '#3b78b8')]:
    m = trimesh.load(path)
    s = m.section(plane_origin=(0, 114., 0), plane_normal=(0, 1, 0))
    if s is None: continue
    for poly in s.to_planar(to_2D=np.array([[1, 0, 0, -X0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1.]]), check=False)[0].polygons_full:
        xs, ys = poly.exterior.xy
        ax.fill(xs, ys, colour, ec='#5b5a57' if colour != '#3b78b8' else '#1f4f80', lw=.6)
        for h in poly.interiors:
            ax.fill(*h.xy, 'white', ec='#5b5a57', lw=.4)
c = R['clip']; sp = R['spring']['PLA']
ax.annotate('', (-5, 22.1), (-5, 24.8), arrowprops=dict(arrowstyle='->', color='#1f4f80'))
ax.text(-4.6, 24.2, f"nub {c['nub_in_from_wall_mm']:.0f} mm in,\n{c['preload_mm']:.1f} mm preload", fontsize=7, color='#1f4f80')
ax.text(4.2, 11, f"spring {c['thickness_mm']} mm,\nbowed {c['spine_bow_mm']:.0f} mm", fontsize=7, color='#1f4f80')
ax.text(-9.5, -3.4, f"flat jaw under the back: box sits {c['lifts_box_mm']} mm up", fontsize=7, color='#1f4f80')
ax.set_xlim(-12, 10); ax.set_ylim(-5, 27); ax.set_aspect('equal')
ax.set_xlabel('mm from the outer wall'); ax.set_ylabel('mm above the back underside')
ax.set_title(f"Meebo edge clip at the nominal 22.1 mm stack (unloaded clip drawn)\n"
             f"PLA: {sp['k_N_per_mm']} N/mm, {sp['rows'][2]['clamp_N']} N clamp, "
             f"{sp['rows'][-1]['strain_pct']} % strain at +2 mm stack error", fontsize=8)
ax.grid(alpha=.25, lw=.4)
fig.tight_layout(); fig.savefig(OUT / 'section.png'); print(OUT / 'section.png')
