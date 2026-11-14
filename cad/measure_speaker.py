"""Measure speaker header orientation against the known two-port microphone STL."""
from pathlib import Path
import json
import numpy as np
import trimesh
ROOT=Path(__file__).parent;REF=ROOT.parent/'reference';OUT=ROOT/'out'
speaker=trimesh.load(REF/'stl/speaker.stl');mic=trimesh.load(REF/'stl/microphone.stl')
def headers(m):
 return sorted([p.bounds for p in m.split(only_watertight=False)
  if len(p.faces)==12 and np.allclose(p.extents,[15.24,2.54,2.54],atol=.002)],key=lambda b:b[0,0])
sh=np.array(headers(speaker));mh=np.array(headers(mic));corrected=sh-np.array([0,26.8,0])
assert len(sh)==2 and np.allclose(corrected,mh,atol=.00001)
placed=np.stack([np.column_stack([60-b[:,2],80+b[:,0],b[:,1]+11-26.8]) for b in sh])
placed=np.sort(placed,axis=1)
glb=trimesh.load(REF/'glb-decoded/speaker.glb');glb.apply_scale(1000)
report={'native_stl_bounds_mm':speaker.bounds.tolist(),'native_glb_bounds_mm':glb.bounds.tolist(),
 'stl_height_correction_mm':-26.8,'header_native_bounds_mm':sh.tolist(),
 'corrected_header_max_difference_from_microphone_mm':float(np.max(np.abs(corrected-mh))),
 'header_placed_bounds_mm':placed.tolist(),
 'stl_transform':'X=60-native Z; Y=80+native X; Z=11+native Y-26.8',
 'glb_transform':'X=49.9-native Z; Y=99.85-native X; Z=8.46+native Y; GLB native units scaled to mm first',
 'orientation':'Headers lie on inward +native Z half; right-column installation points them inward toward board centre. Speaker diaphragm faces +Z toward the room.',
 'registration_note':'GLB housing registered to 40x40 mm STL envelope. GLB header z datum differs about 0.25 mm from STL after housing registration. Physical seating and connector tolerances remain unverified.',
 'status':'Reference connector orientation measured; physical mating not verified'}
(OUT/'speaker_reference_measurements.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
