"""Annotated soft-key (A, port 3) and T&H sections from final exports."""
from pathlib import Path
import trimesh,matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).parent/'out'
for name,origin,normal,axis,xlim,ylim,items in [
 ('button_key_section',[0,70,0],[0,1,0],0,(-6,22),(16,34), [('front_shell','Shell','#52685b'),('reference_placed_button_a','Factory button, key A','#247e91')]),
 ('sensor_zone_section',[30,0,0],[1,0,0],1,(92,142),(7,34),[('front_shell','Shell and top baffle','#52685b'),('reference_placed_temp_humidity','T&H','#b64d30'),('reference_placed_motherboard','Board reference','#888888')])]:
 fig,ax=plt.subplots(figsize=(11,5))
 for stem,label,color in items:
  sec=trimesh.load(P/f'{stem}.stl').section(plane_origin=origin,plane_normal=normal)
  if sec:
   for i,line in enumerate(sec.discrete):ax.plot(line[:,axis],line[:,2],color=color,lw=1.1,label=label if i==0 else None)
 if name=='button_key_section':
  ax.annotate('0.2 mm free gap',xy=(10,18.6),xytext=(1,16.6),arrowprops={'arrowstyle':'->'})
  ax.annotate('Integral stop bridge',xy=(14,28.1),xytext=(16,25),arrowprops={'arrowstyle':'->'},fontsize=9)
  ax.annotate('Flush pad with debossed A',xy=(10,31.46),xytext=(11,33),arrowprops={'arrowstyle':'->'},fontsize=9)
  ax.annotate('1.2 mm hinge, root at X = -2',xy=(1,30.8),xytext=(-5.5,33),arrowprops={'arrowstyle':'->'},fontsize=9)
 else:
  ax.annotate('Front air slots',xy=(110,30),xytext=(100,33),arrowprops={'arrowstyle':'->'},fontsize=9)
  ax.annotate('Sensor under factory lid',xy=(110,13.1),xytext=(100,8),arrowprops={'arrowstyle':'->'},fontsize=9)
  ax.annotate('Unsealed 1.8 mm air gap',xy=(100,18.9),xytext=(108,23),arrowprops={'arrowstyle':'->'},fontsize=9)
 ax.set(xlim=xlim,ylim=ylim,xlabel='X, mm' if axis==0 else 'Y, mm',ylabel='Z toward room, mm',title='Meebo · '+name.replace('_',' '));ax.set_aspect('equal');ax.legend(loc='lower right' if name=='sensor_zone_section' else 'upper left',bbox_to_anchor=(1,-.22) if name=='button_key_section' else None,fontsize=8);fig.tight_layout();fig.savefig(P/'renders'/f'{name}.png',dpi=160);plt.close(fig)
