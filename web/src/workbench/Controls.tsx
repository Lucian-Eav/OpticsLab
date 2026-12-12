import {useRef,useState,type ReactNode} from 'react';
import type {Document,Editor} from './documents';
import type {WorkbenchKnobSpec} from '../api/types';
import {downloadJsonFile,readUploadedText} from '../utils/jsonFile';

export function Toolbar<D extends Document>({editor:e,blank,upload,save,children}:{editor:Editor<D>;blank:D;upload:(text:string)=>Promise<D>;save:(doc:D)=>Promise<{json_text:string}>;children?:ReactNode}){
  const file=useRef<HTMLInputElement>(null),[error,setError]=useState(''),[pending,setPending]=useState(false);
  const latest=useRef(e.doc);latest.current=e.doc;
  const run=async(action:()=>Promise<void>)=>{setPending(true);setError('');try{await action();}catch(ex){setError(String(ex));}finally{setPending(false);}};
  return <><header className="w2-toolbar"><strong>{e.name}</strong>{e.dirty&&<small>* 未保存</small>}
    <button disabled={pending} onClick={()=>{if(confirmReplace(e.dirty))e.load(blank,'未命名');}}>新建</button>
    <button disabled={pending} onClick={()=>file.current?.click()}>导入 JSON</button><input ref={file} type="file" accept=".json,application/json" hidden onChange={ev=>{const f=ev.target.files?.[0];ev.target.value='';if(!f||!confirmReplace(e.dirty))return;void run(async()=>{const doc=await upload(await readUploadedText(f));if(latest.current===e.doc)e.load(doc,f.name.replace(/\.json$/i,''));else throw Error('台面已更改，请重新导入');});}}/>
    <button disabled={pending} onClick={()=>void run(async()=>{const r=await save(e.doc);downloadJsonFile(e.name+'.json',r.json_text);if(latest.current===e.doc)e.markSaved(e.doc);})}>导出 JSON</button>
    <button title="撤销" aria-label="撤销" disabled={!e.past.length} onClick={e.undo}>↶</button><button title="重做" aria-label="重做" disabled={!e.future.length} onClick={e.redo}>↷</button>{children}</header><ErrorLine value={error}/></>;
}
export const confirmReplace=(dirty:boolean)=>!dirty||window.confirm('当前文档有未保存的编辑。放弃这些编辑并继续？');
export function ErrorLine({value}:{value:string}){return value?<p className="w2-error" role="alert">{value}</p>:null;}
export function NumberControl({label,value,min,max,step=0.1,onChange,slider=false}:{label:string;value:number;min?:number;max?:number;step?:number;onChange:(n:number)=>void;slider?:boolean}){
  return <label className="w2-number"><span>{label}</span><input aria-label={label} type="number" min={min} max={max} step={step} value={value} onChange={ev=>{const n=ev.target.valueAsNumber;if(Number.isFinite(n))onChange(n);}}/>{slider&&<input aria-label={label+' 滑块'} type="range" min={min} max={max} step={step} value={value} onChange={ev=>onChange(ev.target.valueAsNumber)}/>}</label>;
}
export function Params({specs,params,change}:{specs:WorkbenchKnobSpec[];params:Record<string,number>;change:(key:string,n:number)=>void}){return <>{specs.map(k=>k.choices?.length?<label key={k.key} className="w2-field">{k.label}<select value={params[k.key]} onChange={ev=>change(k.key,+ev.target.value)}>{k.choices.map((c,i)=><option key={i} value={i}>{c}</option>)}</select></label>:<NumberControl key={k.key} label={`${k.label} ${k.unit}`} value={params[k.key]} min={k.low} max={k.high} step={k.step} slider onChange={n=>change(k.key,n)}/>)}</>;}
export function elementLabels(elements:{id:string;kind:string}[],kinds:Record<string,string>){const counts:Record<string,number>={};return Object.fromEntries(elements.map(e=>[e.id,`${kinds[e.kind]} ${counts[e.kind]=(counts[e.kind]||0)+1}`]));}
export function ElementList({elements,labels,selected,onSelect}:{elements:{id:string}[];labels:Record<string,string>;selected:string;onSelect:(s:string)=>void}){return <><h3>台面元件 ({elements.length})</h3><div className="w2-list">{elements.map(e=><button key={e.id} aria-pressed={e.id===selected} onClick={()=>onSelect(e.id)}>{labels[e.id]}</button>)}</div></>;}
export function CameraSelect<D extends Document>({editor:e,labels,keys=['camera','probe']}:{editor:Editor<D>;labels:Record<string,string>;keys?:string[]}){return <label>探测器 <select value={e.cameraId} onChange={ev=>e.camera(ev.target.value)}>{!e.cameraId&&<option value="">无</option>}{e.doc.elements.filter(el=>keys.includes(el.kind)).map(el=><option key={el.id} value={el.id}>{labels[el.id]}</option>)}</select></label>;}
export function useDocAction<D extends Document>(doc:D){
  const latest=useRef(doc);latest.current=doc;const seq=useRef(0);const [error,setError]=useState('');
  async function act<T>(request:()=>Promise<T>,apply:(result:T)=>void){const n=++seq.current;setError('');try{const result=await request();if(seq.current!==n)return;if(latest.current!==doc)throw Error('台面已更改，请重试');apply(result);}catch(e){if(seq.current===n)setError(String(e));}}
  return {act,error};
}
