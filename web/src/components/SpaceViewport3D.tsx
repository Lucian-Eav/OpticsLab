import {useEffect,useRef,useState} from 'react';
import * as T from 'three';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import type {SpaceElement,SpaceScene,SpaceTrace,Vec3} from '../api/types';

type Props={bloom?:boolean;dprMax?:number;scene:SpaceScene;result?:SpaceTrace;selectedId:string;onSelect:(id:string)=>void;onMove:(id:string,p:Vec3)=>void};
const world=([x,y,z]:number[])=>new T.Vector3(x,z,-y);
const rad=T.MathUtils.degToRad;
function wavelength(n:number){
 const r=n<440?(440-n)/60:n<510?0:n<580?(n-510)/70:1;
 const g=n<440?0:n<490?(n-440)/50:n<580?1:n<645?(645-n)/65:0;
 const b=n<490?1:n<510?(510-n)/20:0;
 return new T.Color().setRGB(Math.max(0,r),Math.max(0,g),Math.max(0,b),T.SRGBColorSpace);
}
function dispose(root:T.Object3D){const materials=new Set<T.Material>(),geometries=new Set<T.BufferGeometry>();root.traverse(o=>{if(o instanceof T.Mesh||o instanceof T.Line){geometries.add(o.geometry);for(const m of Array.isArray(o.material)?o.material:[o.material])materials.add(m);}});geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());root.removeFromParent();}
const metal=(color:T.ColorRepresentation)=>new T.MeshStandardMaterial({color,metalness:.82,roughness:.24,envMapIntensity:1.35});
// Three r170 aliases reflectivity to IOR. Keep the physical index and tune specular strength separately.
const glassFinish={ior:1.52,specularIntensity:.92,clearcoat:1,clearcoatRoughness:.04,roughness:.07};
const glass=(color:T.ColorRepresentation)=>new T.MeshPhysicalMaterial({color,...glassFinish,envMapIntensity:1.6,transparent:true,opacity:.55,depthWrite:false,side:T.DoubleSide});
function makeOptic(e:SpaceElement,selected:boolean){
 const mount=new T.Group();mount.userData.id=e.id;mount.position.copy(world(e.position));
 if(e.position[2]>0){const post=new T.Mesh(new T.CylinderGeometry(1.8,2.3,e.position[2],12),metal('#818895'));post.position.y=-e.position[2]/2;mount.add(post);}
 const g=new T.Group();mount.add(g);const yaw=rad(e.yaw_deg),pitch=rad(e.pitch_deg),roll=rad(e.roll_deg);
 const n=world([Math.cos(yaw)*Math.cos(pitch),Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch)]),u=world([-Math.sin(yaw),Math.cos(yaw),0]),v=n.clone().cross(u);
 g.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(u,v,n));g.rotateZ(roll);
 const frame=metal('#3b414e'),radius=Math.max(4,Math.min(50,(e.params.diameter_mm||25.4)/2));
 function mesh(geometry:T.BufferGeometry,material:T.Material,x=0,y=0,z=0){const m=new T.Mesh(geometry,material);m.position.set(x,y,z);g.add(m);return m;}
 function ring(r:number,thickness:number,z:number,material:T.Material=frame){return mesh(new T.TorusGeometry(r,thickness,8,48),material,0,0,z);}
 function box(w:number,h:number,d:number,m:T.Material,x=0,y=0,z=0){return mesh(new T.BoxGeometry(w,h,d),m,x,y,z);}
 function disc(r:number,z:number,m:T.Material){return mesh(new T.CircleGeometry(r,48),m,0,0,z);}
 const teal=glass('#7bc9de'),violet=glass('#ac95df');
 if(e.kind==='source'){
  box(18,18,32,frame,0,0,-17);for(let k=0;k<5;k++)box(20,20,1.4,frame,0,0,-9-k*4);
  ring(6,1.8,-.5);disc(4.7,.2,new T.MeshBasicMaterial({color:wavelength(e.params.wavelength_nm)}));
 }else if(e.kind==='camera'||e.kind==='probe'){
  const w=Math.max(2,e.params.width_mm||12),rim=3,f=e.kind==='probe'?violet:frame;
  if(e.kind==='camera')box(w+rim*2,w+rim*2,11,f,0,0,5.5);
  for(const s of [-1,1]){box(w+rim*2,rim,2,f,0,s*(w+rim)/2,-.2);box(rim,w,2,f,s*(w+rim)/2,0,-.2);}
  box(w,w,.2,e.kind==='probe'?violet:metal('#64aebd'),0,0,-.15);
 }else if(e.kind==='mirror'||e.kind==='splitter'){
  box(radius*2,radius*2,2,e.kind==='splitter'?teal:frame);if(e.kind==='mirror')box(radius*1.9,radius*1.9,.2,new T.MeshStandardMaterial({color:'#d1d8e0',metalness:.98,roughness:.04,envMapIntensity:1.35}),0,0,-1.1);
 }else if(e.kind==='lens'){
  ring(radius,1.4,0);const profile=Array.from({length:25},(_,i)=>{const a=Math.PI*i/24;return new T.Vector2(Math.sin(a)*radius,Math.cos(a)*(e.params.f_mm>=0?2.8:1.1));});const shape=mesh(new T.LatheGeometry(profile,42),teal);shape.rotation.x=Math.PI/2;
 }else if(['film_stack','interface','air_gap','directional_coupler','ring_chip'].includes(e.kind)){
  box(25,14,4,frame);if(e.kind==='ring_chip'||e.kind==='directional_coupler'){box(22,1,1,metal('#c6a3ef'),0,2,-2.5);box(22,1,1,metal('#89d5d7'),0,-2,-2.5);if(e.kind==='ring_chip')ring(3,.6,-2.6);}else for(let i=0;i<(e.kind==='interface'?1:e.kind==='air_gap'?2:5);i++)box(21,12,.65,i%2?teal:violet,0,0,-3-i*1.1);
 }else{
  ring(radius,1.5,0);const tinted=['polarizer','waveplate','rotator','bandpass','nd_filter','phase_plate'].includes(e.kind);
  if(tinted){const colors:Record<string,string>={polarizer:'#98beee',waveplate:'#c5a8df',rotator:'#e0abd0',bandpass:'#98d6b6',nd_filter:'#646779',phase_plate:'#afa5ec'};disc(radius,-.1,glass(colors[e.kind]));if(['polarizer','waveplate','rotator'].includes(e.kind))box(1,radius*1.6,.3,frame,0,0,-.4);}
  else if(e.kind==='zone_plate'){for(let i=2;i<10;i++)ring(radius*Math.sqrt(i/10),.32,0);}
  else if(e.kind==='disk_stop')disc(Math.min(radius,e.params.stop_diameter_mm/2),0,frame);
  else if(e.kind==='grating'){for(let i=-4;i<=4;i++)box(.45,Math.sqrt(radius*radius-(i*radius/5)**2)*2,1,frame,i*radius/5);}
  else if(e.kind==='object'){box(1.5,radius,1,frame,-2);box(5,1.5,1,frame,0,radius/2);box(4,1.5,1,frame,0,1);}
  else if(e.kind==='slit'||e.kind==='double_slit'){for(const s of [-1,1])box(radius*.85,radius*1.5,1,frame,s*radius*.56);if(e.kind==='double_slit')box(radius*.12,radius*1.5,1,frame);}
  else if(e.kind==='aperture')ring(radius*.76,radius*.22,0);
 }
 if(selected){ring(Math.max(radius+3,17),.8,0,new T.MeshBasicMaterial({color:'#A986F5'}));g.add(new T.ArrowHelper(new T.Vector3(0,0,1),new T.Vector3(),30,0xa986f5));}
 // Constructors above share finishes only within this optic.
 for(const m of [frame,teal,violet]){let used=false;g.traverse(o=>{if(o instanceof T.Mesh&&o.material===m)used=true;});if(!used)m.dispose();}
 return mount;
}

export function SpaceViewport3D(props:Props){
 const exportView=useRef<()=>void>(()=>{});
 const host=useRef<HTMLDivElement>(null),latest=useRef(props),fitView=useRef<()=>void>(()=>{}),[error,setError]=useState('');latest.current=props;
 useEffect(()=>{const container=host.current!;let renderer:T.WebGLRenderer;
  try{renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});}catch{setError('WebGL 不可用，仍可使用右侧检查器设置台面元件。');return;}
  const canvas=renderer.domElement;container.appendChild(canvas);
  renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.outputColorSpace=T.SRGBColorSpace;
  const scene=new T.Scene();scene.background=new T.Color('#0d0e14');
  const room=new RoomEnvironment(),pmrem=new T.PMREMGenerator(renderer);
  const studio=pmrem.fromScene(room,.04);
  scene.environment=studio.texture;
  room.dispose();pmrem.dispose();
  const camera=new T.PerspectiveCamera(42,1,.1,20000),controls=new OrbitControls(camera,canvas);controls.enableDamping=true;camera.position.set(220,190,300);controls.maxPolarAngle=Math.PI*.49;
  scene.add(new T.HemisphereLight(0xf3f5ff,0x5f5464,2));const key=new T.DirectionalLight(0xffeedb,3);key.position.set(-120,220,80);scene.add(key);
  const tex=document.createElement('canvas');tex.width=64;tex.height=64;const ctx=tex.getContext('2d')!;ctx.fillStyle='#242837';ctx.fillRect(0,0,64,64);ctx.beginPath();ctx.arc(32,32,6,0,Math.PI*2);ctx.fillStyle='#687081';ctx.fill();ctx.beginPath();ctx.arc(32,31,5,0,Math.PI*2);ctx.fillStyle='#10121a';ctx.fill();const map=new T.CanvasTexture(tex);map.wrapS=map.wrapT=T.RepeatWrapping;map.repeat.set(176,176);map.colorSpace=T.SRGBColorSpace;
  const board=new T.Mesh(new T.BoxGeometry(4400,8,4400),new T.MeshStandardMaterial({map,roughness:.63,metalness:.48}));board.position.y=-4;scene.add(board);
  const axes=new T.Group();axes.add(new T.ArrowHelper(world([1,0,0]),new T.Vector3(),28,0xd17b72),new T.ArrowHelper(world([0,1,0]),new T.Vector3(),28,0x80c985),new T.ArrowHelper(world([0,0,1]),new T.Vector3(),28,0x799fe6));scene.add(axes);
  const items=new T.Group(),beams=new T.Group();scene.add(items,beams);const cache=new Map<string,{element:SpaceElement;selected:boolean;mesh:T.Group}>();let previous:Props|undefined;
  function update(p:Props){const live=new Set(p.scene.elements.map(e=>e.id));for(const [id,v] of cache)if(!live.has(id)){dispose(v.mesh);cache.delete(id);}
   for(const e of p.scene.elements){const selected=e.id===p.selectedId,old=cache.get(e.id);if(old?.element===e&&old.selected===selected)continue;if(old)dispose(old.mesh);const mesh=makeOptic(e,selected);items.add(mesh);cache.set(e.id,{element:e,selected,mesh});}
   if(p.bloom!==previous?.bloom||p.result!==previous?.result||p.scene!==previous?.scene){[...beams.children].forEach(dispose);const colors=new Map(p.scene.elements.filter(e=>e.kind==='source').map(e=>[e.id,wavelength(e.params.wavelength_nm)]));const first=colors.values().next().value||wavelength(532);
    for(const s of p.result?.segments||[]){const a=world(s.start),b=world(s.end),dir=b.clone().sub(a),length=dir.length();if(!length)continue;const strength=Math.sqrt(Math.max(.02,s.power)),color=colors.get(s.start_id)||first;if(s.hit_id)colors.set(s.hit_id,color);for(const [r,opacity] of (p.bloom===false?[[.36,.88]]:[[.36,.88],[1.15,.13],[2.4,.045]])){const m=new T.Mesh(new T.CylinderGeometry(r*strength,r*strength,length,10),new T.MeshBasicMaterial({color,transparent:true,opacity:Math.min(1,opacity*strength),depthWrite:false,blending:T.AdditiveBlending}));m.position.copy(a).lerp(b,.5);m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),dir.clone().normalize());beams.add(m);}}}
   previous=p;
  }
  function fit(){const bounds=new T.Box3().setFromObject(items);if(bounds.isEmpty())bounds.set(new T.Vector3(-70,0,-45),new T.Vector3(70,60,45));const sphere=bounds.getBoundingSphere(new T.Sphere()),radius=Math.max(30,sphere.radius),direction=camera.position.clone().sub(controls.target).normalize(),distance=radius*1.25/Math.sin(rad(camera.fov/2))*Math.max(1,1/camera.aspect);controls.target.copy(sphere.center);camera.position.copy(sphere.center).addScaledVector(direction,distance);controls.update();}fitView.current=fit;
  exportView.current=()=>{
   const ratio=renderer.getPixelRatio();
   try{
    renderer.setPixelRatio(Math.max(2,ratio));
    renderer.render(scene,camera);
    const link=document.createElement('a');
    link.download='OpticsLab-3D-'+new Date().toISOString().replace(/[:.]/g,'-')+'.png';
    link.href=canvas.toDataURL('image/png');link.click();
   }finally{renderer.setPixelRatio(ratio);renderer.render(scene,camera);}
  };
  const resize=()=>{
   renderer.setPixelRatio(Math.min(window.devicePixelRatio,latest.current.dprMax??1.5));
   const w=Math.max(1,container.clientWidth),h=Math.max(1,container.clientHeight);camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);};resize();update(latest.current);fit();const ob=new ResizeObserver(resize);ob.observe(container);
  const picker=new T.Raycaster(),plane=new T.Plane(),hit=new T.Vector3();let drag:{id:string;start:Vec3;offset:T.Vector3;y:number;units:number}|undefined;
  function aim(e:PointerEvent){const r=canvas.getBoundingClientRect();picker.setFromCamera(new T.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),camera);}
  function down(e:PointerEvent){if(e.button!==0)return;aim(e);let target:T.Object3D|null=picker.intersectObjects(items.children,true)[0]?.object||null;while(target&&!target.userData.id)target=target.parent;if(!target)return;const id=target.userData.id as string,el=cache.get(id)!.element,start=world(el.position);plane.set(new T.Vector3(0,1,0),-start.y);if(!picker.ray.intersectPlane(plane,hit))return;drag={id,start:el.position,offset:start.clone().sub(hit),y:e.clientY,units:2*start.distanceTo(camera.position)*Math.tan(rad(camera.fov/2))/canvas.clientHeight};latest.current.onSelect(id);controls.enabled=false;e.stopImmediatePropagation();canvas.setPointerCapture(e.pointerId);}
  function move(e:PointerEvent){if(!drag)return;const {id,start,offset,units,y}=drag;if(e.shiftKey){latest.current.onMove(id,[start[0],start[1],T.MathUtils.clamp(start[2]+(y-e.clientY)*units,0,2000)]);return;}aim(e);if(picker.ray.intersectPlane(plane,hit)){hit.add(offset);latest.current.onMove(id,[T.MathUtils.clamp(hit.x,-2000,2000),T.MathUtils.clamp(-hit.z,-2000,2000),start[2]]);}}
  function up(){drag=undefined;controls.enabled=true;}const events=new AbortController();canvas.addEventListener('pointerdown',down,{capture:true,signal:events.signal});canvas.addEventListener('pointermove',move,{signal:events.signal});canvas.addEventListener('lostpointercapture',up,{signal:events.signal});
  renderer.setAnimationLoop(()=>{const p=latest.current;if(p.dprMax!==previous?.dprMax)resize();
   if(p!==previous&& (p.bloom!==previous?.bloom||p.dprMax!==previous?.dprMax||p.scene!==previous?.scene||p.result!==previous?.result||p.selectedId!==previous?.selectedId))update(p);controls.update();renderer.render(scene,camera);});return()=>{events.abort();renderer.setAnimationLoop(null);ob.disconnect();controls.dispose();dispose(scene);map.dispose();studio.dispose();exportView.current=()=>{};renderer.dispose();canvas.remove();};
 },[]);
 return <div className="w2-viewport" style={{position:'relative',minHeight:270,height:'42vh'}}><div ref={host} style={{position:'absolute',inset:0}}/>{error&&<p role="status">{error}</p>}<div className="w2-viewport-tools" style={{position:'absolute',inset:'8px 8px auto',display:'flex',gap:8,alignItems:'center',flexWrap:'wrap',pointerEvents:'none'}}><button style={{background:'#242838',pointerEvents:'auto'}} onClick={()=>fitView.current()}>适配视野</button>
  <button style={{pointerEvents:'auto'}} disabled={!!error} title="导出高清 3D 图 (.png)" onClick={()=>exportView.current()}>导出 3D 图</button>
  <small>左键旋转 · 滚轮缩放 · 拖动器件平移 · Shift 拖动升降</small></div></div>;
}
