import {useEffect,useRef,useState,type PointerEvent} from 'react';
import type {OpticsClient} from '../api/client';

const DEFAULT_N=96;
interface Props {client:OpticsClient; previous?:number[][]; close:()=>void; applied:(mask:number[][])=>void}
export function MaskEditorModal({client,previous,close,applied}:Props){
  const dialog=useRef<HTMLDialogElement>(null), canvas=useRef<HTMLCanvasElement>(null);
  const [size,setSize]=useState(previous?.length||DEFAULT_N);
  const [radius,setRadius]=useState(5),[white,setWhite]=useState(true),[ready,setReady]=useState(false),[error,setError]=useState('');
  const last=useRef<[number,number]|null>(null);
  function fill(sample:(x:number,y:number,n:number)=>number,n=size){
    const c=canvas.current!;c.width=n;c.height=n;
    const ctx=c.getContext('2d')!,img=ctx.createImageData(n,n);
    for(let y=0;y<n;y++)for(let x=0;x<n;x++){
      const i=4*(y*n+x);img.data.fill(Math.round(255*sample(x,y,n)),i,i+3);img.data[i+3]=255;
    }
    ctx.putImageData(img,0,0);
  }
  useEffect(()=>{
    dialog.current?.showModal();let live=true;
    (previous?Promise.resolve(previous):client.fetchDefaultMask().then(r=>r.mask)).then(mask=>{
      if(!live)return;
      const n=mask.length;
      if(!n||mask.some(row=>row.length!==n))throw Error('孔径掩模格式无效');
      setSize(n);
      fill((x,y)=>mask[y][x],n);setReady(true);
    }).catch(e=>{if(live)setError(String(e));});
    return ()=>{live=false;};
  },[client,previous]);
  function pixels(){return canvas.current!.getContext('2d')!.getImageData(0,0,size,size).data;}
  function draw(e:PointerEvent<HTMLCanvasElement>){
    const c=e.currentTarget,box=c.getBoundingClientRect(),ctx=c.getContext('2d')!;
    const x=(e.clientX-box.left)*size/box.width,y=(e.clientY-box.top)*size/box.height;
    ctx.strokeStyle=ctx.fillStyle=white?'white':'black';ctx.lineWidth=2*radius;ctx.lineCap='round';
    if(last.current){ctx.beginPath();ctx.moveTo(...last.current);ctx.lineTo(x,y);ctx.stroke();}
    ctx.beginPath();ctx.arc(x,y,radius,0,2*Math.PI);ctx.fill();last.current=[x,y];
  }
  function apply(){const data=pixels(),mask=Array.from({length:size},(_,y)=>Array.from({length:size},(_,x)=>data[4*(size*y+x)]/255));
    if(client.sendAction('set_painted_mask',{mask,select_freehand:true}))applied(mask);else setError('连接中断，请重试');}
  return <dialog className="mask-editor" ref={dialog} onCancel={close} aria-labelledby="mask-title">
    <header><h2 id="mask-title">自由绘制孔径</h2><small>{size} × {size}</small></header>
    <fieldset disabled={!ready}><div className="instrument-tools"><button aria-pressed={white} onClick={()=>setWhite(true)}>绘制透光</button><button aria-pressed={!white} onClick={()=>setWhite(false)}>擦除遮挡</button>
      <label>半径 {radius} px <input type="range" min="1" max="24" value={radius} onChange={e=>setRadius(+e.target.value)}/></label></div>
    <canvas ref={canvas} width={size} height={size} aria-label="孔径掩模" onPointerDown={e=>{if(!ready||!e.isPrimary||e.button!==0)return;e.currentTarget.setPointerCapture(e.pointerId);draw(e);}}
      onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))draw(e);}} onLostPointerCapture={()=>{last.current=null;}}/>
    <div className="instrument-tools"><button onClick={()=>fill((x,y,n)=>Number(Math.hypot(x-(n-1)/2,y-(n-1)/2)<n*0.24))}>圆形孔</button><button onClick={()=>fill((x,y,n)=>Number(Math.abs(Math.abs(x-(n-1)/2)-n*0.12)<Math.max(2,n*0.025)&&Math.abs(y-(n-1)/2)<n*0.28))}>双缝</button>
      <button onClick={()=>{const p=pixels();fill((x,y,n)=>1-p[4*(n*y+x)]/255);}}>反相</button><button onClick={()=>fill(()=>0)}>清空</button></div></fieldset>
    {error&&<p role="alert">{error}</p>}<footer><button onClick={close}>取消</button><button className="primary-control" disabled={!ready} onClick={apply}>应用到孔径</button></footer>
  </dialog>;
}
