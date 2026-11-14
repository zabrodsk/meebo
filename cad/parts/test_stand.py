"""Desk feet test. Run from cad/: .venv/bin/python parts/test_stand.py"""
from pathlib import Path
import sys, json, math
import numpy as np
import trimesh
import cadquery as cq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'parts'))
import meebo_layout as L
import stand as S
OUT = ROOT / 'parts' / 'out_stand'; OUT.mkdir(exist_ok=True)


def mesh(s, tol=.02):
    v, f = s.val().tessellate(tol, .1)
    m = trimesh.Trimesh([p.toTuple() for p in v], f, process=True); m.merge_vertices(); return m


shell, back = L.bare_case()
shell = S.cut_foot_recesses(shell)
hw = L.hardware()
env = {n: L.box(*m.bounds[0], *(m.bounds[1] - m.bounds[0])) for n, m in hw.items()}
report = S.check_stand(shell, back, env)

# Assembly and print meshes.
feet, printed = S.feet(), S.print_feet()
report['print'] = {}
for n in feet:
    mesh(feet[n]).export(OUT / f'{n}.stl')
    m = mesh(printed[n]); m.export(OUT / f'{n}_print.stl')
    assert m.is_watertight and m.is_winding_consistent and len(m.split(only_watertight=False)) == 1, n
    assert abs(m.bounds[0, 2]) < 1e-6, m.bounds
    nz = m.face_normals[:, 2]; up = m.triangles_center[:, 2] > 1e-3
    steep = float(np.degrees(np.arcsin(np.clip(-nz[up], 0, 1))).max())   # 0 = vertical wall, 90 = flat ceiling
    assert steep <= 45, (n, steep)
    layers = [len(m.section([0, 0, z], [0, 0, 1]).to_2D()[0].polygons_full) for z in np.linspace(.1, m.bounds[1, 2] - .1, 7)]
    assert max(layers) == 1, layers
    report['print'][n] = {'extents_mm': m.extents.round(2).tolist(), 'watertight': True, 'components': 1, 'bed_z_mm': float(m.bounds[0, 2]),
                          'steepest_overhang_from_vertical_deg': round(steep, 3), 'bridges_mm': 0, 'regions_per_layer': max(layers),
                          'orientation': 'broad side down (board +Y -> print +Z), 7.6 tall prism'}
assert np.allclose(mesh(feet['desk_stand_left']).volume, mesh(feet['desk_stand_right']).volume)
mesh(shell, .05).export(OUT / 'bare_shell_recessed.stl')

# desk_transform: feet touch Z0, nothing below.
D = S.desk_transform()
def desk(m):
    q = m.copy(); q.apply_transform(L.LAND); q.apply_transform(D); return q
fz = min(float(desk(mesh(s)).bounds[0, 2]) for s in feet.values())
cz = min(float(desk(m).bounds[0, 2]) for m in [mesh(shell, .05), mesh(back, .05), *hw.values()])
assert abs(fz) < 1e-4 and cz > 0, (fz, cz)
face_n = D[:3, :3] @ L.LAND[:3, :3] @ [0, 0, 1]
assert face_n[1] < 0 and face_n[2] > 0
report['desk_transform'] = {'matrix': D.round(6).tolist(), 'feet_min_z_mm': fz, 'case_and_modules_min_z_mm': round(cz, 3),
                            'face_normal_table': face_n.round(4).tolist(), 'face_elevation_deg': round(math.degrees(math.asin(face_n[2])), 3)}
(OUT / 'stand_report.json').write_text(json.dumps(report, indent=1))

# Section at board Y30 (right foot band), board XZ, plus the same in the table frame.
y = 30.
def sec(m):
    s = m.section([0, y, 0], [0, 1, 0])
    return [] if s is None else [d[:, [0, 2]] for d in s.discrete]
fig, axs = plt.subplots(1, 2, figsize=(16, 8.5), facecolor='#f7f5ef')
cen = report['stability']['centre_board_mm']
for ax, tf in zip(axs, [lambda p: p, lambda p: np.column_stack(S.hv(p[:, 0], p[:, 1])) - [0, S.V0]]):
    for m, col in [(mesh(shell, .05), '#8a8478'), (mesh(back, .05), '#5d6a72')]:
        for d in sec(m): p = tf(d); ax.fill(p[:, 0], p[:, 1], color=col, alpha=.55, lw=.6, ec=col)
    rings = [np.array(r.coords) for r in [S.PROFILE.exterior, *S.PROFILE.interiors]]   # the prism's exact section
    ax.add_patch(PathPatch(MPath.make_compound_path(*[MPath(tf(r)) for r in rings]), fc='#d2552b', ec='#9c3612', alpha=.8, lw=.6, label='foot'))
    lp = np.array(S.lifted().exterior.coords); p = tf(lp); ax.plot(p[:, 0], p[:, 1], ':', color='#d2552b', lw=.8, label='leaf lifted %.1f' % S.RELEASE)
    for n in ['screen', 'microphone', 'button_b', 'motherboard']:
        b = hw[n].bounds
        if b[0, 1] <= y <= b[1, 1]:
            p = tf(np.array([[b[0, 0], b[0, 2]], [b[1, 0], b[0, 2]], [b[1, 0], b[1, 2]], [b[0, 0], b[1, 2]], [b[0, 0], b[0, 2]]])); ax.plot(p[:, 0], p[:, 1], color='#3b6ea8', lw=.6)
    t = tf(np.array([S.xz(h, S.V0) for h in [-45, 45]])); ax.plot(t[:, 0], t[:, 1], 'k-', lw=1.2, label='table')
    c = tf(np.array([[cen[0], cen[2]]])); ax.plot(*c[0], 'k+', ms=12, mew=2, label='case+modules centre')
    g = tf(np.array([[cen[0], cen[2]], S.xz(report['stability']['centre_h_mm'], S.V0)])); ax.plot(g[:, 0], g[:, 1], 'k--', lw=.7)
    ax.set_aspect('equal'); ax.grid(alpha=.3)
axs[0].set_xlim(-30, 45); axs[0].set_ylim(-35, 30); axs[0].set_xlabel('board X'); axs[0].set_ylabel('board Z'); axs[0].set_title('board XZ at Y30')
axs[1].set_xlim(-35, 35); axs[1].set_ylim(-2, 50); axs[1].set_xlabel('toward room (h)'); axs[1].set_ylabel('above table'); axs[1].legend(loc='upper right', fontsize=8)
st = report['stability']; lf = report['leaf']; pr = report['parts']['desk_stand_right']
axs[1].set_title(f'on the desk, {S.STAND_ANGLE:g} deg: margin rear {st["margin_rear_mm"]:.1f} / front {st["margin_front_mm"]:.1f}, clearance {st["case_clearance_to_table_mm"]:.1f}')
fig.suptitle(f'Meebo desk foot · {pr["volume_cm3"]:.2f} cm3 · leaf {lf["length_mm"]:.1f} x {lf["thickness_mm"]} · local strain {lf["local_strain_percent_PLA_x1.5"]:.2f} % at {S.RELEASE} lift', fontsize=14)
fig.tight_layout(); fig.savefig(OUT / 'stand_section.png', dpi=120); plt.close(fig)
print(json.dumps({k: v for k, v in report.items() if k != 'parts'}, indent=1))
print(json.dumps(report['parts']['desk_stand_right'], indent=1))
print('PASS stand: installed 0, release 0, removal 0, catch > 0, strain, table plane, stability, volume, print meshes')
