"""Section drawings of the final build (board frame; landscape noted in titles)."""
from pathlib import Path
import trimesh, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).parent/'out'
COL={'front_shell':'#52685b','back_plate':'#303c42','key_cap_left':'#c07a2c','key_cap_right':'#c07a2c'}
def draw(name,origin,normal,axis,limits,modules,title,notes=()):
 fig,ax=plt.subplots(figsize=(11,5))
 for stem in [*COL,*[f'reference_placed_{m}' for m in modules]]:
  p=OUT/f'{stem}.stl'
  if not p.exists():continue
  sec=trimesh.load(p).section(plane_origin=origin,plane_normal=normal)
  if sec is None:continue
  for i,q in enumerate(sec.discrete):ax.plot(q[:,axis],q[:,2],color=COL.get(stem,'#3277b2' if 'placed' in stem else '#777'),lw=1,label=stem.replace('reference_placed_','') if i==0 else None)
 for xy,txt,xyt in notes:ax.annotate(txt,xy=xy,xytext=xyt,arrowprops={'arrowstyle':'->'},fontsize=9)
 ax.set(xlim=limits[0],ylim=limits[1],xlabel=('board Y' if axis==1 else 'board X')+', mm',ylabel='Z toward room, mm',title='Meebo final · '+title)
 ax.set_aspect('equal');ax.legend(fontsize=7,loc='lower right');fig.tight_layout();fig.savefig(OUT/'renders'/f'{name}.png',dpi=160);plt.close(fig)
draw('usb_c_section',[30,0,0],[1,0,0],1,((-26,24),(-2,26)),['usb_c','motherboard'],'USB-C exits the landscape right side (X = 30)',[((-16.5,18.6),'14 x 8.5 throat',(-25,23))])
draw('microphone_section',[0,20,0],[0,1,0],0,((-14,26),(-1,26)),['microphone','motherboard'],'microphone slots, 0.6 mm over the lid (Y = 20)')
draw('speaker_section',[0,100,0],[0,1,0],0,((14,92),(-1,32)),['speaker','light','motherboard'],'speaker through the 41.2 opening, light well beside it (Y = 100)',[((40,28.66),'housing 6.56 mm proud',(20,30.5)),((38.8,19),'skirt to Z18.6',(16,24))])
draw('light_well_section',[30,0,0],[1,0,0],1,((90,130),(-1,26)),['light','motherboard'],'Light Grid well, port 7 (X = 30)')
draw('key_cap_section',[0,110,0],[0,1,0],0,((-14,30),(-1,27)),['button_a','light'],'round glow key on port 1 (Y = 110)')
draw('knob_section',[0,20,0],[0,1,0],0,((34,104),(-1,40)),['knob','motherboard'],'knob opening, stop rib and back support (Y = 20)')
draw('temp_humidity_section',[0,69.75,0],[0,1,0],0,((34,104),(-1,26)),['temp_humidity','motherboard'],'T&H pocket, port 11 (Y = 69.75)')
