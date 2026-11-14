#!/usr/bin/env python3
"""Slice Meebo plates and individual parts with PrusaSlicer's own estimates."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import numpy as np
import trimesh
from plate_png import render_plate

ROOT = Path(__file__).resolve().parent
CAD = ROOT.parent
CLI = '/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer'
BEDS = {'p1s': (256, 256), 'coreone': (250, 220), 'mk4s': (250, 210)}
NAMES = ['front_shell', 'back_plate', 'key_cap_left', 'key_cap_right']  # flat on the desk: no feet


def run(cmd):
    result = subprocess.run(list(map(str, cmd)), text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout + result.stderr


def load(path):
    mesh = trimesh.load_mesh(path)
    mesh.apply_translation(-mesh.bounds[0])
    return mesh


def proxies():
    folder = ROOT / '_proxy'
    folder.mkdir(exist_ok=True)
    result = []
    for name, source in zip(NAMES[:4], ['landscape_front_shell', 'landscape_back_plate', 'cap_left', 'cap_right']):
        mesh = load(CAD / 'layouts/L3/out' / (source + '.stl'))
        if name == 'front_shell':
            mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
        mesh.apply_translation(-mesh.bounds[0])
        dest = folder / (name + '_print.stl')
        mesh.export(dest)
        result.append(dest)
    # Feet have no L3 equivalents. Use the current print-oriented feet explicitly.
    result += [CAD / 'out' / (n + '_print.stl') for n in NAMES[4:]]
    return result


def pack(parts, bed):
    """Find a rectangular footprint layout with 2 mm edge margin and 3 mm gaps.

    Exhaustive part ordering and quarter-turns; candidate positions are edges
    of placed rectangles. Failure is conservative, not a proof of impossibility.
    """
    sizes = [tuple(p['mesh'].extents[:2]) for p in parts]
    def search(remaining, placed):
        if not remaining:
            return placed
        xs = sorted({2.0} | {x+w+3 for _,x,y,w,h,r in placed})
        ys = sorted({2.0} | {y+h+3 for _,x,y,w,h,r in placed})
        seen = set()
        for i in remaining:
            if sizes[i] in seen:
                continue
            seen.add(sizes[i])
            for rot in (False, True):
                w,h = sizes[i][::-1] if rot else sizes[i]
                for y in ys:
                    for x in xs:
                        if x+w > bed[0]-2+1e-6 or y+h > bed[1]-2+1e-6:
                            continue
                        if any(x < a+c+3-1e-6 and x+w+3 > a+1e-6 and y < b+d+3-1e-6 and y+h+3 > b+1e-6 for _,a,b,c,d,_ in placed):
                            continue
                        found = search([j for j in remaining if j != i], placed+[(i,x,y,w,h,rot)])
                        if found is not None:
                            return found
        return None
    return search(sorted(range(len(parts)), key=lambda i: -np.prod(sizes[i])), [])


def estimates(gcode):
    text = gcode.read_text(errors='replace')
    time = re.search(r'; estimated printing time \(normal mode\) = ([^\n]+)', text)
    grams = re.search(r'; filament used \[g\] = ([0-9.]+)', text)
    if not time or not grams:
        raise RuntimeError('Missing slicer time/weight metadata: ' + str(gcode))
    seconds = sum(float(n)*{'d':86400,'h':3600,'m':60,'s':1}[unit] for n,unit in re.findall(r'([0-9.]+)\s*([dhms])', time[1]))
    return {'time_s': seconds, 'time': time[1].strip(), 'grams': float(grams[1])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--printer', choices=[*BEDS, 'all'], default='all')
    parser.add_argument('--layer', type=float, default=0.20, help='layer height for the one-plate slice')
    parser.add_argument('--files', nargs='+', type=Path)
    parser.add_argument('--coupons', action='store_true')
    parser.add_argument('--proxies', action='store_true', help='Force L3 shell/back/caps proxies, retaining current feet')
    args = parser.parse_args()
    out = ROOT / 'out'
    out.mkdir(exist_ok=True)
    help_text = run([CLI, '--help'])
    report = {'slicer': help_text.splitlines()[0], 'proxy': args.proxies or not (CAD/'out/front_shell_print.stl').exists(),
              'cli_limitation': 'No direct per-object layer-height or --arrange flag. Mixed heights use two plates. --merge arranges unless --dont-arrange is supplied.',
              'fit_method': 'Conservative rectangular packing, 2 mm bed margins, 3 mm inter-part clearance; failed search does not prove polygon packing impossible.', 'printers': {}}
    files = args.files or (proxies() if report['proxy'] else [CAD/'out'/(n+'_print.stl') for n in NAMES])
    if args.coupons:
        files += sorted((CAD/'out').glob('*coupon*_print.stl'))
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        parser.error('Missing inputs: '+', '.join(missing)+'. Use --proxies for the L3 test set.')
    parts = [{'name': p.stem.removesuffix('_print'), 'source': str(p.resolve()), 'mesh': load(p)} for p in files]
    report['inputs'] = [{**{k:v for k,v in p.items() if k != 'mesh'}, 'extents_mm':p['mesh'].extents.tolist()} for p in parts]
    for printer in (BEDS if args.printer == 'all' else [args.printer]):
        bed = BEDS[printer]
        folder = out/printer
        folder.mkdir(exist_ok=True)
        configs = [ROOT/'profiles'/('base_mk4s.ini' if printer == 'mk4s' else 'base_coreone.ini')]
        if printer == 'p1s':
            configs.append(ROOT/'profiles/printer_p1s.ini')
        configs.append(ROOT/'profiles/meebo_common.ini')
        base = [CLI, '--threads', '4']
        for config in configs:
            base += ['--load', str(config)]
        if printer == 'p1s':
            base += ['--layer-gcode', 'G92 E0']
        pr = {'bed':bed, 'profiles':list(map(str,configs)), 'per_part': [], 'plates': []}
        report['printers'][printer] = pr
        def slice_plate(selected, height, tag, individual=False):
            layout = pack(selected, bed)
            plate = {'title': printer+' '+tag, 'bed':bed, 'margin':2, 'fits':layout is not None, 'layer_height':height, 'parts':[]}
            if layout is None:
                plate['parts'] = [{'name':p['name'], 'placed':False} for p in selected]
            else:
                meshes = []
                for i,x,y,w,h,rot in layout:
                    p = selected[i]
                    mesh = p['mesh'].copy()
                    if rot:
                        mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi/2,[0,0,1]))
                    mesh.apply_translation(-mesh.bounds[0]+[x,y,0])
                    meshes.append(mesh)
                    plate['parts'].append({'name':p['name'], 'layer_height':height, 'polygons':[[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]], 'rotation_z':90 if rot else 0})
                stl = folder/(tag+'.stl')
                trimesh.util.concatenate(meshes).export(stl)
                gcode = folder/(tag+'.gcode')
                cmd = base+['--layer-height',str(height),'--export-gcode','--dont-arrange','--center',f'{bed[0]/2},{bed[1]/2}','--output',str(gcode),str(stl)]
                gcode.unlink(missing_ok=True)
                log = run(cmd)
                (folder/(tag+'.log')).write_text(log)
                plate.update(estimates(gcode))
                plate['within_4h'] = plate['time_s'] <= 14400
                plate['within_3_5h'] = plate['time_s'] <= 12600
                plate['gcode'] = str(gcode)
                plate['command'] = cmd
                # --center translates the full merged layout; reflect that in PNG.
                dx = bed[0]/2-(min(t[1] for t in layout)+max(t[1]+t[3] for t in layout))/2
                dy = bed[1]/2-(min(t[2] for t in layout)+max(t[2]+t[4] for t in layout))/2
                for p in plate['parts']:
                    for ring in p['polygons']:
                        for point in ring:
                            point[0] += dx; point[1] += dy
            if not individual:
                plate['png'] = str(folder/(tag+'.png'))
                render_plate(plate, plate['png'])
            return plate
        for p in parts:
            heights = [0.20,0.28] if any(s in p['name'] for s in ('back','stand','foot','feet')) else [0.20]
            for h in heights:
                one = slice_plate([p],h,p['name']+'_'+str(h),True)
                pr['per_part'].append({'name':p['name'],'layer_height':h, **{k:one[k] for k in ('fits','time_s','grams') if k in one}})
        pr['plates'].append(slice_plate(parts,args.layer,'all_%03d'%round(args.layer*100)))
        fine = [p for p in parts if not any(s in p['name'] for s in ('back','stand','foot','feet'))]
        fine_names = {p['name'] for p in fine}
        coarse = [p for p in parts if p['name'] not in fine_names]
        for selected,h,tag in [(fine,0.20,'shell_caps_020'),(coarse,0.28,'back_feet_028')]:
            if selected:
                pr['plates'].append(slice_plate(selected,h,tag))
        split = pr['plates'][1:]
        if all('time_s' in p for p in split):
            total = sum(p['time_s'] for p in split)
            pr['two_plate_serial'] = {'time_s':total,'grams':sum(p['grams'] for p in split),'within_4h':total<=14400,'within_3_5h':total<=12600}
            pr['two_printer_parallel'] = {'plate_times_s':[p['time_s'] for p in split], 'elapsed_s':max(p['time_s'] for p in split),'grams':sum(p['grams'] for p in split)}
        candidates = [p for p in [pr['plates'][0],pr.get('two_plate_serial',{})] if 'time_s' in p]
        pr['recommended'] = min(candidates,key=lambda p:p['time_s']) if candidates else None
        print(printer, json.dumps({'plates':[{k:p[k] for k in ('title','fits','time_s','grams') if k in p} for p in pr['plates']], 'serial':pr.get('two_plate_serial')}), flush=True)
        (out/'slice_report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    main()
