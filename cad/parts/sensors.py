"""Meebo sensors: Light Grid window (port 7) and T&H pocket (port 11). Board frame, mm, Z toward the room.

Light (3 x 3 WS2812, LED plane Z13.6, diffuser/frame top Z18.0, unplugs +Y)
  face  window = FOOTPRINTS['light'] X20.6-38.6, Y99-121 (1.8 land to the key bezel r8.8).
  well  through the 2.2 face only, bottom at FACE_IN: X21.3-38.6, Y101.05-120.1. The speaker
        side is straight at X38.6 down through the skirt, so the web to the 41.2 opening is
        0.8 at every Z. The other three sides flare toward the room (16, 43, 22 deg off
        vertical): each bottom edge is set by what hangs under it (-Y spring bridge, +Y stop)
        or, at -X, by not shading the outer LED column more than the face edge does.
  stop  +Y, 0.4 off the module end, Z16.5-19.9; bridge on the -Y rim (header end), along X.
T&H (AHT20 under a 5 x 5 lid opening at (50, 70), lid Z18.0, unplugs +X)
  pocket  -X baffle X38.85-39.85 and -Y baffle Y58.85-59.85 (1.0), each 0.4 off the module.
          Over the ESP32 frame housing (GLB roof Z15.5, 45 deg edge X39.0-39.9) their bottoms
          follow the housing 0.4 clear; over the empty reset cell the -Y baffle drops to Z13.3.
          +X wall X60.4-61.6 (1.2) from the back skin (Z2.0) to the face; it is also the +X stop.
          The speaker skirt (Y78.2) closes +Y. Room air enters only through six 2 x 14 face slots.
  side vents  none: the nearest case side wall is ~38 mm beyond the pocket (X100 inside).
  bridge  along Y on the lid at X41.6, outside the slots.
The straight sensor-to-ESP32 line runs inside the module's own wall and the ESP32 housing; no
printed wall can reach it inside the 0.4 clearances, so check_sensors also casts from the lid
opening (the only air inlet) and requires the shell alone to block those rays.
"""
import math
import numpy as np
import cadquery as cq
import trimesh
from shapely.geometry import Point, Polygon, box as sbox
import meebo_layout as L
from meebo_layout import box, FACE_IN, FACE_OUT, WALL, BACK, SKIRT_Z

GAP=.4
# ---------------- light grid, port 7 ----------------
LIGHT_FACE=L.FOOTPRINTS['light']          # (20.6, 99, 38.6, 121) at FACE_OUT
LIGHT_WELL=(21.3,101.05,38.6,120.1)        # at FACE_IN
LED_AREA=(21.5,101.5,38.5,118.5)           # 3 x 3 dies, 4 x 4 each
LIGHT_STOP=(26.,119.75+GAP,16.5,8.,1.2,FACE_IN-16.5+.01)
# ---------------- T&H, port 11 ----------------
HOUSING_ROOF,HOUSING_EDGE=15.5009,39.  # ESP32 frame (frame-2.glb): roof to X39.0, 45 deg down to X39.9
def _hb(x):return HOUSING_ROOF+GAP*math.sqrt(2)-(x-HOUSING_EDGE)   # 0.4 off the 45 deg edge
XB,YB,XW=40.25-GAP,60.25-GAP,59.75+.65    # -X baffle face, -Y baffle face, +X wall face (X60.4)
XC=HOUSING_EDGE+(_hb(HOUSING_EDGE)-HOUSING_ROOF-GAP)  # where the 0.4 roof offset meets the edge offset
RESET_Z=13.3                              # -Y baffle bottom over the reset cell (frame Z11.0, STL Z12.6)
TH_X0=XB+.6                               # -Y baffle steps down 0.45 past the housing wall (X40.0)
TH_SLOTS=[(50.,y) for y in (63.,65.8,68.6,71.4,74.2,77.)]; TH_SLOT_L=14.
TH_STOP=(XW,67.75,16.5,1.2,4.,FACE_IN-16.5+.01)   # inside the +X wall; v8 form, recorded by build.py
BACK_KEEP=(38.6,58.6,61.8,79.6)

RETENTION=[{'module':'light','x':30.,'y':100.4,'roof_z_mm':18.,'gap_mm':GAP,'along_x':True,'width_mm':1.2},
 {'module':'temp_humidity','x':41.6,'y':70.,'roof_z_mm':18.,'gap_mm':GAP,'along_x':False,'width_mm':1.2}]
STOPS=[{'module':'light','box':LIGHT_STOP},{'module':'temp_humidity','box':TH_STOP}]

def _poly(pts,d):
 w=cq.Wire.makePolygon([cq.Vector(*p) for p in pts],close=True)
 return cq.Workplane('XY').newObject([cq.Solid.extrudeLinear(cq.Face.makeFromWires(w),cq.Vector(*d))])
def _rect(r,z):
 x0,y0,x1,y1=r;return cq.Wire.makePolygon([cq.Vector(x0,y0,z),cq.Vector(x1,y0,z),cq.Vector(x1,y1,z),cq.Vector(x0,y1,z)],close=True)

def light_well():
 """Flared well: bottom rectangle at FACE_IN, footprint at FACE_OUT, extrapolated 0.3 beyond;
 straight below FACE_IN through the speaker skirt (SKIRT_Z)."""
 e=.3;top=[f+(f-b)*e/WALL for f,b in zip(LIGHT_FACE,LIGHT_WELL)]
 loft=cq.Workplane('XY').newObject([cq.Solid.makeLoft([_rect(LIGHT_WELL,FACE_IN),_rect(top,FACE_OUT+e)],True)])
 x0,y0,x1,y1=LIGHT_WELL
 return loft.union(box(x0,y0,SKIRT_Z-1,x1-x0,y1-y0,FACE_IN-SKIRT_Z+1.001))

def cut_light(shell):
 return shell.cut(light_well())

def th_walls():
 t=FACE_IN+.01
 xb=_poly([(XB-1,YB-1,t),(XB,YB-1,t),(XB,YB-1,_hb(XB)),(XC,YB-1,HOUSING_ROOF+GAP),(XB-1,YB-1,HOUSING_ROOF+GAP)],(0,79.4-YB+1,0))
 yb=_poly([(XB-1,YB-1,t),(XW+1.2,YB-1,t),(XW+1.2,YB-1,RESET_Z),(TH_X0,YB-1,RESET_Z),(TH_X0,YB-1,_hb(TH_X0)),
  (XC,YB-1,HOUSING_ROOF+GAP),(XB-1,YB-1,HOUSING_ROOF+GAP)],(0,1.,0))
 xw=box(XW,YB-1,BACK,1.2,79.4-YB+1,t-BACK)
 return xb.union(yb).union(xw)

def th_slots():
 s=None
 for x,y in TH_SLOTS:
  q=cq.Workplane('XY').center(x,y).slot2D(TH_SLOT_L,2.,0).extrude(WALL+1).translate((0,0,FACE_IN-.5))
  s=q if s is None else s.union(q)
 return s

def cut_th(shell):
 return shell.union(th_walls()).cut(th_slots())

def bridge(r):
 """Same solid as build.py roof_bridge (v8)."""
 x,y,w=r['x'],r['y'],r['width_mm'];bottom=r['roof_z_mm']+r['gap_mm']
 leaf=box(x-w/2,y-7,bottom+.3,w,14,.8)
 for yy in [y-8,y+6]:leaf=leaf.union(box(x-w/2,yy,bottom+.3,w,2,FACE_IN-bottom-.3+.01))
 leaf=leaf.union(box(x-w/2,y-1,bottom,w,2,.31))
 return leaf.rotate((x,y,0),(x,y,1),90) if r['along_x'] else leaf

def with_extras(shell):
 for s in STOPS:shell=shell.union(box(*s['box']))
 for r in RETENTION:shell=shell.union(bridge(r))
 return shell

# ---------------- checks ----------------
def _mesh(s):
 v,f=s.val().tessellate(.035,.12)
 return trimesh.Trimesh(vertices=[p.toTuple() for p in v],faces=f,process=True)
def _hull(m):
 h=m.convex_hull
 f=[cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*p) for p in t],close=True)) for t in h.triangles]
 return cq.Workplane('XY').newObject([cq.Solid.makeSolid(cq.Shell.makeShell(f))])
def _bbox(m):
 (x0,y0,z0),(x1,y1,z1)=m.bounds;return box(x0,y0,z0,x1-x0,y1-y0,z1-z0)
def _vol(a,b):
 return round(sum(s.Volume() for s in a.intersect(b).solids().vals()),4)
def _dist(a,b):
 return round(a.val().distance(b.val()),4)
def frame():
 """ESP32 frame housing (GLB); the motherboard STL omits its roof."""
 m=trimesh.load(L.REF/'glb-decoded/frame-2.glb').to_geometry();m.apply_scale(1000)
 A=np.eye(4);A[:3,:3]=[[1,0,0],[0,0,-1],[0,1,0]];A[:3,3]=[30,60,8.5];m.apply_transform(A);return m

def _sampled_clearance(feat,hw,lo,hi,n=30000):
 """Min distance between the feature mesh and a hardware mesh inside the box lo..hi:
 hardware vertices + dense samples to the feature surface (signed: inside = negative),
 and feature vertices + samples to the hardware surface."""
 keep=np.all((hw.triangles_center>lo)&(hw.triangles_center<hi),axis=1)
 if not keep.any():return None
 h=hw.submesh([np.where(keep)[0]],append=True)
 p=np.vstack([h.vertices,trimesh.sample.sample_surface(h,n,seed=1)[0]])
 d1=-trimesh.proximity.signed_distance(feat,p)
 k=np.all((feat.triangles_center>lo)&(feat.triangles_center<hi),axis=1)
 f=feat.submesh([np.where(k)[0]],append=True)
 q=np.vstack([f.vertices,trimesh.sample.sample_surface(f,n,seed=2)[0]])
 d2=trimesh.proximity.closest_point(h,q)[1]
 return round(float(min(d1.min(),d2.min())),3)

def _section_holes(m,z):
 s=m.section(plane_origin=[0,0,z],plane_normal=[0,0,1])
 polys=[Polygon(e[:,:2]) for e in s.discrete if len(e)>3]
 return [p for p in polys if p.is_valid and p.area>.5]

def check_sensors(shell,hardware):
 hw=hardware;full=with_extras(shell);R={}
 LREG,TREG=(18.9,98.5,0,21.6,24.5,30),(38.,58.,0,24.5,21.6,30)
 lf,tf=full.intersect(box(*LREG)),full.intersect(box(*TREG));feat=lf.union(tf)
 # 1. module envelopes: bbox, hull for T&H; motherboard and ESP32 frame by mesh clearance
 # (speaker by hull too: its bbox corners sit in the core r2.1 opening corners, 0.0016 mm3 each, before any sensor cut)
 env={n:(_hull(hw[n]) if n in ('temp_humidity','speaker') else _bbox(hw[n])) for n in L.PLACEMENT}
 R['interference_mm3']={n:_vol(feat,e) for n,e in env.items()}
 assert all(v==0 for v in R['interference_mm3'].values()),R['interference_mm3']
 R['clearance_mm']={'light_bbox':_dist(lf,env['light']),'temp_humidity_hull':_dist(tf,env['temp_humidity'])}
 assert all(v>=GAP-1e-3 for v in R['clearance_mm'].values()),R['clearance_mm']
 usb=box(23.5,-30,10.6,13,50,7.5)
 R['clearance_mm']['usb_plug_sweep']=_dist(feat,usb);assert R['clearance_mm']['usb_plug_sweep']>=1
 tm=_mesh(tf);lo,hi=np.array([37,57,8]),np.array([63,81,17])
 R['clearance_mm']['motherboard_stl_sampled']=_sampled_clearance(tm,hw['motherboard'],lo,hi)
 R['clearance_mm']['esp32_frame_glb_sampled']=_sampled_clearance(tm,frame(),lo,hi)
 assert R['clearance_mm']['motherboard_stl_sampled']>=GAP-.02 and R['clearance_mm']['esp32_frame_glb_sampled']>=GAP-.02,R['clearance_mm']
 # 2. light window: footprint, web, bezel land, obstruction, flare angles
 sx,sy=L.SPEAKER_C
 opening=L.rrect(sx,sy,L.SPEAKER_OPEN,L.SPEAKER_OPEN,L.SPEAKER_OPEN_R,SKIRT_Z-1,12)
 well=light_well()
 web=_dist(well.intersect(box(0,0,SKIRT_Z,100,140,FACE_OUT-SKIRT_Z)),opening)
 x0,y0,x1,y1=LIGHT_WELL;slab=box(x1,y0,SKIRT_Z,.8,y1-y0,FACE_OUT-SKIRT_Z)
 web_fill=_vol(full,slab)/slab.val().Volume()
 sm=_mesh(full)
 face=[p for p in _section_holes(sm,FACE_OUT-.02) if p.contains(Point(L.LIGHT_C))]
 bot=[p for p in _section_holes(sm,FACE_IN+.02) if p.contains(Point(L.LIGHT_C))]
 fb=[round(b,3) for b in min(face,key=lambda p:p.area).bounds];bb=[round(b,3) for b in min(bot,key=lambda p:p.area).bounds]
 fp=LIGHT_FACE
 land=min(sbox(*fb).distance(Point(k).buffer(8.8,256)) for k in L.KEYS.values())
 w=[b+(f-b)*.4/WALL for f,b in zip(LIGHT_FACE,LIGHT_WELL)]   # well at the counterbore roof Z20.3
 cb=min(sbox(*w).distance(Point(k).buffer(9.25,256)) for k in L.KEYS.values())
 flare={s:round(math.degrees(math.atan(abs(f-b)/WALL)),1) for s,f,b in zip(['-X','-Y','+X','+Y'],LIGHT_FACE,LIGHT_WELL)}
 led=box(LED_AREA[0],LED_AREA[1],13.6,LED_AREA[2]-LED_AREA[0],LED_AREA[3]-LED_AREA[1],20)
 R['light']={'window_face_mm':fb,'window_face_mm2':round(min(face,key=lambda p:p.area).area,1),
  'well_bottom_mm':bb,'well_bottom_mm2':round(min(bot,key=lambda p:p.area).area,1),'footprint':fp,
  'flare_deg_off_vertical':flare,'web_to_speaker_opening_mm':web,'web_slab_filled_fraction':round(web_fill,4),
  'key_bezel_land_mm':round(land,3),'key_counterbore_web_mm':round(cb,3),
  'led_area_mm':LED_AREA,'led_area_mm2':(LED_AREA[2]-LED_AREA[0])*(LED_AREA[3]-LED_AREA[1]),'led_die_area_mm2':9*16.,
  'obstruction_over_led_area_mm3':_vol(full,led),'stop':LIGHT_STOP,
  'capture_plus1y_mm3':_vol(full,env['light'].translate((0,1,0)))}
 q=R['light']
 assert fb[0]>=fp[0]-.02 and fb[1]>=fp[1]-.02 and fb[2]<=fp[2]+.02 and fb[3]<=fp[3]+.02,(fb,fp)
 assert web>=.8-1e-3 and web_fill>.999 and land>=1.5 and q['obstruction_over_led_area_mm3']==0,q
 assert all(v<=45 for v in flare.values()) and q['capture_plus1y_mm3']>0,q
 # 3. T&H pocket
 vents=[p for p in _section_holes(sm,FACE_OUT-.02) if sbox(*L.FOOTPRINTS['th_vents']).buffer(1).contains(p)]
 vb=L.FOOTPRINTS['th_vents']
 R['temp_humidity']={'baffles':{'-X':{'x':[XB-1,XB],'y':[YB-1,79.4],'bottom_z':[round(_hb(XB),3),HOUSING_ROOF+GAP]},
  '-Y':{'x':[XB-1,XW+1.2],'y':[YB-1,YB],'bottom_z':{'over_housing':HOUSING_ROOF+GAP,f'x>={TH_X0:.2f}':RESET_Z}},
  '+X':{'x':[XW,XW+1.2],'y':[YB-1,79.4],'bottom_z':BACK},'+Y':'speaker skirt Y78.2-79.4, Z18.6-19.9, over the 18.0 lid'},
  'vents':{'count':len(vents),'open_area_mm2':round(sum(p.area for p in vents),1),'slot_mm':[TH_SLOT_L,2.],
   'inside_footprint':all(p.bounds[0]>=vb[0]-.02 and p.bounds[1]>=vb[1]-.02 and p.bounds[2]<=vb[2]+.02 and p.bounds[3]<=vb[3]+.02 for p in vents)},
  'side_vents':'none: the case side wall is ~38 mm beyond the +X wall',
  'stop':TH_STOP,'capture_plus1x_mm3':_vol(full,env['temp_humidity'].translate((1,0,0)))}
 q=R['temp_humidity'];assert q['vents']['count']==len(TH_SLOTS) and q['vents']['inside_footprint'] and q['capture_plus1x_mm3']>0,q
 # air path: straight rays to the ESP32 centre and the reset cell
 shell_I=trimesh.ray.ray_triangle.RayMeshIntersector(sm)
 bodies={'shell':sm,'temp_humidity':hw['temp_humidity'],'esp32_frame':frame(),'motherboard':hw['motherboard']}
 sensor=np.array([50.15,69.75,13.6])
 g=np.linspace(47.7,52.3,5);inlet=np.array([[x,y,18.05] for x in g for y in g+20])
 rays={}
 for name,t in {'esp32_centre':(30,60,14),'reset_cell':(50,50,14)}.items():
  t=np.array(t,float)
  def first(o):
   d=t-o;n=np.linalg.norm(d);hits={}
   for b,m in bodies.items():
    loc,_,_=m.ray.intersects_location([o+d/n*1e-3],[d/n])
    s=[np.linalg.norm(p-o) for p in loc if np.linalg.norm(p-o)<n]
    if s:hits[b]=round(float(min(s)),2)
   return hits
  h=first(sensor);d=t-inlet;n=np.linalg.norm(d,axis=1)[:,None]
  loc,ir,_=shell_I.intersects_location(inlet+d/n*1e-3,d/n)
  blocked=[bool(any(np.linalg.norm(loc[ir==i]-inlet[i],axis=1)<n[i,0])) for i in range(len(inlet))]
  rays[name]={'from_sensor_first_hits_mm':h,'from_sensor_blocked':bool(h),'from_sensor_blocked_by_shell':'shell' in h,
   'from_lid_inlet_rays':len(inlet),'from_lid_inlet_blocked_by_shell':int(sum(blocked))}
  assert rays[name]['from_sensor_blocked'] and all(blocked),rays[name]
 assert rays['reset_cell']['from_sensor_blocked_by_shell'],rays
 q['air_path_rays']=rays
 # 4. retention bridges
 br=[]
 for r in RETENTION:
  b=bridge(r);x,y=r['x'],r['y'];post=[(x+s*7,y) if r['along_x'] else (x,y+s*7) for s in (-1,1)]
  att=[_vol(shell,box(px-.5,py-.5,FACE_IN,1,1,.1)) for px,py in post]
  e=r['roof_z_mm']+r['gap_mm']+.3+.8+.15
  br.append({**r,'stack_top_z':round(e,3),'fits_under_face':e<=FACE_IN+1e-6,'posts_on_solid_face_mm3':att,
   'module_gap_mm':_dist(b,env[r['module']]),'other_modules_mm3':{n:_vol(b,v) for n,v in env.items() if n!=r['module'] and _vol(b,v)>0}})
  assert br[-1]['fits_under_face'] and all(a>=.1-1e-3 for a in att) and br[-1]['module_gap_mm']>=GAP-1e-3 and not br[-1]['other_modules_mm3'],br[-1]
 R['retention']=br;R['stops']=STOPS;R['back_keep']=BACK_KEEP
 R['method']=('CadQuery Boolean volumes and BRep distances against module bboxes (convex hull for T&H); '
  'motherboard STL and ESP32 frame GLB by sampled mesh distance; window and vents measured on mesh sections '
  'at FACE_OUT-0.02 and FACE_IN+0.02; rays by trimesh.')
 return R

# ---------------- light cone ----------------
L3_CONE={'led_plane':{'centre_led':33.9,'all_9_leds':7.6},'module_top':{'centre_led':43.7,'all_9_leds':17.9}}
def leds(light):
 b=[c for c in light.split(only_watertight=False) if np.allclose(c.extents[:2],4,atol=.05) and c.extents[2]<3]
 assert len(b)==9,len(b)
 return np.array([c.bounds.mean(0)[:2] for c in b]),float(max(c.bounds[1,2] for c in b))

def light_cone(shell,hardware):
 """L3 method: point rays from each LED centre, 5 deg azimuth steps, 16-step bisection on the
 half-angle from the face normal; shell (with stops and bridges) + every other module occlude."""
 occ=trimesh.util.concatenate([_mesh(with_extras(shell))]+[m for n,m in hardware.items() if n!='light'])
 I=trimesh.ray.ray_triangle.RayMeshIntersector(occ)
 pts,led_z=leds(hardware['light']);c=pts[np.argmin(np.linalg.norm(pts-np.array(L.LIGHT_C),axis=1))]
 az=np.radians(np.arange(0,360,5));names={0:'up',90:'left',180:'down',270:'right'}
 def cone(P,z):
  P=np.column_stack((P,np.full(len(P),z)))
  lo=np.zeros((len(P),len(az)));hi=np.full_like(lo,89.)
  for _ in range(16):
   th=np.radians((lo+hi)/2);d=np.stack((np.sin(th)*np.cos(az),np.sin(th)*np.sin(az),np.cos(th)),-1)
   o=P[:,None,:]+d*1e-3;hit=I.intersects_any(o.reshape(-1,3),d.reshape(-1,3)).reshape(lo.shape)
   mid=(lo+hi)/2;hi=np.where(hit,mid,hi);lo=np.where(hit,lo,mid)
  per=lo.min(0);a=int(round(math.degrees(az[per.argmin()])))
  return {'min_half_angle_deg':round(float(per.min()),1),'limiting_direction_landscape':names.get(a,f'{a} deg board azimuth'),
   **{f'{v}_deg':round(float(per[k//5]),1) for k,v in names.items()}}
 top=float(hardware['light'].bounds[1,2]);out={'led_plane_z_mm':round(led_z,2),'module_top_z_mm':round(top,2),'centre_led_xy':c.round(2).tolist()}
 for key,z in [('led_plane',led_z),('module_top',top)]:
  out[key]={'centre_led':cone(c[None],z),'all_9_leds':cone(pts,z)}
  out[key]['vs_L3_deg']={k:[L3_CONE[key][k],out[key][k]['min_half_angle_deg']] for k in L3_CONE[key]}
 out['directions']='landscape up = +X board (speaker side), down = -X, left = +Y, right = -Y'
 return out
