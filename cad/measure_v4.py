"""Reference evidence: world-space package and frame roof samples, millimetres."""
import trimesh,numpy as np,json
from pathlib import Path
P=Path(__file__).parent;R=P.parent/'reference/glb-decoded';out={}
s=trimesh.load(R/'frame-2.glb');m=s.to_geometry();m.apply_scale(1000);v=m.vertices.copy();m.vertices=np.column_stack((v[:,0]+30,60-v[:,2],v[:,1]+8.5))
for x,y in [(26,30),(34,90)]:
 values=[]
 for xx in np.linspace(x-2.9,x+2.9,7):
  for yy in np.linspace(y-4.9,y+4.9,11):
   hits,_,_=m.ray.intersects_location([[xx,yy,30]],[[0,0,-1]])
   values.append(float(hits[:,2].max()))
 out[f'land_{x}_{y}']={'sample_count':len(values),'roof_z_range_mm':[min(values),max(values)],'spring_contact_z_mm':15.5009,'spring_working_deflection_mm':.15}
s=trimesh.load(R/'temp-sensor.glb')
for node in s.graph.nodes_geometry:
 t,g=s.graph[node];m=s.geometry[g].copy()
 if getattr(m.visual.material,'name',None)!='white':continue
 m.apply_transform(t);m.apply_scale(1000);v=m.vertices.copy();m.vertices=np.column_stack((v[:,0]+30.15,110-v[:,2],v[:,1]+8.46))
 out['aht20_candidate_package']={'material':'white','world_bounds_mm':m.bounds.tolist(),'identity':'Inferred from 3 x 3 x 1 mm package geometry, not a labelled part number; factory lid airflow unverified.'}
out['button']={'stl_cap_diameter_mm':9.8,'glb_cap_max_diameter_mm':11,'top_z_mm':18.5,'factory_rim_z_mm':18,'geometric_headroom_mm':.5,'printed_stroke_mm':.5,'free_gap_mm':.2,'maximum_switch_displacement_mm':.3,'switch_rated_travel':'Not specified by static CAD; physical actuation and force test required.'}
(P/'out/housing_reference_evidence.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
