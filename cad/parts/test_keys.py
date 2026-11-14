"""Keys part test. Run from cad/: .venv/bin/python parts/test_keys.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import trimesh
import cadquery as cq
import meebo_layout as L
from parts import keys

OUT = Path(__file__).resolve().parent / 'out_keys'; OUT.mkdir(exist_ok=True)


def main():
    shell, _ = L.bare_case()
    shell = keys.cut_keys(shell)
    rep = keys.check_keys(shell, L.hardware())
    for n, c in keys.caps().items():
        cq.exporters.export(c, str(OUT / f'{n}.stl'), tolerance=.01, angularTolerance=.1)
    rep['print'] = {}
    for n, c in keys.print_caps().items():
        p = OUT / f'{n}_print.stl'; cq.exporters.export(c, str(p), tolerance=.01, angularTolerance=.1)
        r = rep['print'][n] = keys.check_print(trimesh.load(p))
        assert r['watertight'] and r['bodies'] == 1 and abs(r['z_min']) < 1e-4, r
        assert r['steep_overhang_area_mm2'] == 0 and all(b['span_mm'] <= 15 for b in r['bridges']), r
    rep['print_volume_total_cm3'] = round(sum(r['volume_cm3'] for r in rep['print'].values()), 4)
    (OUT / 'keys_report.json').write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1)); print('PASS')


if __name__ == '__main__':
    main()
