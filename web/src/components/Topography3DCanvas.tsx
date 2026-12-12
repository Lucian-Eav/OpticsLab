import * as T from 'three';
import type {Frame} from '../api/types';
import {InstrumentViewport} from './InstrumentViewport';

function build(group:T.Group){
  const material=new T.ShaderMaterial({side:T.DoubleSide,vertexColors:true,
    vertexShader:`attribute float level; varying float h; varying vec3 tint;
      void main(){h=level;tint=color;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`varying float h;varying vec3 tint;
      void main(){float band=h*12.;float dist=abs(fract(band+.5)-.5);float w=max(fwidth(band),.001);
      float line=(1.-smoothstep(0.,w,dist))*smoothstep(.0001,.003,w);
      gl_FragColor=vec4(mix(tint,vec3(.83,.94,1.),.38*line),1.);
      #include <colorspace_fragment>
      }`});
  const mesh=new T.Mesh(new T.PlaneGeometry(),material);group.add(mesh);
  const ramp=['#37265b','#345e88','#248c91','#62bb84','#ece386'].map(v=>new T.Color(v)),color=new T.Color();
  return {update(frame:Frame){const p=frame.header.panels.find(v=>v.palette==='height');mesh.visible=!!p;if(!p)return;
    const values=frame.floats[p.blob],[rows,cols]=p.shape,w=p.xlim[1]-p.xlim[0],h=p.ylim[1]-p.ylim[0],s=4/Math.max(w,h);
    let geo=mesh.geometry;
    if(geo.parameters.widthSegments!==cols-1||geo.parameters.heightSegments!==rows-1){geo.dispose();geo=mesh.geometry=new T.PlaneGeometry(1,1,cols-1,rows-1);
      geo.setAttribute('color',new T.BufferAttribute(new Float32Array(values.length*3),3));geo.setAttribute('level',new T.BufferAttribute(new Float32Array(values.length),1));}
    let low=Infinity,high=-Infinity;for(const z of values){if(Number.isFinite(z)){low=Math.min(low,z);high=Math.max(high,z);}}
    const pos=geo.getAttribute('position'),colors=geo.getAttribute('color'),level=geo.getAttribute('level');
    for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){const n=y*cols+x,z=values[(rows-1-y)*cols+x],t=Number.isFinite(z)?(z-low)/(high-low||1):0;
      pos.setXYZ(n,(x/(cols-1)-.5)*w*s,(.5-y/(rows-1))*h*s,(Number.isFinite(z)?z-(low+high)/2:0)*s);
      const a=t*(ramp.length-1),i=Math.min(ramp.length-2,Math.floor(a));color.copy(ramp[i]).lerp(ramp[i+1],a-i);colors.setXYZ(n,color.r,color.g,color.b);level.setX(n,t);}
    pos.needsUpdate=colors.needsUpdate=level.needsUpdate=true;geo.computeBoundingSphere();}};
}
export function Topography3DCanvas({frame}:{frame:Frame}){return <InstrumentViewport data={frame} build={build}/>;}
