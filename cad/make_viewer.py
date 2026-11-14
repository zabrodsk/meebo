"""Write ../viewer.html: self-contained three.js viewer of out/assembly_visual_web.glb with labels."""
import argparse, base64, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from meebo_layout import LABELS
parser=argparse.ArgumentParser()
parser.add_argument('--out-dir',type=Path,default=Path(__file__).parent/'out')
parser.add_argument('--html',type=Path,default=Path(__file__).parent.parent/'viewer.html')
args=parser.parse_args()
OUT=args.out_dir.resolve()
glb=base64.b64encode((OUT/'assembly_visual_web.glb').read_bytes()).decode()
anchors=json.load(open(OUT/'label_anchors.json'))
names={**LABELS,'reset':'Reset bore · port 12 (no module)'}
labels=[{'k':k,'t':names[k],'p':anchors[k]} for k in names if k in anchors]
html='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Meebo final assembly</title>
<style>
:root{--bg:#eef0ec;--fg:#1d2526;--muted:#5b6667;--line:#d3d8d2;--tag:#ffffffee}
@media (prefers-color-scheme:dark){:root{--bg:#171c1d;--fg:#e8ecea;--muted:#9aa5a4;--line:#2c3536;--tag:#202829ee}}
body{margin:0;font-family:system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--fg)}
#wrap{position:relative;height:100vh;min-height:420px}
#v{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
#labels{position:absolute;inset:0;pointer-events:none}
.lb{font-size:11.5px;font-weight:600;padding:3px 8px;border-radius:6px;background:var(--tag);border:1px solid var(--line);white-space:normal;text-align:center;box-sizing:border-box;box-shadow:0 2px 6px rgba(0,0,0,.12);transform:translate(-50%,-130%)}
.lb.board{font-weight:500;color:var(--muted)}
.bar{position:absolute;left:12px;right:12px;bottom:12px;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;font-size:13px;color:var(--muted);background:var(--tag);border:1px solid var(--line);border-radius:10px;padding:10px 14px;backdrop-filter:blur(6px)}
.bar label{display:flex;gap:6px;align-items:center;cursor:pointer}
.bar b{color:var(--fg);font-weight:600;margin-right:4px}
input[type=range]{width:150px}
#load{position:absolute;inset:0;display:grid;place-items:center;color:var(--muted);font-size:14px}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
</head><body><div id="wrap"><canvas id="v"></canvas><div id="labels"><svg id="leads" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible"></svg></div><div id="load">Loading model…</div>
<div class="bar"><b>Meebo final</b>
<label>Explode <input id="ex" type="range" min="0" max="1" step="0.01" value="0"></label>
<label><input id="xr" type="checkbox"> See-through case</label>
<label><input id="sh" type="checkbox" checked> Front shell</label>

<label><input id="lbl" type="checkbox"> Labels</label>
<span>Drag to rotate · scroll to zoom · right-drag to pan</span></div></div>
<script>window.GLB_B64="'''+glb+'''";window.LABELS='''+json.dumps(labels)+''';</script>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
const cv=document.getElementById('v'),wrap=document.getElementById('wrap'),lab=document.getElementById('labels');
const r=new THREE.WebGLRenderer({canvas:cv,antialias:true,alpha:true,preserveDrawingBuffer:true});r.setPixelRatio(Math.min(devicePixelRatio,2));
r.outputColorSpace=THREE.SRGBColorSpace;r.toneMapping=THREE.ACESFilmicToneMapping;
const scene=new THREE.Scene();scene.environment=new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(),0.04).texture;
scene.add(new THREE.HemisphereLight(0xffffff,0x556060,0.9));const dl=new THREE.DirectionalLight(0xffffff,1.3);dl.position.set(120,200,260);scene.add(dl);
const cam=new THREE.PerspectiveCamera(32,1,1,4000);const ctl=new OrbitControls(cam,cv);ctl.enableDamping=true;
const bin=Uint8Array.from(atob(window.GLB_B64),c=>c.charCodeAt(0)).buffer;
const L=new GLTFLoader();L.setMeshoptDecoder(MeshoptDecoder);
const groups={};const CASE_COL={front_shell:0xe2ded6,back_plate:0xe2ded6,key_cap_left:0xe2ded6,key_cap_right:0xe2ded6,desk_stand_left:0x3b3f42,desk_stand_right:0x3b3f42};const root=new THREE.Group();scene.add(root);
L.parse(bin,'',g=>{try{
  document.getElementById('load').style.display='none';
  root.add(g.scene);g.scene.updateMatrixWorld(true);
  const meshes=[];g.scene.traverse(o=>{if(o.isMesh)meshes.push(o);});
  for(const o of meshes){const p=o.name.split('__');const k=p[0]==='case'?p[1]:p[0];
    if(!groups[k]){groups[k]=new THREE.Group();groups[k].name=k;root.add(groups[k]);}
    groups[k].attach(o);
    if(p[0]==='case'){if(o.geometry.attributes.color)o.geometry.deleteAttribute('color');
      o.material=new THREE.MeshStandardMaterial({color:CASE_COL[k]||0xcccccc,roughness:.6,metalness:0,side:k==='front_shell'?THREE.FrontSide:THREE.DoubleSide});}
    else if(!o.geometry.attributes.normal){o.geometry.computeVertexNormals();}
  }
  root.position.set(-60,-45,-11);
  cam.position.set(95,75,360);ctl.target.set(0,-8,0);
  for(const l of window.LABELS){const d=document.createElement('div');d.className='lb'+(l.k==='motherboard'?' board':'');d.textContent=l.t;lab.appendChild(d);l.el=d;}
  apply();
}catch(err){const d=document.getElementById('load');d.style.display='';d.textContent='Viewer error: '+err.message;console.error(err);}},e=>{const d=document.getElementById('load');d.style.display='';d.textContent='Could not load model: '+e});
const ex=document.getElementById('ex'),xr=document.getElementById('xr'),sh=document.getElementById('sh'),lb=document.getElementById('lbl');
const stand={checked:false};  // no desk feet: Meebo lies flat on the desk
const off=k=>{const e=+ex.value*40;if(k.startsWith('desk_stand'))return 0;return k==='key_cap_left'||k==='key_cap_right'?2.4*e:k==='front_shell'||k==='reset'?2*e:k==='back_plate'?-0.6*e:0.7*e};
function apply(){
  for(const [k,G] of Object.entries(groups)){G.position.z=off(k);if(k.startsWith('desk_stand'))G.visible=stand.checked;
    if(k==='front_shell'){G.visible=sh.checked;G.traverse(o=>{if(o.isMesh){o.material.transparent=xr.checked;o.material.opacity=xr.checked?0.3:1;o.material.depthWrite=!xr.checked;}});}}
  lab.style.display=lb.checked?'':'none';
  if(window.kick)window.kick();
}
[ex,xr,sh,lb,stand].forEach(e=>e.oninput=e.onchange=apply);
const v=new THREE.Vector3();
function size(){const w=wrap.clientWidth,h=wrap.clientHeight;r.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();if(window.kick)window.kick();}
new ResizeObserver(size).observe(wrap);size();
let running=false;
function frame(){const moved=ctl.update();r.render(scene,cam);
  if(window.LABELS.length&&window.LABELS[0].el){const w=wrap.clientWidth,h=wrap.clientHeight;
    for(const l of window.LABELS){v.set(l.p[0],l.p[1],l.p[2]+off(l.k)).add(root.position).project(cam);
      l.el.style.left=((v.x+1)/2*w)+'px';l.el.style.top=((1-v.y)/2*h)+'px';l.el.style.position='absolute';l.el.style.opacity=v.z<1?1:0;l.ax=(v.x+1)/2*w;l.ay=(1-v.y)/2*h;}
    const sorted=[...window.LABELS].sort((a,b)=>parseFloat(a.el.style.left)-parseFloat(b.el.style.left));
    const half=Math.ceil(sorted.length/2);const columns=[sorted.slice(0,half),sorted.slice(half)];
    const reserved=document.querySelector('.bar').getBoundingClientRect().height+30;
    columns.forEach((col,side)=>col.sort((a,b)=>parseFloat(a.el.style.top)-parseFloat(b.el.style.top)).forEach((l,i)=>{
      l.el.style.width=Math.min(200,(w-28)/2)+'px';
      l.el.style.left=(side?w-12:12)+'px';
      l.el.style.transform=side?'translateX(-100%)':'none';
      l.el.style.top=(12+i*Math.min(52,(h-reserved-48)/Math.max(1,col.length-1)))+'px';
      l.side=side;
    }));
    const svg=document.getElementById('leads');let d='';
    for(const l of window.LABELS){const bw=parseFloat(l.el.style.width),ty=parseFloat(l.el.style.top)+l.el.offsetHeight/2;
      const tx=l.side?w-12-bw:12+bw;
      d+=`<path d="M${tx},${ty} L${l.ax},${l.ay}" stroke="currentColor" stroke-width="1" fill="none" opacity=".55"/><circle cx="${l.ax}" cy="${l.ay}" r="3" fill="currentColor"/>`;}
    svg.innerHTML=d;
    }

  if(moved)requestAnimationFrame(frame);else running=false;}
function kick(){if(!running){running=true;requestAnimationFrame(frame);}}
ctl.addEventListener('change',kick);window.kick=kick;kick();
</script></body></html>'''
args.html.resolve().write_text(html); print('viewer bytes',len(html))
