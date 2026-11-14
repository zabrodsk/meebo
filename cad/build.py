"""Meebo final: landscape, slim, speaker through the face. Millimetres.
Geometry is built and checked in the board frame (X right, Y up with port 1
top-left, Z toward the room); the product is used landscape, portrait top to the
left: landscape (X, Y) = (120 - y, x). See meebo_layout.py.
Use: lying flat on a desk, face up, no feet (the knob presses into the table).
Print budget: one box <= 4 h; the back is a closed 2 mm ribbed skin, the side
walls 2 mm, the face 2.2 mm (keys and art).
Run .venv/bin/python build.py. Reference files are never modified.
"""
import json, math, sys
import cadquery as cq
import trimesh
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from shapely.geometry import Point, box as sbox
from shapely.ops import unary_union
import meebo_layout as M
from meebo_layout import box, cyl, rrect, W, H, CX, CY, WALL, RADIUS, BACK, FACE_IN, FACE_OUT, SKIRT_Z, FIT_CLEARANCE, PLACEMENT, PORTS
from parts import knob, keys, sensors
sys.path.insert(0, str(M.ROOT / 'front-design'))
import front_art

KNOB_MODE = knob.KNOB_MODE   # 'round' (reference geometry) or 'square': the user's knob measurement decides
RETENTION_GAP = .4           # module roof travel before compliant bridge contact
SNAP_Y = [-5.5, 125.]
ROOT = M.ROOT
OUT = ROOT / 'out'; OUT.mkdir(exist_ok=True)
REND = OUT / 'renders'; REND.mkdir(exist_ok=True)

def mesh(shape):
 v,f=shape.val().tessellate(.035,.12)
 return trimesh.Trimesh(vertices=[p.toTuple() for p in v],faces=f,process=True)

hardware=M.hardware()

# ---------------- back plate: closed 2 mm ribbed skin (it rests on the desk) ----------------
back=rrect(CX,CY,W,H,RADIUS,0,BACK).faces("<Z").edges().chamfer(.4)
# Raised housing support springs (v8 datums: contact top Z8.5) and edge fences.
for x,y in [(26,30),(34,90)]:
 pad=box(x-1.5,y-7,7.4,3,14,.8).union(box(x-1.5,y-1,8.19,3,2,.31))
 for yy in [y-8,y+6]:pad=pad.union(box(x-1.5,yy,BACK,3,2,7.41-BACK))
 back=back.union(pad)
back=back.union(box(60+FIT_CLEARANCE,44,BACK,1.8,8,9-BACK))  # reset row: right-side locating face
back=back.union(box(2,-2.2,BACK,6,1.8,9-BACK)).union(box(2,120+FIT_CLEARANCE,BACK,14,1.8,9-BACK))
# Low cross ribs stiffen the skin; they stop short of the T&H pocket wall at X60.2.
RIB_H=2.5
BACK_RIBS=[(39.2,-6,1.6,130),(-6,59.2,64,1.6),(66,59.2,26,1.6)]
for x,y,dx,dy in BACK_RIBS:back=back.union(box(x,y,BACK,dx,dy,RIB_H))
back=knob.support_knob(back)

# ---------------- front shell ----------------
shell,_=M.bare_case()
# Side-wall snaps (v8): beams run along Y within the print layers; 45-degree ramps.
SNAP_DATA=[]
for side in [-1,1]:
 for y in SNAP_Y:
  def mirror(q):
   if y>100:q=q.mirror('XZ',basePointVector=(0,y+2,0))
   return q if side==-1 else q.mirror('YZ',basePointVector=(CX,0,0))
  for yy,zz,dy,dz in [(y-.8,4,21.6,.8),(y-.8,12,21.6,.8),(y-.8,4,.8,8.8)]:
   shell=shell.cut(mirror(box(-12.1,yy,zz,2.5,dy,dz)))
  shell=shell.cut(mirror(box(-10.8,y-1,BACK,5.,22,12.8-BACK)))
  hook=cq.Workplane('XZ',origin=(0,y+4,0)).polyline([(-10.8,5.5),(-9.5,6.8),(-9.5,7.6),(-10.8,7.6)]).close().extrude(4)
  shell=shell.union(mirror(hook))
  ledge=box(-10.3,y-.8,7.8,4.3,5.6,1.4)
  for yy in [y-.8,y+4]:ledge=ledge.union(box(-10.3,yy,BACK,4.3,.8,7.81-BACK))
  back=back.union(mirror(ledge))
  shell=shell.cut(mirror(box(-12.1,y-3.8,4.8,2.5,3,7.2)))
  SNAP_DATA.append({'side':side,'y':y,'beam_direction_y':-1 if y>100 else 1,'length_mm':20,'effective_length_mm':16,'thickness_mm':1.2,'width_mm':7.2,'release_mm':1.1,'engagement_mm':.8,'axial_play_mm':.2})

def window(cx,cy,w,h,flare=1.):
 """Straight window through the face, flaring 45 degrees over the outer `flare` mm."""
 t=box(cx-w/2,cy-h/2,FACE_IN-.5,w,h,WALL+1)
 c=(cq.Workplane('XY').workplane(offset=FACE_OUT-flare).center(cx,cy).rect(w,h)
  .workplane(offset=flare+.01).rect(w+2*flare+.02,h+2*flare+.02).loft())
 return t.union(c)
def slot(x,y,length,angle=0,z=FACE_IN-.5,depth=WALL+1):
 return cq.Workplane('XY').center(x,y).slot2D(length,2.,angle).extrude(depth).translate((0,0,z))

# Speaker through the face: 41.2 r2.1 opening, concentric with the measured r1.5
# housing corners (uniform 0.6 mm). A 1.2 mm skirt deepens the retaining walls to
# Z18.6, 0.6 above the 18.0 tops of the light and T&H beside it. The speaker
# fires straight into the room; no chamber.
sx,sy=M.SPEAKER_C;so,sr=M.SPEAKER_OPEN,M.SPEAKER_OPEN_R
shell=shell.union(rrect(sx,sy,so+2.4,so+2.4,sr+1.2,SKIRT_Z,FACE_IN-SKIRT_Z+.1)).cut(rrect(sx,sy,so,so,sr,SKIRT_Z-1,10))

# Display, ports 3-4, read landscape (160 x 80 upright). The face sits 1.8 above the
# factory rim, so the window opens 1 mm per side over the black rim (15.8 x 27.5)
# and flares 45 degrees to 17.8 x 29.5 at the face for wider viewing angles.
SCREEN_WINDOW_IN=(15.8,27.5)
scx,scy=M.SCREEN_C
shell=shell.cut(window(scx,scy,*SCREEN_WINDOW_IN))

# Microphone, ports 5-6: six 2 x 10 capsule slots over the marked lid, 0.6 above
# the 19.3 lid, framed. Opposite corner from the speaker (landscape bottom right).
mx,my=M.MIC_C
MIC_SLOTS=[(mx,my+dy) for dy in (-7,-4.2,-1.4,1.4,4.2,7)]
for x,y in MIC_SLOTS:shell=shell.cut(slot(x,y,10,0))
frame=cq.Workplane('XY').rect(15.4,19.4).extrude(.45).edges('|Z').fillet(2)
inner=cq.Workplane('XY').rect(14.2,18.2).extrude(.6).edges('|Z').fillet(1.4)
shell=shell.cut(frame.cut(inner).translate((mx,my,FACE_OUT-.4)))

# USB-C throat, port 8, 14 x 8.5 on the measured socket; exits landscape right.
USB_Z=M.USB_Z
shell=shell.cut(box(23,-19,USB_Z-4.25,14,5,8.5))
shell=shell.cut(cq.Workplane('XZ',origin=(30,-18.01,USB_Z)).rect(16,10.5).workplane(offset=-1.01).rect(14,8.5).loft())
# Reset service bore on the centre PCB (port 12 has no module).
shell=shell.cut(cyl(*M.RESET_C,FACE_IN-1,M.RESET_R,6))

shell=sensors.cut_light(shell)
shell=sensors.cut_th(shell)
shell=knob.cut_knob(shell,KNOB_MODE)
shell=keys.cut_keys(shell)

# Printed spring bridges (v8): both ends on the face, 12 mm clear span, 0.8 mm leaf,
# 0.3 mm nub. Under the slim face they fit only over roofs at or below Z18.1.
RETENTION=[]
def roof_bridge(name,x,y,roof,gap,along_x=False,width=1.2):
 global shell
 bottom=roof+gap
 assert bottom+.3+.8+.15<=FACE_IN+1e-6,(name,'bridge does not fit under the face')
 leaf=box(x-width/2,y-7,bottom+.3,width,14,.8)
 for yy in [y-8,y+6]:leaf=leaf.union(box(x-width/2,yy,bottom+.3,width,2,FACE_IN-bottom-.3+.01))
 leaf=leaf.union(box(x-width/2,y-1,bottom,width,2,.31))
 if along_x:leaf=leaf.rotate((x,y,0),(x,y,1),90)
 shell=shell.union(leaf)
 RETENTION.append({'module':name,'x':x,'y':y,'roof_z_mm':roof,'gap_mm':gap,'span_mm':12.,'thickness_mm':.8,'working_deflection_mm':.15,'along_x':along_x,'width_mm':width,'support_y_mm':[y-6,y+6]})
board_roof=15.5009  # GLB housing roof at the lands (STL omits it); verification re-measures
for x,y in [(26,30),(34,90)]:roof_bridge('motherboard',x,y,board_roof,0.)
# Screen: on the black rim band above the panel, outside the window.
roof_bridge('screen',10.,77.,18.1,RETENTION_GAP,True,1.2)
for r in [*sensors.RETENTION,*getattr(knob,'RETENTION',[])]:roof_bridge(r['module'],r['x'],r['y'],r['roof_z_mm'],r['gap_mm'],r['along_x'],r['width_mm'])
# Rigid capture where no bridge fits under Z19.9.
CAPTURE={'microphone':'face 0.6 mm above the lid + -X stop','usb_c':'face 1.24 mm above + -Y stop',
 'button_a':'key-cap stop feet 0.5 mm + -X stop','button_b':'key-cap stop feet 0.5 mm + -X stop',
 'speaker':'41.2 opening walls, 0.6 mm (unplugs +X into the wall)','knob':'parts/knob.py'}

# Extraction stops obstruct each module's unplug direction within 1 mm.
MODULE_STOPS=[]
for name in ['screen','microphone','button_a','button_b','usb_c']:
 b=hardware[name].bounds
 if name=='usb_c':stop=(20.5,float(b[0,1])-.4-1.2,16.5,2,1.2,FACE_IN-16.5)
 else:stop=(float(b[0,0])-.4-1.2,float(b.mean(0)[1])-2,float(b[1,2])-1,1.2,4,FACE_IN-float(b[1,2])+1)
 shell=shell.union(box(*stop));MODULE_STOPS.append({'module':name,'box':stop})
for s in [*sensors.STOPS,*getattr(knob,'STOPS',[])]:
 shell=shell.union(box(*s['box']));MODULE_STOPS.append(s)

# Front art (landscape layout, cut in the board frame), checked on the uncut shell.
art_report,shell=front_art.run_checks(shell,FACE_OUT,knob_mode=KNOB_MODE)
(OUT/'front_art_report.json').write_text(json.dumps(art_report,indent=1))

# Snap coupon (v8): one real beam and ledge.
coupon_shell=shell.intersect(box(-13,-10,0,9,29,15)).union(box(-12,15,BACK,2.,4,13-BACK))
coupon_back=back.intersect(box(-13,-10,0,10,29,12))
parts={'front_shell':shell,'back_plate':back,**keys.caps()}
coupons={'snap_coupon_shell':coupon_shell,'snap_coupon_back':coupon_back,**knob.knob_coupon()}

# ---------------- export ----------------
meshes={}
assembly=cq.Assembly(name='meebo');land=cq.Assembly(name='meebo_landscape')
for n,s in {**parts,**coupons}.items():
 assert len(s.solids().vals())==1,(n,'disconnected solids')
 cq.exporters.export(s,str(OUT/f'{n}.step'))
 cq.exporters.export(s,str(OUT/f'{n}.stl'),tolerance=.035,angularTolerance=.12)
 m=trimesh.load(OUT/f'{n}.stl');m.update_faces(m.nondegenerate_faces());m.remove_unreferenced_vertices();m.export(OUT/f'{n}.stl');meshes[n]=m
 if n in parts:
  assembly.add(s,name=n);land.add(s.rotate((0,0,0),(0,0,1),90).translate((120,0,0)),name=n)
assembly.save(str(OUT/'meebo.step'));land.save(str(OUT/'meebo_landscape.step'))
# Print-oriented meshes, each at Z0. Caps and feet come pre-oriented from their modules.
printed={}
for n,s in keys.print_caps().items():
 q=mesh(s if isinstance(s,cq.Workplane) else cq.Workplane('XY').newObject([s]));printed[n]=q
for n,m in meshes.items():
 if n in printed:p=printed[n]
 else:
  p=m.copy()
  if n in ['front_shell','knob_coupon_face']:p.apply_transform(trimesh.transformations.rotation_matrix(math.pi,[1,0,0]))
  if n=='snap_coupon_shell':p.apply_transform(trimesh.transformations.rotation_matrix(-math.pi/2,[0,1,0]))
 p.apply_translation(-p.bounds[0]);p.export(OUT/f'{n}_print.stl')
for n,m in hardware.items():m.export(OUT/f'reference_placed_{n}.stl')
# One-file deliverable: every part of one box, print-oriented and arranged on a
# 250 x 210 plate (fits Core One, MK4, P1S/P2S and most 220+ beds). Shell and back
# side by side, small parts on a shelf above them; 5 mm gaps.
PLATE=(250.,210.);GAP=5.
plate=[];x=y=0.;placed={}
for n in ['front_shell','back_plate']:
 m=trimesh.load(OUT/f'{n}_print.stl')
 if m.extents[0]>m.extents[1]:m.apply_transform(trimesh.transformations.rotation_matrix(math.pi/2,[0,0,1]))
 m.apply_translation([x,0,0]-m.bounds[0]);x+=m.extents[0]+GAP;y=max(y,m.extents[1]);plate.append(m);placed[n]=m.bounds[:,:2].tolist()
sx,sy,row=0.,y+GAP,0.
for n in [k for k in parts if k not in placed]:
 m=trimesh.load(OUT/f'{n}_print.stl')
 if m.extents[0]<m.extents[1]:m.apply_transform(trimesh.transformations.rotation_matrix(math.pi/2,[0,0,1]))
 if sx+m.extents[0]>PLATE[0]:sx,sy,row=0.,sy+row+GAP,0.
 m.apply_translation([sx,sy,0]-m.bounds[0]);sx+=m.extents[0]+GAP;row=max(row,m.extents[1]);plate.append(m);placed[n]=m.bounds[:,:2].tolist()
plate=trimesh.util.concatenate(plate);plate.export(OUT/'meebo_all_parts_plate.stl')
PLATE_REPORT={'file':'meebo_all_parts_plate.stl','extent_mm':[round(v,1) for v in plate.extents[:2]],'fits_250x210':bool(plate.extents[0]<=PLATE[0] and plate.extents[1]<=PLATE[1]),'parts':placed}
print('plate',PLATE_REPORT['extent_mm'],'fits 250x210:',PLATE_REPORT['fits_250x210'],flush=True)
colors={'front_shell':[226,222,214,255],'back_plate':[226,222,214,255],'key_cap_left':[240,238,232,255],'key_cap_right':[240,238,232,255],'table':[231,229,221,255]}
scene=trimesh.Scene()
for n,m in {**{k:v for k,v in meshes.items() if k in parts},**hardware}.items():
 m=m.copy();m.apply_transform(M.LAND);m.visual.face_colors=colors.get(n,[45,50,54,255]);scene.add_geometry(m,node_name=n,geom_name=n)
scene.export(OUT/'assembly_fit.glb')

PLA=1.24  # g/cm3; PLA is the only filament available
volumes={n:round(float(meshes[n].volume)/1000,3) for n in meshes}
budget={'per_part_cm3':volumes,'set_cm3':round(sum(v for n,v in volumes.items() if n in parts),3),
 'set_mass_g_PLA':round(sum(v for n,v in volumes.items() if n in parts)*PLA,1),'time_limit_h':4.}
layout={'version':'final','orientation':'landscape; portrait top points left; landscape (X,Y) = (120 - y, x)',
 'land_matrix':M.LAND.tolist(),'case_mm':[W,H,FACE_OUT],'case_landscape_mm':[H,W,FACE_OUT],'face_in_z_mm':FACE_IN,'case_center_mm':[CX,CY],
 'walls_mm':{'face':WALL,'side':M.SIDE_WALL,'back_skin':BACK},
 'printed_parts':list(parts),'coupons':list(coupons),'snaps':SNAP_DATA,'retention':RETENTION,'rigid_capture':CAPTURE,'module_stops':MODULE_STOPS,
 'port_map':{k:list(v) for k,v in PLACEMENT.items()},'ports':PORTS,'unplug':M.UNPLUG,'hardware_bounds':{n:m.bounds.tolist() for n,m in hardware.items()},
 'speaker':{'center_mm':M.SPEAKER_C,'opening_mm':so,'opening_r_mm':sr,'skirt_z_mm':SKIRT_Z,'native_stl_height_correction_mm':-26.8},
 'screen':{'center_mm':M.SCREEN_C,'window_mm':M.SCREEN_WIN,'window_in_mm':SCREEN_WINDOW_IN,'window_face_mm':[SCREEN_WINDOW_IN[0]+2,SCREEN_WINDOW_IN[1]+2],'active_area_mm':[12.80019,24.49854],'panel_z_mm':M.SCREEN_PANEL_Z,'rim_z_mm':M.SCREEN_RIM_Z,'face_in_z_mm':FACE_IN},
 'microphone':{'grille_center_mm':[mx,my],'slots':MIC_SLOTS},'reset_mm':[*M.RESET_C,M.RESET_R],
 'back':{'skin_mm':BACK,'closed':True,'ribs':BACK_RIBS,'rib_height_mm':RIB_H},'knob_mode':KNOB_MODE,
 'stand':{'mode':'lying flat on the desk, face up, no feet','desk_matrix':np.eye(4).tolist()},'edge':{'radius_mm':M.EDGE_R,'maximum_overhang_deg':45},
 'print_budget':budget,'plate':PLATE_REPORT}
(OUT/'layout.json').write_text(json.dumps(layout,indent=1))
print('CAD exports complete',json.dumps(budget),flush=True)

# ---------------- matplotlib renders (landscape) ----------------
def render(name,items,elev=90,azim=-90,title=None):
 # Orthographic CPU z-buffer of the exported meshes.
 triangles=[];cols=[]
 for n,m in items:
  triangles.extend(m.triangles);cols.extend(np.tile(np.array(colors.get(n,[45,50,54,255]))[:3]/255,(len(m.faces),1)))
 tri=np.array(triangles);cols=np.array(cols)
 el,az=np.deg2rad([elev,azim]);eye=np.array([np.cos(el)*np.cos(az),np.cos(el)*np.sin(az),np.sin(el)])
 right=np.array([-np.sin(az),np.cos(az),0]);up=np.cross(eye,right)
 proj=tri@np.array([right,up,eye]).T
 lo=proj[:,:,:2].min((0,1));hi=proj[:,:,:2].max((0,1));centre=(lo+hi)/2
 width,height=1400,1100;scale=min((width-100)/(hi[0]-lo[0]),(height-160)/(hi[1]-lo[1]))
 proj[:,:,0]=(proj[:,:,0]-centre[0])*scale+width/2;proj[:,:,1]=height/2-(proj[:,:,1]-centre[1])*scale
 pixels=np.ones((height,width,3))*np.array([247,245,239])/255;depth=np.full((height,width),-np.inf)
 normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-12)
 shades=.58+.42*np.abs(normals@np.array([.3,-.4,.86]))
 for t,c,shade in zip(proj,cols,shades):
  xmin=max(0,int(np.floor(t[:,0].min())));xmax=min(width-1,int(np.ceil(t[:,0].max())))
  ymin=max(0,int(np.floor(t[:,1].min())));ymax=min(height-1,int(np.ceil(t[:,1].max())))
  den=(t[1,1]-t[2,1])*(t[0,0]-t[2,0])+(t[2,0]-t[1,0])*(t[0,1]-t[2,1])
  if abs(den)<1e-9 or xmax<xmin or ymax<ymin:continue
  yy,xx=np.mgrid[ymin:ymax+1,xmin:xmax+1];xx=xx+.5;yy=yy+.5
  aa=((t[1,1]-t[2,1])*(xx-t[2,0])+(t[2,0]-t[1,0])*(yy-t[2,1]))/den
  bb=((t[2,1]-t[0,1])*(xx-t[2,0])+(t[0,0]-t[2,0])*(yy-t[2,1]))/den;cc=1-aa-bb
  z=aa*t[0,2]+bb*t[1,2]+cc*t[2,2];region=depth[ymin:ymax+1,xmin:xmax+1]
  mask=(aa>=-1e-8)&(bb>=-1e-8)&(cc>=-1e-8)&(z>region)
  region[mask]=z[mask];pixels[ymin:ymax+1,xmin:xmax+1][mask]=c*shade
 fig,ax=plt.subplots(figsize=(12,9.4),facecolor='#f7f5ef');ax.imshow(pixels);ax.axis('off');ax.set_title('Meebo · '+(title or name.replace('_',' ')),fontsize=17)
 fig.tight_layout();fig.savefig(REND/f'{name}.png',dpi=130);plt.close(fig)
def L(m,extra=None):
 q=m.copy();q.apply_transform(M.LAND)
 if extra is not None:q.apply_transform(np.asarray(extra))
 return q
for p in REND.glob('*.png'):p.unlink()   # v9 portrait renders do not apply
case_parts={k:v for k,v in meshes.items() if k in parts}
render('front_view',[(n,L(m)) for n,m in {**hardware,**case_parts}.items()],title='front, landscape')
render('back_view',[(n,L(m)) for n,m in case_parts.items()],-90,90,'back: closed 2 mm ribbed skin (rests on the desk)')
render('exploded_isometric',[(n,L(m,trimesh.transformations.translation_matrix([0,0,60 if n=='front_shell' else 75 if n.startswith('key_cap') else -30 if n=='back_plate' else 0]))) for n,m in {**case_parts,**hardware}.items()],48,-65)
table=trimesh.creation.box([220,170,1]);table.apply_translation([60,45,-.5])
render('desk_view',[('table',table)]+[(n,L(m)) for n,m in {**hardware,**case_parts}.items()],38,-70,'lying flat on the desk')
import render_sections
import check_fit
report=check_fit.run()
import verify_v8
verify_v8.render_snap_section()
(OUT/'manifest.txt').write_text('\n'.join(str(p.relative_to(ROOT)) for p in sorted(OUT.rglob('*')) if p.is_file() and not any(q.startswith('v') and q[1:].isdigit() for q in p.relative_to(OUT).parts[:-1]))+'\n')
print('PASS final: enclosure, parts, coupons and checks; set %.1f cm3 (%.0f g PLA). UNVERIFIED: physical fit, print time on hardware, knob height (KNOB_MODE=%s).'%(budget['set_cm3'],budget['set_mass_g_PLA'],KNOB_MODE),flush=True)
