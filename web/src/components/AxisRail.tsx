import {useMemo,useRef} from 'react';
import type {PointerEvent} from 'react';
import type {AxisBench,AxisResult} from '../api/types';

interface Props {bench:AxisBench;result?:AxisResult;selectedId:string;onSelect:(id:string)=>void;onMove:(id:string,z:number)=>void;min:number;max:number;labels:Record<string,string>}
const glyph:Record<string,string>={
 source:'M-13 -8h20v16h-20z M7 -4h5v8H7 M-10 -5v10m3 -10v10',
 object:'M-4 14V-14H5m-9 9h7',lens:'M0 -17Q-10 0 0 17Q10 0 0 -17Z',
 aperture:'M-3 -16h6v11h-6z M-3 5h6v11h-6z',slit:'M-2 -16v13m4 -13v13m-4 6v13m4 -13v13',
 double_slit:'M-2 -16v8m0 4v8m0 4v8m4 -32v8m0 4v8m0 4v8',
 grating:'M-3 -15h6m-6 5h6m-6 5h6m-6 5h6m-6 5h6m-6 5h6m-6 5h6',
 polarizer:'M0 -15Q-7 0 0 15Q7 0 0 -15Z M-3 7l6 -14',waveplate:'M-3 -15h6v30h-6z M-5 9l10 -18',
 camera:'M-5 -10h16v20H-5z M-8 -6v12 M-1 -5h8v10h-8z'};
export function AxisRail({bench,result,selectedId,onSelect,onMove,min,max,labels}:Props){
 const svg=useRef<SVGSVGElement>(null),drag=useRef<{id:string;range:[number,number];offset:number}|null>(null);
 const range=useMemo<[number,number]>(()=>{
   const zs=bench.elements.map(e=>e.z_mm);if(result?.focus&&result.focus.z_mm>=min&&result.focus.z_mm<=max)zs.push(result.focus.z_mm);
   if(!zs.length)return [-100,100];const lo=Math.min(...zs),hi=Math.max(...zs),pad=Math.max(25,(hi-lo)*.15);
   return [Math.max(min,lo-pad),Math.min(max,hi+pad)];
 },[bench,result,min,max]);
 const [lo,hi]=drag.current?.range||range,x=(z:number)=>45+710*(z-lo)/(hi-lo||1);
 const svgX=(ev:PointerEvent)=>{const node=svg.current!,p=node.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;return p.matrixTransform(node.getScreenCTM()!.inverse()).x;};
 const start=(ev:PointerEvent,id:string,z:number)=>{ev.currentTarget.setPointerCapture(ev.pointerId);drag.current={id,range:[lo,hi],offset:svgX(ev)-x(z)};onSelect(id);};
 const stop=()=>{drag.current=null;};
 const raw=(hi-lo)/7,power=10**Math.floor(Math.log10(raw)),step=(raw/power>5?10:raw/power>2?5:raw/power>1?2:1)*power;
 const ticks:number[]=[];for(let z=Math.ceil(lo/step)*step;z<=hi;z+=step)ticks.push(z);
 return <svg ref={svg} role="img" aria-label="二维同轴光学导轨" className="axis-rail" viewBox="0 0 800 190" onPointerMove={ev=>{const d=drag.current;if(d){const z=d.range[0]+(svgX(ev)-d.offset-45)/710*(d.range[1]-d.range[0]);onMove(d.id,Math.max(min,Math.min(max,Math.round(z*100)/100)));}}} onPointerUp={stop} onPointerCancel={stop} onLostPointerCapture={stop}>
 <rect width="800" height="190" fill="#10121a"/><path d="M40 91H760" stroke="#8e895e" strokeDasharray="3 6"/><path d="M40 140H760" stroke="#7d8292" strokeWidth="3"/>
 {ticks.map(z=><g key={z}><path d={`M${x(z)} 134v16`} stroke="#838798"/><text x={x(z)} y="167" fill="#c0c1cc" fontSize="12" textAnchor="middle">{z}</text></g>)}<text x="767" y="167" fill="#aaa" fontSize="11">mm</text>
 {result?.focus&&x(result.focus.z_mm)>=0&&x(result.focus.z_mm)<=800&&<g><path d={`M${x(result.focus.z_mm)} 31v110`} stroke="#a986f5" strokeDasharray="5 4"/><text x={Math.min(680,Math.max(115,x(result.focus.z_mm)))} y="22" fill="#c6acee" textAnchor="middle" fontSize="11">共轭像面 z = {result.focus.z_mm.toFixed(2)} mm</text></g>}
 {bench.elements.map((e,i)=>{const active=e.id===selectedId;return <g key={e.id} transform={`translate(${x(e.z_mm)} 91)`} onPointerDown={ev=>start(ev,e.id,e.z_mm)} style={{cursor:'ew-resize'}}><title>{labels[e.id]} · {e.z_mm} mm</title><rect x="-13" y="-22" width="27" height="72" fill="transparent"/><path d="M0 14v33m-6 1h12" stroke="#737a91" strokeWidth="3"/><path d={glyph[e.kind]} fill={active?'#473958':'#243443'} stroke={active?'#cbb2ff':e.kind==='source'?'#e0b76c':'#9dcfce'} strokeWidth="2"/><text x="0" y={i%2?-24:-39} textAnchor="middle" fill={active?'#dcc1ff':'#c3c4cc'} fontSize="11">{labels[e.id]}</text></g>;})}</svg>;
}
