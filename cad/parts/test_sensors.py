"""Sensor fit checks and board-frame sections. Run from cad/."""
from pathlib import Path
import json, sys
import cadquery as cq
import numpy as np
import trimesh
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch
from shapely.geometry import Polygon, GeometryCollection
from shapely.geometry.polygon import orient

HERE=Path(__file__).resolve().parent
CAD=HERE.parent
sys.path.insert(0,str(CAD))
sys.path.insert(0,str(HERE))
import meebo_layout as L


def build_case():
 shell,back=L.bare_case()
 sx,sy=L.SPEAKER_C; so=L.SPEAKER_OPEN
 skirt=L.rrect(sx,sy,so+2.4,so+2.4,L.SPEAKER_OPEN_R+1.2,L.SKIRT_Z,L.FACE_IN-L.SKIRT_Z+.1)
 shell=shell.union(skirt).cut(L.rrect(sx,sy,so,so,L.SPEAKER_OPEN_R,L.SKIRT_Z-1,10))
 for x,y in L.KEYS.values():
  shell=shell.cut(L.cyl(x,y,L.FACE_IN-1,7.5,6))
  shell=shell.cut(L.cyl(x,y,L.FACE_IN-1,9.4,20.3-L.FACE_IN+1))
  shell=shell.cut(L.cyl(x,y,L.FACE_OUT-.8,8.8,2))
 return shell


def section_png(shell_mesh,hw,path,axis,value,xlim,ylim,title):
 i={'x':0,'y':1,'z':2}[axis.lower()]
 axes=[j for j in range(3) if j!=i]
 origin=np.zeros(3); origin[i]=value
 normal=np.zeros(3); normal[i]=1
 fig,ax=plt.subplots(figsize=(9,6))
 sec=shell_mesh.section(plane_origin=origin,plane_normal=normal)
 if sec is not None:
  area=GeometryCollection()
  for line in sec.discrete:
   p=line[:,axes]
   if len(p)>=4 and np.allclose(p[0],p[-1],atol=1e-6,rtol=0):
    poly=Polygon(p)
    if not poly.is_valid:poly=poly.buffer(0)
    area=area.symmetric_difference(poly)
   ax.plot(p[:,0],p[:,1],color='#666666',lw=.6)
  polys=[area] if area.geom_type=='Polygon' else list(area.geoms)
  for poly in polys:
   if poly.is_empty or poly.geom_type!='Polygon':continue
   poly=orient(poly,sign=1.)
   rings=[np.asarray(r.coords) for r in [poly.exterior,*poly.interiors]]
   codes=[np.r_[MPath.MOVETO,np.full(len(r)-2,MPath.LINETO),MPath.CLOSEPOLY] for r in rings]
   ax.add_patch(PathPatch(MPath(np.vstack(rings),np.concatenate(codes)),facecolor='#b8b8b8',edgecolor='none',zorder=0))
 names=['light','speaker','temp_humidity','button_a','motherboard','usb_c']
 colors=['#d18a00','#3677b5','#21956b','#ab4e91','#776444','#d35346']
 for name,color in zip(names,colors):
  if name not in hw:continue
  sec=hw[name].section(plane_origin=origin,plane_normal=normal)
  if sec is None:continue
  for k,line in enumerate(sec.discrete):
   ax.plot(line[:,axes[0]],line[:,axes[1]],color=color,lw=.9,label=name if k==0 else None)
 if title.startswith('Light'):
  for z,label in [(L.FACE_IN,'Face inside'),(L.FACE_OUT,'Face outside'),(18.,'Module top'),(13.6,'LED plane')]:
   ax.axhline(z,color='#777777',ls='--',lw=.7,label=f'{label}: {z:g} mm')
  yy=[103.5,110.,116.5] if i==0 else [30.]
  ax.scatter(yy,[13.6]*len(yy),s=20,color='#d18a00',label='LED centres',zorder=4)
 else:
  ax.scatter([50.15],[13.6],s=25,color='#21956b',label='Sensor',zorder=4)
 ax.set(xlim=xlim,ylim=ylim,xlabel=f'{"XYZ"[axes[0]]}, mm',ylabel=f'{"XYZ"[axes[1]]}, mm',title=title)
 ax.set_aspect('equal'); ax.grid(alpha=.25); ax.legend(fontsize=7,loc='best')
 fig.tight_layout(); fig.savefig(path,dpi=200); plt.close(fig)


def main():
 import sensors as S
 shell=build_case(); v0=shell.val().Volume()
 hw=L.hardware()
 shell=S.cut_light(S.cut_th(shell)); v1=shell.val().Volume()
 added_cm3=(v1-v0)/1000
 res=S.check_sensors(shell,hw)
 cone=S.light_cone(shell,hw)
 out=HERE/'out_sensors'; out.mkdir(exist_ok=True)
 report={'added_volume_cm3':added_cm3,'shell_volume_cm3':v1/1000,'check':res,
         'light_cone':cone,'retention':S.RETENTION,'stops':S.STOPS}
 (out/'report.json').write_text(json.dumps(report,default=float,indent=1)+'\n')
 print(f'Sensors: added {added_cm3:+.3f} cm3; shell {v1/1000:.3f} cm3; checks passed',flush=True)
 cq.exporters.export(shell,str(out/'shell_sensors.stl'),tolerance=.035,angularTolerance=.12)
 mesh=trimesh.load(out/'shell_sensors.stl',force='mesh')
 section_png(mesh,hw,out/'light_well_x30.png','x',30,(94,126),(8,30),'Light well at X = 30 mm')
 section_png(mesh,hw,out/'light_well_y110.png','y',110,(14,46),(8,30),'Light well at Y = 110 mm')
 section_png(mesh,hw,out/'th_pocket_y69.png','y',69.75,(34,66),(0,30),'T&H pocket at Y = 69.75 mm')
 print(f'Wrote {out}',flush=True)


if __name__=='__main__':main()
