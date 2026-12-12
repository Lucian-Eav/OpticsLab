import * as T from 'three';
import {InstrumentViewport} from './InstrumentViewport';

type Params=Record<string,number>;
function build(group:T.Group){
  function line(count:number,color:number,segments=false){
    const geo=new T.BufferGeometry(),coords=new T.BufferAttribute(new Float32Array(count*3),3);
    geo.setAttribute('position',coords);const material=new T.LineBasicMaterial({color,toneMapped:false});
    const object=segments?new T.LineSegments(geo,material):new T.Line(geo,material);
    object.frustumCulled=false;group.add(object);return coords;
  }
  const samples=49,curve=193,ex=line(samples*6,0x73dee9,true),ey=line(samples*6,0xb38aff,true);
  const total=line(curve,0xf2e7b1),ellipse=line(curve,0xffc680),axis=line(2,0x8998ab);
  axis.setXYZ(0,0,0,-2.2);axis.setXYZ(1,0,0,2.2);
  const plane=new T.Mesh(new T.PlaneGeometry(2.9,2.9),new T.MeshBasicMaterial({color:0xb5a2ed,transparent:true,opacity:.12,side:T.DoubleSide,depthWrite:false}));group.add(plane);
  return {update(p:Params){
    // Jones bases x, y, (x+i y)/sqrt(2), (x-i y)/sqrt(2), with exp[i(kz-wt)].
    function channel(pol:number,amplitude:number,phase:number){
      const a=pol>=2?amplitude*Math.SQRT1_2:amplitude;
      const re=a*Math.cos(phase),im=a*Math.sin(phase),sign=pol===2?1:-1;
      return [pol===1?0:re,pol===1?0:im,pol===1?re:pol>=2?-sign*im:0,pol===1?im:pol>=2?sign*re:0];
    }
    const a=channel(p.pol1,p.ax,0),b=channel(p.pol2,p.ay,p.delta*Math.PI/180);
    const [xr,xi,yr,yi]=a.map((v,i)=>v+b[i]);
    const scale=1.3/Math.max(1,Math.hypot(xr,xi),Math.hypot(yr,yi));
    function field(turns:number){const cos=scale*Math.cos(2*Math.PI*turns),sin=scale*Math.sin(2*Math.PI*turns);return [xr*cos-xi*sin,yr*cos-yi*sin];}
    const zProbe=2*p.probe-2;plane.position.z=zProbe;
    for(let i=0;i<curve;i++){
      const u=i/(curve-1),[x,y]=field(2*u-p.time),[px,py]=field(p.probe-u);
      total.setXYZ(i,x,y,4*u-2);ellipse.setXYZ(i,px,py,zProbe);
    }
    for(let i=0;i<samples;i++){
      const u=i/(samples-1),z=4*u-2,[x,y]=field(2*u-p.time),n=6*i;
      for(const [attr,dx,dy] of [[ex,x,0],[ey,0,y]] as const){
        attr.setXYZ(n,0,0,z);attr.setXYZ(n+1,dx,dy,z);
        const wing=Math.min(.035,Math.hypot(dx,dy)*.15);
        for(let j=0;j<2;j++){attr.setXYZ(n+2+j*2,dx,dy,z);attr.setXYZ(n+3+j*2,dx-2*wing*Math.sign(dx),dy-2*wing*Math.sign(dy),z+(j?wing:-wing));}
      }
    }
    for(const attr of [total,ellipse,ex,ey])attr.needsUpdate=true;
  }};
}
interface Props {params:Params; scan:boolean; speed:number; toggle:()=>void; setSpeed:(v:number)=>void; adjust:(key:string,value:number)=>void}
export function VectorScope3D({params,scan,speed,toggle,setSpeed,adjust}:Props){
  return <InstrumentViewport data={params} build={build}><div className="scope-controls instrument-tools" aria-label="场演化控制">
    <button aria-pressed={scan} onClick={toggle}>{scan?'暂停':'播放'}</button><button onClick={()=>adjust('time',(params.time+.25)%1)}>¼ 周期</button>
    <select aria-label="场演化速度" value={speed} onChange={e=>setSpeed(+e.target.value)}>{[.25,.5,1,2].map(v=><option key={v} value={v}>{v}×</option>)}</select>
    <label>探针 z/λ <input type="range" min="0" max="2" step="0.01" value={params.probe} onChange={e=>adjust('probe',+e.target.value)}/><output>{params.probe.toFixed(2)}</output></label>
  </div></InstrumentViewport>;
}
