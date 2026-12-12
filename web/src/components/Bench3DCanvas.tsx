import { useRef } from 'react';
import * as T from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { ThreeViewportShell, type ThreeViewportContext } from '@physicslab/ui';
import type { Bench, MeshData, ScreenData } from '../api/types';

const vector=(values:number[])=>new T.Vector3().fromArray(values);
function texture(w:number,h:number,paint:(ctx:CanvasRenderingContext2D)=>void){
  const c=document.createElement('canvas');c.width=w;c.height=h;
  paint(c.getContext('2d')!);return new T.CanvasTexture(c);
}
function breadboard(){
  const board=new T.Group();
  const grain=texture(2048,784,c=>{
    c.fillStyle='#30333a';c.fillRect(0,0,2048,784);
    for(let y=0;y<784;y++){c.fillStyle=`rgba(220,225,230,${Math.random()*.055})`;c.fillRect(Math.random()*40,y,2048,1);}
    for(let y=37;y<750;y+=50)for(let x=24;x<2030;x+=50){
      const bevel=c.createLinearGradient(x-5,y-6,x+5,y+6);bevel.addColorStop(0,'#101218');bevel.addColorStop(1,'#757985');
      c.fillStyle=bevel;c.beginPath();c.arc(x,y,6,0,2*Math.PI);c.fill();c.fillStyle='#090a0e';c.beginPath();c.arc(x,y,3.8,0,2*Math.PI);c.fill();
    }
    c.fillStyle='#a8acba';c.font='12px sans-serif';
    for(let i=0;i<1000;i++){const x=24+i*2;c.fillRect(x,780,1,-(i%50===0?15:i%5===0?9:4));if(i%50===0)c.fillText(String(i),x+3,767);}
  });grain.colorSpace=T.SRGBColorSpace;
  const steel=new T.Mesh(new RoundedBoxGeometry(10.2,3.9,.2,3,.035),new T.MeshStandardMaterial({color:0x50545d,metalness:.86,roughness:.28}));steel.position.z=-.103;board.add(steel);
  board.add(new T.Mesh(new T.PlaneGeometry(10.13,3.83),new T.MeshStandardMaterial({map:grain,bumpMap:grain,bumpScale:.008,metalness:.57,roughness:.72})));
  return board;
}
// Three r170 aliases reflectivity to IOR. Keep the physical index and tune specular strength separately.
const glassFinish={ior:1.52,specularIntensity:.92,clearcoat:1,clearcoatRoughness:.04,roughness:.07};
function apparatus(m:MeshData){
  const g=new T.BufferGeometry();
  for(const [name,values] of Object.entries({position:m.positions,normal:m.normals,color:m.colors}))g.setAttribute(name,new T.Float32BufferAttribute(values,3));
  const common={vertexColors:true,side:m.double?T.DoubleSide:T.FrontSide};
  const finishes={metal:[.72,.28,1.25],mirror:[.98,.04,1.6],matte:[.22,.58,1]};
  const material=m.material==='glass'?new T.MeshPhysicalMaterial({...common,...glassFinish,envMapIntensity:1.55,transparent:true,opacity:.42,depthWrite:false,side:T.DoubleSide}):new T.MeshStandardMaterial({...common,metalness:finishes[m.material][0],roughness:finishes[m.material][1],envMapIntensity:finishes[m.material][2],opacity:m.alpha/255,transparent:m.alpha<255});
  return new T.Mesh(g,material);
}
function receiver(s:ScreenData){
  const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(s.vertices.flat(),3));g.setIndex([0,1,2,0,2,3]);g.setAttribute('uv',new T.Float32BufferAttribute([0,1,1,1,1,0,0,0],2));g.computeVertexNormals();
  const map=new T.TextureLoader().load(s.data_url);map.colorSpace=T.SRGBColorSpace;
  return new T.Mesh(g,new T.MeshStandardMaterial({map,emissiveMap:map,emissive:0xffffff,color:0x080808,side:T.DoubleSide}));
}
function dispose(object:T.Object3D){
  object.traverse(child=>{if(child instanceof T.Mesh){child.geometry.dispose();const material=child.material as T.MeshStandardMaterial;material.map?.dispose();material.dispose();}});object.removeFromParent();
}
function lightPaths(data:Bench,bloom:boolean){
  const group=new T.Group(),up=new T.Vector3(0,1,0);
  const flows:((time:number,playing:boolean)=>void)[]=[];
  const glow=(color:string,opacity:number)=>new T.MeshBasicMaterial({color,opacity,transparent:true,depthWrite:false,blending:T.AdditiveBlending});
  function pulses(curve:T.Curve<T.Vector3>,color:string,power:number){
    const length=curve.getLength(),count=Math.min(6,Math.ceil(length/2.1));
    for(let i=0;i<count;i++){
      const m=new T.Mesh(new T.SphereGeometry(1,12,8),glow(color,.84*Math.sqrt(power)));m.scale.set(.024,.14,.024);group.add(m);
      flows.push((time,playing)=>{m.visible=playing;if(!playing)return;const t=(time*.85/length+i/count)%1;m.position.copy(curve.getPointAt(t));m.quaternion.setFromUnitVectors(up,curve.getTangentAt(t));});
    }
  }
  for(const b of data.beams){const a=vector(b.a),end=vector(b.b),dir=end.clone().sub(a),len=dir.length();if(!len||b.power<=0)continue;
    for(const [scale,alpha] of (bloom?[[1.4,.04],[.65,.12],[.14,.82]]:[[.14,.82]])){const mesh=new T.Mesh(new T.CylinderGeometry(b.spread*scale,b.radius*scale,len,24,1,true),glow(b.color,alpha*Math.sqrt(b.power)));mesh.quaternion.setFromUnitVectors(up,dir.normalize());mesh.position.copy(a).lerp(end,.5);group.add(mesh);}pulses(new T.LineCurve3(a,end),b.color,b.power);
  }
  for(const p of data.paths){const curve=new T.CurvePath<T.Vector3>();for(let i=1;i<p.points.length;i++){const a=vector(p.points[i-1]),b=vector(p.points[i]);if(a.distanceToSquared(b)>1e-12)curve.add(new T.LineCurve3(a,b));}if(!curve.curves.length||p.power<=0)continue;
    for(const [r,alpha] of (bloom?[[.017,.05],[.009,.18],[.004,.85]]:[[.004,.85]]))group.add(new T.Mesh(new T.TubeGeometry(curve,Math.max(16,p.points.length*2),p.width*r,6,false),glow(p.color,alpha*Math.sqrt(p.power))));if(p.flow)pulses(curve,p.color,p.power);
  }
  for(const s of data.shadows){const map=texture(64,64,c=>{const g=c.createRadialGradient(32,32,0,32,32,32);g.addColorStop(0,'#000b');g.addColorStop(1,'transparent');c.fillStyle=g;c.fillRect(0,0,64,64);});const shadow=new T.Mesh(new T.PlaneGeometry(2*s.radius,1.4*s.radius),new T.MeshBasicMaterial({map,transparent:true,depthWrite:false}));shadow.position.set(s.x,s.y,.003);group.add(shadow);}
  return {group,flows};
}
interface Props { data:Bench; playing:boolean; reset:number; onDragParameter:(key:string,value:number)=>void; bloom?:boolean; dprMax?:number }
export function Bench3DCanvas(props:Props){
  const latest=useRef(props),overlay=useRef<HTMLDivElement>(null);latest.current=props;
  function ready({scene,camera,renderer}:ThreeViewportContext){
    const canvas=renderer.domElement,layer=overlay.current!;
    const rim=new T.DirectionalLight(0xcce5ff,1.45);
    rim.position.set(4,6,3);scene.add(rim);
    const board=breadboard();scene.add(board,new T.HemisphereLight(0xe9efff,0x46404b,1.1));
    camera.up.set(0,0,1);camera.position.set(-7.9,-15.5,6.5);
    const controls=new OrbitControls(camera,canvas);controls.target.set(0,0,.8);controls.enablePan=false;controls.enableDamping=true;controls.minDistance=8;controls.maxDistance=36;controls.maxPolarAngle=Math.PI*.48;controls.update();controls.saveState();
    const cache=new Map<MeshData|ScreenData,T.Mesh>();let paths:ReturnType<typeof lightPaths>|undefined;
    let previousBloom:boolean|undefined,previous:Bench|undefined,lastReset=latest.current.reset,time=0,last=0;
    const project=(a:T.Vector3)=>{const p=a.clone().project(camera);return new T.Vector2((1+p.x)*canvas.clientWidth/2,(1-p.y)*canvas.clientHeight/2);};
    let tags:{el:HTMLElement;pos:T.Vector3;handle:boolean}[]=[];
    let drag:{key:string;value:number;start:T.Vector2;dir:T.Vector2}|undefined;
    const local=(e:PointerEvent)=>{const r=canvas.getBoundingClientRect();return new T.Vector2(e.clientX-r.left,e.clientY-r.top);};
    const down=(e:PointerEvent)=>{const point=local(e);for(const h of latest.current.data.handles){const pos=vector(h.anchor),p=project(pos);if(p.distanceTo(point)>15)continue;const axis=vector(h.axis),step=.05/Math.max(axis.length(),1e-10),dir=project(pos.addScaledVector(axis,step)).sub(p).divideScalar(step);if(dir.lengthSq()<1e-10)continue;
      drag={key:h.key,value:h.value,start:point,dir};controls.enabled=false;e.stopImmediatePropagation();canvas.setPointerCapture(e.pointerId);break;}};
    const move=(e:PointerEvent)=>{if(drag)latest.current.onDragParameter(drag.key,drag.value+local(e).sub(drag.start).dot(drag.dir)/drag.dir.lengthSq());};
    const end=()=>{drag=undefined;controls.enabled=true;};const reset=()=>controls.reset();const events=new AbortController();
    canvas.addEventListener('pointerdown',down,{capture:true,signal:events.signal});canvas.addEventListener('pointermove',move,{signal:events.signal});canvas.addEventListener('lostpointercapture',end,{signal:events.signal});canvas.addEventListener('dblclick',reset,{signal:events.signal});
    renderer.setAnimationLoop(now=>{
      const {data,bloom=true,playing,reset:resetId}=latest.current;
      if(previous!==data||previousBloom!==bloom){
        if(paths)dispose(paths.group);
        paths=lightPaths(data,bloom);scene.add(paths.group);previousBloom=bloom;
      }
      if(previous!==data){
        const live=new Set<MeshData|ScreenData>([...data.meshes,...data.screens]);
        for(const [key,m] of cache)if(!live.has(key)){dispose(m);cache.delete(key);}
        for(const key of live)if(!cache.has(key)){const m='positions' in key?apparatus(key):receiver(key);cache.set(key,m);scene.add(m);}
        layer.replaceChildren();
        tags=[...data.labels.map(l=>({pos:l.pos,text:l.text,handle:false})),...data.handles.map(h=>({pos:h.anchor,text:'',handle:true}))].map(t=>{const el=document.createElement('span');el.className=t.handle?'bench-handle':'bench-label';el.textContent=t.text;layer.append(el);return {...t,el,pos:vector(t.pos)};});previous=data;
      }
      if(resetId!==lastReset){reset();lastReset=resetId;}controls.update();camera.fov=2*Math.atan(Math.max(4.6,11.7/camera.aspect)/37)*180/Math.PI;camera.updateProjectionMatrix();camera.updateMatrixWorld();
      const boxes:{x:number;y:number;w:number;h:number}[]=[];
      for(const {el,pos,handle} of tags){const p=project(pos),w=el.offsetWidth,h=el.offsetHeight;const x=T.MathUtils.clamp(p.x-w/2,2,Math.max(2,canvas.clientWidth-w-2));let y=p.y-(handle?h/2:h+15);if(!handle){while(y>=0&&boxes.some(b=>x<b.x+b.w+3&&x+w+3>b.x&&y<b.y+b.h+3&&y+h+3>b.y))y-=h+3;boxes.push({x,y,w,h});}el.style.visibility=y<0?'hidden':'visible';el.style.transform=`translate(${x}px,${y}px)`;}
      if(playing)time+=Math.min(.1,(now-last)/1000);last=now;paths?.flows.forEach(update=>update(time,playing));renderer.render(scene,camera);
    });
    return ()=>{events.abort();controls.dispose();cache.forEach(dispose);if(paths)dispose(paths.group);rim.removeFromParent();dispose(board);layer.replaceChildren();};
  }
  return <ThreeViewportShell dprMax={props.dprMax} onReady={ready}><div className="bench-overlay" ref={overlay}/></ThreeViewportShell>;
}
