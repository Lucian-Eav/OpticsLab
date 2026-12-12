import {useEffect,useRef,useState} from 'react';

export interface PlotSeries {label:string;color:string;x:number[];y:(number|null)[];mode?:'line'|'scatter'|'dashed';width?:number}
type Marker={x:number;label?:string};
function axis(lo:number,hi:number,count:number){
  if(lo===hi){const d=Math.abs(lo)*.05||1;lo-=d;hi+=d}
  const raw=(hi-lo)/count,unit=10**Math.floor(Math.log10(raw));
  const step=([1,2,5,10].find(n=>n*unit>=raw)??10)*unit;
  const start=Math.floor(lo/step)*step,end=Math.ceil(hi/step)*step;
  return {start,end,ticks:Array.from({length:1+Math.round((end-start)/step)},(_,i)=>start+i*step)};
}
const fmt=(v:number)=>String(+v.toPrecision(6));
export function AnalysisPlot({series,title,xlabel,ylabel,vline,zeroLine,markers,fillEnvelope}:{series:PlotSeries[];title?:string;xlabel?:string;ylabel?:string;vline?:Marker;zeroLine?:boolean;markers?:Marker[];fillEnvelope?:boolean}){
  const ref=useRef<HTMLCanvasElement>(null),lookup=useRef<(x:number,y:number)=>{x:number;y:number}|null>(()=>null);
  const [pointer,point]=useState<{x:number;y:number;px:number;py:number}>();
  useEffect(()=>{const canvas=ref.current;if(!canvas)return;
    function draw(){if(!canvas)return;const {width:w,height:h}=canvas.getBoundingClientRect(),dpr=devicePixelRatio||1;
      canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);const c=canvas.getContext('2d');if(!c)return;c.scale(dpr,dpr);
      let xl=Infinity,xh=-Infinity,yl=Infinity,yh=-Infinity;
      for(const s of series)s.x.forEach((x,i)=>{const y=s.y[i];if(y!=null&&Number.isFinite(x)&&Number.isFinite(y)){xl=Math.min(xl,x);xh=Math.max(xh,x);yl=Math.min(yl,y);yh=Math.max(yh,y)}});
      lookup.current=()=>null;if(xl>xh)return;if(zeroLine){yl=Math.min(0,yl);yh=Math.max(0,yh)}
      const a=axis(xl,xh,w<400?3:6),b=axis(yl,yh,4),L=58,T=22,R=w-24,B=h-36;
      const X=(x:number)=>L+(R-L)*(x-a.start)/(a.end-a.start),Y=(y:number)=>B-(B-T)*(y-b.start)/(b.end-b.start);
      lookup.current=(px,py)=>px<L||px>R||py<T||py>B?null:{x:a.start+(px-L)/(R-L)*(a.end-a.start),y:b.start+(B-py)/(B-T)*(b.end-b.start)};
      const light=document.documentElement.dataset.theme==='light';
      c.font='11px sans-serif';c.fillStyle=light?'#465069':'#aeb4c7';c.strokeStyle=light?'#DCE2EF':'#303444';
      const line=(x:number,y:number,x2:number,y2:number)=>{c.beginPath();c.moveTo(x,y);c.lineTo(x2,y2);c.stroke()};
      c.textAlign='center';for(const t of a.ticks){line(X(t),T,X(t),B);c.fillText(fmt(t),X(t),B+16)}
      c.textAlign='right';for(const t of b.ticks){line(L,Y(t),R,Y(t));c.fillText(fmt(t),L-6,Y(t)+3)}
      c.textAlign='center';c.fillText(xlabel??'',(L+R)/2,h-2);c.textAlign='left';c.fillText(ylabel??'',6,13);
      if(zeroLine){c.strokeStyle=light?'#8B95AC':'#7f879d';line(L,Y(0),R,Y(0))}
      const env=series[0];if(fillEnvelope&&env){c.fillStyle=light?'#6C3FC924':'#a986f535';c.beginPath();env.x.forEach((x,i)=>c.lineTo(X(x),Y(env.y[i]??0)));for(let i=env.x.length-1;i>=0;i--)c.lineTo(X(env.x[i]),Y(-(env.y[i]??0)));c.closePath();c.fill()}
      for(const s of series){c.strokeStyle=c.fillStyle=s.color;c.lineWidth=s.width??1.8;c.setLineDash(s.mode==='dashed'?[5,4]:[]);c.beginPath();let open=false;
        s.x.forEach((x,i)=>{const y=s.y[i];if(y==null||!Number.isFinite(y)||!Number.isFinite(x)){open=false;return}if(s.mode==='scatter'){c.fillRect(X(x)-1.5,Y(y)-1.5,3,3);return}if(open)c.lineTo(X(x),Y(y));else c.moveTo(X(x),Y(y));open=true});c.stroke()}
      c.strokeStyle=light?'#A66E1B':'#b89a67';c.fillStyle=light?'#8A5810':'#e8cb9c';c.setLineDash([2,4]);for(const m of [...(markers??[]),...(vline?[vline]:[])]){if(m.x<a.start||m.x>a.end)continue;line(X(m.x),T,X(m.x),B);c.textAlign=X(m.x)>w*.75?'right':'left';c.fillText(m.label??'',X(m.x),T+11)}
    }
    draw();const ro=new ResizeObserver(draw);ro.observe(canvas);
    const mo=new MutationObserver(draw);mo.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    return()=>{ro.disconnect();mo.disconnect();};
  },[series,title,xlabel,ylabel,vline,zeroLine,markers,fillEnvelope]);
  return <figure className="as-figure"><figcaption>{title}</figcaption><div className="as-plot-wrap"><canvas aria-label={title} ref={ref} className="as-plot" onMouseLeave={()=>point(undefined)} onMouseMove={e=>{const r=e.currentTarget.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top,v=lookup.current(px,py);point(v?{...v,px,py}:undefined)}}/>{pointer&&<><i className="as-cx" style={{left:pointer.px}}/><i className="as-cy" style={{top:pointer.py}}/><output className="as-crosshair">x {fmt(pointer.x)} · y {fmt(pointer.y)}</output></>}</div><div className="as-legend">{series.map((s,i)=><span key={i}><i style={{background:s.color}}/>{s.label}</span>)}</div></figure>
}
