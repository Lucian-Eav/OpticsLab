import {useEffect,useMemo,useRef,useState} from 'react';
import {FieldCanvas,CurveCanvas} from '@physicslab/ui';
import type {Frame} from '../api/types';
export function Camera({frame}:{frame:Frame}){
  const ref=useRef<HTMLCanvasElement>(null),meta=frame.header.camera;
  useEffect(()=>{const c=ref.current,ctx=c?.getContext('2d');if(!c||!ctx||!meta)return;
    const [h,w]=meta.shape;c.width=w;c.height=h;const image=ctx.createImageData(w,h),rgb=frame.bytes[meta.blob];
    for(let i=0,j=0;i<rgb.length;i+=3,j+=4){image.data[j]=rgb[i];image.data[j+1]=rgb[i+1];image.data[j+2]=rgb[i+2];image.data[j+3]=255;}ctx.putImageData(image,0,0);
  },[frame,meta]);return <div className="camera"><canvas ref={ref}/><output>饱和像素 {meta?.clipped.toFixed(2)}%</output></div>;
}
export function Analysis({frame,adjust}:{frame:Frame;adjust:(key:string,value:number)=>void}){
  const [index,setIndex]=useState(0),{panels,trace}=frame.header,p=panels[index]??panels[0];
  const data=useMemo(()=>{if(!p)return null;const src=frame.floats[p.blob],out=new Float32Array(src.length),h=p.shape[0],stride=src.length/h;
    // Solver row zero is the physical bottom; FieldCanvas expects display order.
    for(let y=0;y<h;y++)out.set(src.subarray(y*stride,(y+1)*stride),(h-1-y)*stride);return out;},[frame,p]);
  return <div className="plots">{p&&data&&<div>{panels.length>1&&<select aria-label="场图" value={panels.indexOf(p)} onChange={e=>setIndex(+e.target.value)}>{panels.map((v,i)=><option key={i} value={i}>{v.name}</option>)}</select>}<FieldCanvas {...p} width={p.shape[1]} height={p.shape[0]} data={data} onPoint={v=>{if(p.pick_x)adjust(p.pick_x,v.x);if(p.pick_y)adjust(p.pick_y,v.y);}} style={{minHeight:0}}/></div>}<div><CurveCanvas {...trace} x={frame.floats[trace.x_blob]} marker={trace.marker??undefined} marks={trace.marks.map(([label,x])=>({label:String(label),x:Number(x)}))} curves={trace.curves.map(c=>({id:c.blob,label:c.name,y:frame.floats[c.blob]}))} onPoint={v=>{if(trace.pick_x)adjust(trace.pick_x,v.x);}} style={{minHeight:0}}/></div></div>;
}
