"""Conservative fit verification for the final landscape Meebo. Run .venv/bin/python check_fit.py
(after build.py). Board frame; see meebo_layout.py. PLA only (1.24 g/cm3)."""
from pathlib import Path
import json, math
import numpy as np
import trimesh
import cadquery as cq
import meebo_layout as M
from parts import knob, keys, sensors
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'out'
PLA=1.24;BUDGET_CM3=120.  # guard only; the real limit is <= 4 h print time (print/slice.py)
FINAL_MAP={'button_a':[1],'button_b':[2],'screen':[3,4],'microphone':[5,6],'light':[7],'usb_c':[8],'speaker':[9,10],'temp_humidity':[11],'knob':[13,14]}
def bbox(bounds):
 lo,hi=np.asarray(bounds)
 return cq.Workplane('XY').box(*(hi-lo),centered=False).translate(tuple(lo))
def cqmesh(s):
 v,f=s.val().tessellate(.035,.12)
 return trimesh.Trimesh(vertices=[p.toTuple() for p in v],faces=f,process=True)
def hull(m):
 h=m.convex_hull
 faces=[cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*p) for p in tri],close=True)) for tri in h.triangles]
 return cq.Workplane('XY').newObject([cq.Solid.makeSolid(cq.Shell.makeShell(faces))])
def vol(a,b):return round(sum(q.Volume() for q in a.intersect(b).solids().vals()),6)
def dist(a,b):return round(a.val().distance(b.val()),4)

def envelope(n,m):
 """Conservative module envelopes. Speaker: r1.5 rounded box (measured housing corners);
 knob: the strip-wise body, revolved cap and LED ring from parts/knob.py."""
 if n=='speaker':
  lo,hi=m.bounds;return M.rrect(*(lo[:2]+hi[:2])/2,*(hi[:2]-lo[:2]),1.5,lo[2],hi[2]-lo[2])
 if n=='knob':  # v8 split; the cap sweep, push and pad are checked in parts/knob.py
  low=m.slice_plane([0,0,19],[0,0,-1]);high=m.slice_plane([0,0,19],[0,0,1])
  right=low.slice_plane([40,0,0],[1,0,0])   # bboxes over the board (X40-60) and over the overhang (X>60), whose underside the back ribs sit under
  return hull(low.slice_plane([40,0,0],[-1,0,0])).union(bbox(right.slice_plane([60,0,0],[-1,0,0]).bounds)).union(bbox(right.slice_plane([60,0,0],[1,0,0]).bounds)).union(bbox(high.bounds))
 if n=='motherboard':  # per-body convex hulls (111 bodies): the T&H baffles follow the housing's 45 deg edge
  def piece(p):
   if p.extents.min()>.01 and len(p.vertices)>=4:
    try:return hull(p).val()
    except Exception:pass
   lo,hi=p.bounds;return bbox([lo-.005,hi+.005]).val()   # flat sheets: thin box
  return cq.Workplane('XY').newObject([cq.Compound.makeCompound([piece(p) for p in m.split(only_watertight=False)])])
 if n in ['usb_c','temp_humidity'] or n.startswith('button_'):return hull(m)
 return bbox(m.bounds)

def run():
 L=json.loads((OUT/'layout.json').read_text());face_in=L['face_in_z_mm'];face_out=L['case_mm'][2]
 report={'method':'Supplied hardware meshes are open/nonmanifold. Conservative envelopes (bbox; hulls for USB, T&H and buttons; r1.5 rounded box for the speaker; per-body hulls for the motherboard; v8 split for the knob, whose cap sweep, push and pad are checked in parts/knob.py) bound the hardware. Interference is Boolean volume; clearance is exact BRep distance to the envelope, a lower bound. Board spring contact is intentional.','mesh_checks':{},'hardware_fit':{}}
 assert L['port_map']==FINAL_MAP,L['port_map']
 names=L['printed_parts']
 case={n:cq.importers.importStep(str(OUT/f'{n}.step')) for n in names}
 report['printed_solid_counts']={n:len(s.solids().vals()) for n,s in case.items()}
 assert all(v==1 for v in report['printed_solid_counts'].values()),report['printed_solid_counts']
 hw={n:trimesh.load(OUT/f'reference_placed_{n}.stl') for n in [*L['port_map'],'motherboard']}
 solids={}
 for n,m in hw.items():
  s=envelope(n,m);solids[n]=s;cq.exporters.export(s,str(OUT/f'envelope_{n}.stl'))
  report['hardware_fit'][n]={p:{'interference_upper_bound_mm3':vol(c,s),'clearance_lower_bound_mm':dist(c,s)} for p,c in case.items()}
  print(n,report['hardware_fit'][n]['front_shell'],flush=True)
 # Optics: active area unobstructed; full-panel viewing half-angle through the window.
 sc=L['screen'];cx,cy=sc['center_mm'];wi=sc['window_in_mm'];act=sc['active_area_mm'];pz=sc['panel_z_mm']
 ap=bbox([[cx-act[0]/2,cy-act[1]/2,face_in-.5],[cx+act[0]/2,cy+act[1]/2,face_out+.1]])
 margin=[(a-b)/2 for a,b in zip(wi,act)];edge_z=face_out-1.   # straight wall ends where the 45 deg flare starts
 report['screen_optics']={**sc,'active_area_obstruction_mm3':vol(case['front_shell'],ap),'rim_to_face_gap_mm':round(face_in-sc['rim_z_mm'],5),
  'panel_to_face_out_mm':round(face_out-pz,3),'margin_per_side_mm':margin,
  'full_panel_half_angle_deg':{'landscape_horizontal':round(math.degrees(math.atan(margin[1]/(edge_z-pz))),1),'landscape_vertical':round(math.degrees(math.atan(margin[0]/(edge_z-pz))),1)},
  'note':'Angles from the window straight wall; the factory black rim (Z18.1) also limits off-axis view.'}
 assert report['screen_optics']['active_area_obstruction_mm3']==0 and report['screen_optics']['rim_to_face_gap_mm']>=.5
 # Acoustic: grilles in opposite corners; the speaker fires outside the case.
 sp=L['speaker'];mc=L['microphone']['grille_center_mm']
 report['acoustic']={'speaker_grille_center_mm':sp['center_mm'],'mic_grille_center_mm':mc,
  'grille_center_distance_mm':round(math.dist(sp['center_mm'],mc),3),'housing_envelope_distance_mm':dist(solids['speaker'],solids['microphone']),
  'mic_slot_open_area_mm2':round(len(L['microphone']['slots'])*(16+math.pi),3),
  'speaker_opening':{'mm':sp['opening_mm'],'corner_r_mm':sp['opening_r_mm'],'lateral_clearance_mm':report['hardware_fit']['speaker']['front_shell']['clearance_lower_bound_mm']},
  'note':'The speaker housing pokes 6.56 mm through the face and fires into the room; no internal chamber. Echo/feedback still needs firmware gating and a powered test.'}
 assert report['acoustic']['grille_center_distance_mm']>90
 report['printed_part_interference']={}
 for i,(n,a) in enumerate(case.items()):
  for k,b in list(case.items())[i+1:]:report['printed_part_interference'][n+' / '+k]=vol(a,b)
 report['module_interference']={};report['module_clearance_mm']={}
 mods=[n for n in solids if n!='motherboard']
 for i,n in enumerate(mods):
  for k in mods[i+1:]:report['module_interference'][n+' / '+k]=vol(solids[n],solids[k]);report['module_clearance_mm'][n+' / '+k]=dist(solids[n],solids[k])
 # Removal with the shell off: sweep along the unplug direction (knob: its own strip sweep).
 report['removal_paths']={}
 for n in mods:
  if n=='knob':continue
  d=np.array([*L['unplug'][n],0.])*(30 if L['unplug'][n][0]<0 else 45)
  sweep=None
  for piece in solids[n].solids().vals():
   mm=cqmesh(cq.Workplane('XY').newObject([piece]));q=hull(trimesh.Trimesh(vertices=np.vstack([mm.vertices,mm.vertices+d]),faces=[]))
   sweep=q if sweep is None else sweep.union(q)
  report['removal_paths'][n]={'direction_mm':d.tolist(),'tray_interference_upper_bound_mm3':vol(case['back_plate'],sweep),
   'other_module_interference_upper_bound_mm3':{k:vol(solids[k],sweep) for k in mods if k!=n}}
 report['removal_order_note']='Remove USB-C before the knob. The knob sweep (parts/knob.py) runs strip-wise over its back support ribs.'
 # USB plug sweeps out of board -Y (landscape right side); continuous translations.
 def B(x,y,z,dx,dy,dz):return bbox([[x,y,z],[x+dx,y+dy,z+dz]])
 z=M.USB_Z;metal=B(25.8,0,z-1.3,8.4,6.6,2.6)
 report['plug_paths']={}
 for name,length in [('straight',26),('right_angle',18)]:
  plug=B(23.5,-length,z-3.75,13,length,7.5).union(metal)
  sweep=B(23.5,-length-50,z-3.75,13,length+50,7.5).union(B(25.8,-50,z-1.3,8.4,56.6,2.6))
  rows={k:{'interference_mm3':vol(c,sweep),'clearance_mm':dist(c,sweep)} for k,c in case.items()}
  others={k:vol(solids[k],sweep) for k in mods if k!='usb_c'}
  report['plug_paths'][name]={'closed_case_continuous_50mm_sweep':rows,'other_modules_mm3':others,'temp_humidity_clearance_mm':dist(sweep,solids['temp_humidity'])}
  assert all(r['interference_mm3']==0 for r in rows.values()) and all(v==0 for v in others.values()),report['plug_paths'][name]
  cq.exporters.export(plug,str(OUT/f'plug_{name}.stl'));cq.exporters.export(sweep,str(OUT/f'plug_{name}_sweep.step'))
 cm=trimesh.collision.CollisionManager();cm.add_object('board',hw['motherboard'])
 report['plug_motherboard_surface_checks']={n:{'surface_intersection':bool(cm.in_collision_single(cqmesh(cq.importers.importStep(str(OUT/f'plug_{n}_sweep.step')))))} for n in ['straight','right_angle']}
 assert not any(v['surface_intersection'] for v in report['plug_motherboard_surface_checks'].values())
 report['motherboard_surface_checks']={n:{'surface_intersection':bool(cm.in_collision_single(hw[n])),'status':'UNVERIFIED mating region: supplied reference surfaces intersect at the headers'} for n in mods}
 # Part-level checks, on the final shell (with art) and back plate.
 shell,back=case['front_shell'],case['back_plate']
 def part(name,f,*a):
  assert callable(f),f'{name}: check function missing'
  r=f(*a);print('part check',name,'PASS',flush=True);return r
 report['knob']=part('knob',knob.check_knob,shell,back,L['knob_mode'])
 report['keys']=part('keys',keys.check_keys,shell,dict(hw))
 report['sensors']=part('sensors',sensors.check_sensors,shell,dict(hw))
 # Mesh topology and the print set.
 report['printed_mesh_components']={}
 for p in sorted(OUT.glob('*.stl')):
  if p.name.startswith(('reference_placed_','envelope_','plug_')):continue
  m=trimesh.load(p)
  report['mesh_checks'][p.name]={'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'volume_mm3':float(m.volume)}
  if p.stem.endswith('_print'):
   report['printed_mesh_components'][p.name]=len(m.split(only_watertight=False))
   assert report['printed_mesh_components'][p.name]==1 and abs(m.bounds[0,2])<1e-5,p.name
 report['print_budget']={'per_part':{n:{'volume_cm3':round(float(trimesh.load(OUT/f'{n}_print.stl').volume)/1000,3)} for n in names}}
 for v in report['print_budget']['per_part'].values():v['mass_g_PLA']=round(v['volume_cm3']*PLA,1)
 tot=sum(v['volume_cm3'] for v in report['print_budget']['per_part'].values())
 report['print_budget'].update({'set_volume_cm3':round(tot,3),'set_mass_g_PLA':round(tot*PLA,1),'guard_cm3':BUDGET_CM3,'time_limit_h':4,'material':'PLA 1.24 g/cm3; solid-volume mass (slicer infill lowers it)'})
 assert tot<=BUDGET_CM3,report['print_budget']
 failures=[]
 if any(d['front_shell']['clearance_lower_bound_mm']<.4 for n,d in report['hardware_fit'].items() if n!='motherboard' and not n.startswith('button_')):failures.append('module clearance')
 if any(v['interference_upper_bound_mm3']!=0 for d in report['hardware_fit'].values() for v in d.values()):failures.append('hardware/case')
 if any(v!=0 for v in report['printed_part_interference'].values()):failures.append('printed parts')
 if any(v!=0 for v in report['module_interference'].values()):failures.append('modules')
 if any(v['tray_interference_upper_bound_mm3']!=0 or any(x!=0 for x in v['other_module_interference_upper_bound_mm3'].values()) for v in report['removal_paths'].values()):failures.append('removal')
 if any(not v['watertight'] or not v['winding_consistent'] for v in report['mesh_checks'].values()):failures.append('mesh')
 import verify_v8
 report['core']=verify_v8.run(case,solids,L)
 report['overall_status']='FAIL: '+', '.join(failures) if failures else f"ENCLOSURE PASS (final landscape): {len(names)} printed parts, {tot:.1f} cm3 / {tot*PLA:.0f} g PLA; UNVERIFIED physical fit, motherboard mating surfaces, knob height (KNOB_MODE={L['knob_mode']}), mic inlet, print time on hardware"
 (OUT/'fit_report.json').write_text(json.dumps(report,indent=1,default=float))
 assert not failures,failures
 return report
if __name__=='__main__':print(run()['overall_status'])
