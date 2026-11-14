"""Fast 2D preview of the final face, in LANDSCAPE (as read from the room).

Left panel: outline, footprints, keep-outs (dashed), 4 mm edge margin (dotted) and
the art. Right panel: the same face without construction lines, to judge balance.
Writes renders/layout/final_round.png and final_square.png.

    .venv/bin/python front-design/preview2d.py        (from cad/)
"""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MPath
import front_art as fa

OUT = Path(__file__).parent / 'renders' / 'layout'
FACE, INK, HOLE, FOOT = '#ecebe6', '#22282b', '#3d474b', '#b9b6ad'


def patch(geom, **kw):
    verts, codes = [], []
    for p in fa.polygons(geom):
        for ring in [p.exterior, *p.interiors]:
            c = list(ring.coords)
            verts += c
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(c) - 2) + [MPath.CLOSEPOLY]
    return PathPatch(MPath(verts, codes), **kw)


def panel(ax, mode, construction):
    L = fa.to_land_geom
    ax.add_patch(patch(L(fa.face_outline()), fc=FACE, ec='#888', lw=.8))
    for k, g in fa.footprints(mode).items():
        ax.add_patch(patch(L(g), fc=FOOT if k.startswith('foot') else HOLE, ec='none'))
    if construction:
        ax.add_patch(patch(L(fa.allowed_region()), fc='none', ec='#999', lw=.5, ls=':'))
        for g in fa.keep_outs(mode).values():
            ax.add_patch(patch(L(g), fc='none', ec='#d55', lw=.6, ls='--'))
        for k, g in fa.footprints(mode).items():
            c = L(g).centroid
            ax.text(c.x, c.y, k, color='w' if not k.startswith('foot') else '#333', fontsize=5, ha='center', va='center')
    ax.add_patch(patch(fa.art_geometry_land(mode), fc=INK, ec='none'))
    ax.set_xlim(-22, 142); ax.set_ylim(-16, 106); ax.set_aspect('equal')
    if construction:
        ax.set_xticks(range(-20, 141, 20)); ax.set_yticks(range(-10, 101, 10)); ax.tick_params(labelsize=6)
        ax.grid(lw=.2, alpha=.4)
    else:
        ax.axis('off')


def draw(mode):
    fig, axs = plt.subplots(1, 2, figsize=(14, 5.4))
    panel(axs[0], mode, True)
    panel(axs[1], mode, False)
    axs[0].set_title(f'final face, landscape, knob {mode}: footprints, keep-outs (dashed), edge margin (dotted)', fontsize=8)
    axs[1].set_title('as seen from the room', fontsize=8)
    fig.tight_layout()
    p = OUT / f'final_{mode}.png'
    fig.savefig(p, dpi=170); plt.close(fig)
    return p


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for mode in fa.KNOB_MODES:
        p = draw(mode)
        try:
            r = fa.check_2d(fa.art_geometry(mode), mode, mode)
            print(p.name, 'PASS', {k: r[k] for k in ('pieces', 'area_mm2', 'min_distance_to_keep_out_mm')})
        except AssertionError as e:
            print(p.name, 'FAIL', e)
