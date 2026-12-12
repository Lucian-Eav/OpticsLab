import { useEffect, useRef, type CSSProperties } from 'react';
export type FieldPalette = 'intensity' | 'signed' | 'phase' | 'height' | 'rgb';
export interface PlotPoint { x: number; y: number; value: number }
export interface FieldCanvasProps { data: Float32Array; width: number; height: number; xlim: [number, number]; ylim: [number, number]; xunit?: string; yunit?: string; palette?: FieldPalette; onPoint?: (point: PlotPoint) => void; className?: string; style?: CSSProperties }
export interface Curve { id: string; label: string; y: Float32Array; color?: string }
export interface CurveMark { x: number; label?: string; color?: string }
export interface CurveCanvasProps { x: Float32Array; curves: Curve[]; title?: string; xlabel?: string; ylabel?: string; marker?: number; marks?: CurveMark[]; onPoint?: (point: PlotPoint) => void; className?: string; style?: CSSProperties }
const paletteColor = (value: number, palette: FieldPalette): [number, number, number] => {
  if (!Number.isFinite(value)) return [30, 34, 46];
  if (palette === 'rgb') { const v = Math.max(0, Math.min(1, value)); return [255 * v, 255 * v, 255 * v]; }
  if (palette === 'phase') { const turns=value/(2*Math.PI), hue=(turns-Math.floor(turns))*6, c=230, x=c*(1-Math.abs(hue%2-1)); const colors: [number, number, number][] = [[c,x,0],[x,c,0],[0,c,x],[0,x,c],[x,0,c],[c,0,x]]; return colors[Math.floor(hue)%6]; }
  if (palette === 'height') { const v=Math.max(0,Math.min(1,value)); return v<0.5 ? [28+124*v,71+160*v,105-110*v] : [90+310*(v-.5),151+172*(v-.5),50+370*(v-.5)]; }
  if (palette === 'signed') { const v = Math.max(-1, Math.min(1, value)); return v >= 0 ? [245, 75 + 120 * (1-v), 85 + 140 * (1-v)] : [75 + 120 * (1+v), 125 + 100 * (1+v), 245]; }
  const v = 255*Math.sqrt(Math.max(0,Math.min(1,value))); return [v,v,v];
};
export function FieldCanvas({ data, width, height, xlim, ylim, xunit = '', yunit = '', palette = 'intensity', onPoint, className, style }: FieldCanvasProps) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => { const canvas = ref.current; if (!canvas || width < 1 || height < 1) return; const ctx = canvas.getContext('2d'); if (!ctx) return; const dpr = Math.max(1, window.devicePixelRatio || 1); const rect = canvas.getBoundingClientRect(); const cssW = Math.max(1, rect.width), cssH = Math.max(1, rect.height); canvas.width = Math.round(cssW*dpr); canvas.height = Math.round(cssH*dpr); ctx.scale(dpr,dpr); ctx.fillStyle='#10121a'; ctx.fillRect(0,0,cssW,cssH);
    const margin={l:58,r:14,t:14,b:42}, plotW=Math.max(1,cssW-margin.l-margin.r), plotH=Math.max(1,cssH-margin.t-margin.b); const image=ctx.createImageData(width,height);
    for(let i=0;i<width*height;i++){const [r,g,b]=palette==='rgb' ? [255*data[3*i],255*data[3*i+1],255*data[3*i+2]] : paletteColor(data[i] ?? NaN,palette), o=i*4; image.data[o]=r;image.data[o+1]=g;image.data[o+2]=b;image.data[o+3]=255;}
    const bitmap=document.createElement('canvas'); bitmap.width=width; bitmap.height=height; bitmap.getContext('2d')?.putImageData(image,0,0); ctx.imageSmoothingEnabled=palette==='rgb'; ctx.drawImage(bitmap,margin.l,margin.t,plotW,plotH);
    ctx.strokeStyle='#777f98';ctx.lineWidth=1;ctx.strokeRect(margin.l+.5,margin.t+.5,plotW,plotH);ctx.fillStyle='#9ba5bc';ctx.font='11px Segoe UI, sans-serif';ctx.textAlign='center';ctx.textBaseline='top';
    for(let i=0;i<=4;i++){const f=i/4,x=margin.l+plotW*f,y=margin.t+plotH*f;ctx.strokeStyle='#c0c7df30';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(x,margin.t);ctx.lineTo(x,margin.t+plotH);ctx.moveTo(margin.l,y);ctx.lineTo(margin.l+plotW,y);ctx.stroke();ctx.setLineDash([]);ctx.fillText((xlim[0]+(xlim[1]-xlim[0])*f).toPrecision(3),x,margin.t+plotH+7);ctx.textAlign='right';ctx.textBaseline='middle';ctx.fillText((ylim[1]-(ylim[1]-ylim[0])*f).toPrecision(3),margin.l-7,y);ctx.textAlign='center';ctx.textBaseline='top';}
    ctx.fillStyle='#a6afc4';ctx.fillText(xunit,margin.l+plotW/2,cssH-15);ctx.save();ctx.translate(13,margin.t+plotH/2);ctx.rotate(-Math.PI/2);ctx.fillText(yunit,0,0);ctx.restore();
  },[data,width,height,xlim,ylim,xunit,yunit,palette]);
  return <canvas ref={ref} className={className} style={{display:'block',width:'100%',height:'100%',minHeight:180,...style}} onClick={event=>{if(!onPoint)return;const r=event.currentTarget.getBoundingClientRect(),l=58,t=14,rgt=14,b=42,fx=Math.max(0,Math.min(1,(event.clientX-r.left-l)/(r.width-l-rgt))),fy=Math.max(0,Math.min(1,(event.clientY-r.top-t)/(r.height-t-b)));const ix=Math.min(width-1,Math.floor(fx*width)),iy=Math.min(height-1,Math.floor(fy*height));onPoint({x:xlim[0]+fx*(xlim[1]-xlim[0]),y:ylim[1]-fy*(ylim[1]-ylim[0]),value:data[iy*width+ix]??NaN});}}/>;
}
export function CurveCanvas({ x, curves, title, xlabel = '', ylabel = '', marker, marks = [], onPoint, className, style }: CurveCanvasProps) {
  const ref=useRef<HTMLCanvasElement>(null);
  useEffect(()=>{const canvas=ref.current;if(!canvas)return;const ctx=canvas.getContext('2d');if(!ctx)return;const dpr=Math.max(1,window.devicePixelRatio||1),rect=canvas.getBoundingClientRect(),w=Math.max(1,rect.width),h=Math.max(1,rect.height);canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);ctx.scale(dpr,dpr);ctx.fillStyle='#10121a';ctx.fillRect(0,0,w,h);
    const m={l:60,r:20,t:title?38:18,b:45},pw=w-m.l-m.r,ph=h-m.t-m.b;let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;for(const v of x){if(Number.isFinite(v)){xmin=Math.min(xmin,v);xmax=Math.max(xmax,v);}}for(const curve of curves)for(const v of curve.y){if(Number.isFinite(v)){ymin=Math.min(ymin,v);ymax=Math.max(ymax,v);}}if(!Number.isFinite(xmin)){xmin=0;xmax=1;}if(!Number.isFinite(ymin)){ymin=0;ymax=1;}if(xmin===xmax){xmin-=.5;xmax+=.5;}if(ymin===ymax){ymin-=.5;ymax+=.5;}const px=(v:number)=>m.l+(v-xmin)/(xmax-xmin)*pw,py=(v:number)=>m.t+ph-(v-ymin)/(ymax-ymin)*ph;
    ctx.font='11px Segoe UI,sans-serif';ctx.fillStyle='#9ba5bc';ctx.strokeStyle='#c0c7df30';ctx.textAlign='center';ctx.textBaseline='top';for(let i=0;i<=5;i++){const f=i/5,xx=m.l+pw*f,yy=m.t+ph*f;ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(xx,m.t);ctx.lineTo(xx,m.t+ph);ctx.moveTo(m.l,yy);ctx.lineTo(m.l+pw,yy);ctx.stroke();ctx.setLineDash([]);ctx.fillText((xmin+(xmax-xmin)*f).toPrecision(3),xx,m.t+ph+7);ctx.textAlign='right';ctx.textBaseline='middle';ctx.fillText((ymax-(ymax-ymin)*f).toPrecision(3),m.l-7,yy);ctx.textAlign='center';ctx.textBaseline='top';}
    ctx.strokeStyle='#777f98';ctx.strokeRect(m.l+.5,m.t+.5,pw,ph);curves.forEach((curve,index)=>{ctx.beginPath();ctx.lineWidth=1.8;ctx.strokeStyle=curve.color??['#57b7ff','#e978ba','#56d8ad','#f3b34d'][index%4];let started=false;const n=Math.min(x.length,curve.y.length);for(let i=0;i<n;i++){if(!Number.isFinite(x[i])||!Number.isFinite(curve.y[i])){started=false;continue;}const xx=px(x[i]),yy=py(curve.y[i]);if(started)ctx.lineTo(xx,yy);else{ctx.moveTo(xx,yy);started=true;}}ctx.stroke();});
    const drawMark=(value:number,color:string,dash:number[])=>{const xx=px(value);if(xx<m.l||xx>m.l+pw)return;ctx.strokeStyle=color;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(xx,m.t);ctx.lineTo(xx,m.t+ph);ctx.stroke();ctx.setLineDash([]);};if(marker!==undefined)drawMark(marker,'#f2f4f8',[]);marks.forEach(mark=>drawMark(mark.x,mark.color??'#e6a23c',[5,4]));
    let lx=m.l;ctx.textBaseline='middle';for(let i=0;i<curves.length;i++){const c=curves[i],color=c.color??['#57b7ff','#e978ba','#56d8ad','#f3b34d'][i%4];ctx.fillStyle=color;ctx.fillRect(lx,m.t-10,14,2);ctx.fillStyle='#c5ccda';ctx.textAlign='left';ctx.fillText(c.label,lx+19,m.t-9);lx+=Math.min(160,ctx.measureText(c.label).width+34);}
    if(title){ctx.fillStyle='#f2f4f8';ctx.font='600 13px Segoe UI,sans-serif';ctx.textAlign='left';ctx.textBaseline='top';ctx.fillText(title,m.l,8);}ctx.fillStyle='#a6afc4';ctx.font='11px Segoe UI,sans-serif';ctx.textAlign='center';ctx.textBaseline='top';ctx.fillText(xlabel,m.l+pw/2,h-15);ctx.save();ctx.translate(13,m.t+ph/2);ctx.rotate(-Math.PI/2);ctx.fillText(ylabel,0,0);ctx.restore();
  },[x,curves,title,xlabel,ylabel,marker,marks]);
  return <canvas ref={ref} aria-label={title ?? '曲线图'} className={className} style={{display:'block',width:'100%',height:'100%',minHeight:180,...style}} onClick={event=>{
    if(!onPoint)return;
    const r=event.currentTarget.getBoundingClientRect(),ratio=(event.clientX-r.left-60)/(r.width-80);
    if(ratio<0 || ratio>1)return;
    let lo=Infinity,hi=-Infinity;
    for(const v of x)if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}
    let best=-1,distance=Infinity;const at=lo+ratio*(hi-lo);
    for(let i=0;i<x.length;i++){const d=Math.abs(x[i]-at);if(d<distance){best=i;distance=d;}}
    const y=curves.find(c=>Number.isFinite(c.y[best]))?.y[best];
    if(best>=0 && y!==undefined)onPoint({x:x[best],y,value:y});
  }}/>;
}
