"""Build <out>/assembly_visual.glb: the case plus Atech's real, coloured module models for the FINAL landscape Meebo.
Modules are placed in the board frame with proper rotations (no mirroring, so labels/textures read correctly) and
translated so their bounds match meebo_layout.place(name) (the fit-check STL placement); then meebo_layout.LAND turns
everything landscape. Also writes <out>/label_anchors.json in the landscape frame.

  --case-dir DIR      where the case STLs live (default cad/out); also accepts landscape_*/cap_* names (cad/layouts/L3/out)
  --case-landscape    the case STLs are already landscape: do not apply LAND to them
  --out DIR           output directory (default cad/out)"""
import argparse, json, sys, warnings, numpy as np, trimesh
from pathlib import Path
HERE=Path(__file__).parent; sys.path.insert(0,str(HERE))
import meebo_layout as ML
REF=HERE.parent/'reference'
ap=argparse.ArgumentParser(); ap.add_argument('--case-dir',type=Path,default=HERE/'out'); ap.add_argument('--case-landscape',action='store_true')
ap.add_argument('--out',type=Path,default=HERE/'out'); a=ap.parse_args(); OUT=a.out; OUT.mkdir(parents=True,exist_ok=True)
GLB={'button_a':'button','button_b':'button','screen':'screen','microphone':'microphone','light':'led-grid','usb_c':'usb-c',
     'speaker':'speaker','temp_humidity':'temp-sensor','knob':'knob','motherboard':'frame-2'}
# proper rotations, native GLB -> board frame; each turns the module header toward the board centre
R_LEFT=[[0,0,1],[1,0,0],[0,1,0]]; R_RIGHT=[[0,0,-1],[-1,0,0],[0,1,0]]; R_TOP=[[1,0,0],[0,0,-1],[0,1,0]]; R_BOTTOM=[[-1,0,0],[0,0,1],[0,1,0]]
def rot(key):
    if key=='motherboard': return R_TOP
    col,row=ML.PORTS[ML.PLACEMENT[key][-1]]
    return R_LEFT if col==0 else R_RIGHT if col==40 else R_TOP if row==100 else R_BOTTOM
def M(rows,t=(0,0,0)): A=np.eye(4); A[:3,:3]=rows; A[:3,3]=t; return A
def solid(s): return trimesh.util.concatenate([q for q in s.dump() if q.extents.max()>=.01])  # skip zero-size placeholder quads
def place(key):
    """GLB scene in the board frame, bounds-matched to the fit-check STL placement."""
    s=trimesh.load(REF/'glb-decoded'/f'{GLB[key]}.glb'); s.apply_scale(1000); s.apply_transform(M(rot(key)))
    b=solid(s).bounds; ref=ML.place(key).bounds; t=ref[0]-b[0]
    if key=='knob':  # the knob STL is a different model overhanging ~1 mm on the header side: match the board's far edges, pins at datum-2.54
        t[:2]=ref[1][:2]-b[1][:2]; t[2]=ML.BOARD_DATUM-2.54-b[0][2]
    s.apply_translation(t); b=solid(s).bounds
    if key=='knob':
        err=max(np.abs(b[1][:2]-ref[1][:2]).max(),np.abs(b[:,:2].mean(0)-ML.KNOB_C).max())
    else:
        err=np.abs(b[:,:2]-ref[:,:2]).max()
    assert err<=.05,(key,b,ref)
    print(f'{key:14s} xy err {err:.3f}  z {b[0][2]:.2f}..{b[1][2]:.2f} (stl {ref[0][2]:.2f}..{ref[1][2]:.2f})')
    return s
LAND=ML.LAND
def land_pt(p): return (LAND@[*p,1])[:3].round(2).tolist()
scene=trimesh.Scene(); anchors={}
for key in GLB:
    s=place(key); b=solid(s).bounds
    anchors[key]=land_pt([30,74,b[1][2]] if key=='motherboard' else [*b[:,:2].mean(0),b[1][2]])
    s.apply_transform(LAND)
    for i,m in enumerate(s.dump()):
        if m.extents.max()<0.01: continue  # zero-size placeholder quads break quantization
        scene.add_geometry(m,node_name=f'{key}__{i}',geom_name=f'{key}__{i}')
anchors['reset']=land_pt([*ML.RESET_C,ML.FACE_OUT])
WARM,GRAPHITE=[226,222,214,255],[59,63,66,255]
CASE={'front_shell':(['front_shell','landscape_front_shell'],WARM),'back_plate':(['back_plate','landscape_back_plate'],WARM),
      'key_cap_left':(['key_cap_left','cap_left'],WARM),'key_cap_right':(['key_cap_right','cap_right'],WARM),
      'desk_stand_left':(['desk_stand_left'],GRAPHITE),'desk_stand_right':(['desk_stand_right'],GRAPHITE)}
for k,(names,c) in CASE.items():
    f=next((a.case_dir/f'{n}.stl' for n in names if (a.case_dir/f'{n}.stl').exists()),None)
    if f is None: warnings.warn(f'case part {k} not found in {a.case_dir} (tried {names}); skipped'); continue
    m=trimesh.load(f); m.update_faces(m.nondegenerate_faces(height=1e-4)); m.remove_unreferenced_vertices()
    m=trimesh.Trimesh(m.triangles.reshape(-1,3),np.arange(len(m.faces)*3).reshape(-1,3),process=False)  # unshared verts = flat shading
    if not a.case_landscape: m.apply_transform(LAND)
    m.visual.face_colors=c
    print(f'case {k:16s} {f.name}  bounds {m.bounds.round(1).tolist()}')
    scene.add_geometry(m,node_name=f'case__{k}',geom_name=f'case__{k}')
scene.export(OUT/'assembly_visual.glb',include_normals=True)
json.dump(anchors,open(OUT/'label_anchors.json','w'))
print('ok', (OUT/'assembly_visual.glb').stat().st_size)
