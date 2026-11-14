from pathlib import Path
import trimesh,numpy as np,json
ROOT=Path(__file__).resolve().parent
out={}
for p in (ROOT.parent/'reference/glb-decoded').glob('*.glb'):
 s=trimesh.load(p); out[p.stem]=[]
 for node in s.graph.nodes_geometry:
  t,g=s.graph[node];m=s.geometry[g].copy();m.apply_transform(t);m.apply_scale(1000)
  mat=getattr(m.visual,'material',None)
  out[p.stem].append(dict(node=node,bounds=np.round(m.bounds,3).tolist(),material=getattr(mat,'name',None),color=str(getattr(mat,'baseColorFactor',None))))
(ROOT/'reference_geometry.json').write_text(json.dumps(out,indent=2))
for n in ['frame-2','screen','microphone','co2-sensor','knob','distance-sensor']:
 print(n);print(json.dumps(out[n],indent=1))

# Evidence for the mic marking, rather than assuming the engraved icon is a hole.
s=trimesh.load(ROOT.parent/'reference/glb-decoded/microphone.glb')
m=s.to_geometry();m.apply_scale(1000)
sections={}
for y in [9.5,9.9,10.2,10.5,10.8]:
 sec=m.section(plane_origin=[0,y,0],plane_normal=[0,1,0])
 sections[str(y)]=[{'min':q.min(0).tolist(),'max':q.max(0).tolist()} for q in sec.discrete] if sec else []
(ROOT/'out/microphone_reference_sections.json').write_text(json.dumps(sections,indent=2))
