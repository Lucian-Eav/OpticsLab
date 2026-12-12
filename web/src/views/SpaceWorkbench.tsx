import {useMemo,useState} from 'react';
import type {CurveDraft} from '../api/types';
import type {OpticsClient} from '../api/client';
import type {SpaceScene,SpaceElement,Vec3,WorkbenchesMeta} from '../api/types';
import {SpaceViewport3D} from '../components/SpaceViewport3D';
import {DetectorPanel} from '../components/DetectorPanel';
import {CameraSelect,ElementList,ErrorLine,NumberControl,Params,Toolbar,elementLabels,confirmReplace,useDocAction} from '../workbench/Controls';
import {useSolve,type Editor} from '../workbench/documents';
import {SpaceComparison} from './SpaceComparison';

export function SpaceWorkbench({bloom,dprMax,onCaptureProfile,onOpenAnalysis,client,meta,e,onEnterExperiment,onOpenAssistant}:{bloom?:boolean;dprMax?:number;onCaptureProfile:(c:CurveDraft)=>void;onOpenAnalysis:()=>void;client:OpticsClient;meta:WorkbenchesMeta;e:Editor<SpaceScene>;onEnterExperiment:(key:string)=>void;onOpenAssistant:()=>void}){
  const [query,setQuery]=useState(''),[shelf,setShelf]=useState(meta.space.shelves[0]?.name||''),[coverage,setCoverage]=useState(false),action=useDocAction(e.doc);
  const labels=useMemo(()=>elementLabels(e.doc.elements,meta.space.labels),[e.doc.elements,meta.space.labels]);
  const selected=e.doc.elements.find(x=>x.id===e.selectedId), camera=e.doc.elements.find(x=>x.id===e.cameraId);
  const solve=useMemo(()=>()=>e.doc.elements.length?client.traceSpace(e.doc,e.cameraId||undefined):Promise.resolve(undefined),[client,e.doc,e.cameraId]);
  const trace=useSolve(solve),result=trace.result;
  const update=(id:string,change:(el:SpaceElement)=>SpaceElement)=>e.edit({...e.doc,elements:e.doc.elements.map(x=>x.id===id?change(x):x)});
  const patch=(id:string,key:string,value:number)=>update(id,x=>({...x,params:{...x.params,[key]:value}}));
  const pose=(id:string,key:'position'|'yaw_deg'|'pitch_deg'|'roll_deg',v:number|Vec3)=>update(id,x=>({...x,[key]:v}));
  const place=(kind:string)=>action.act(()=>client.placeSpaceElement(e.doc,e.selectedId,kind),r=>{e.edit(r.scene);e.select(r.added_id);});
  function load(name:string){if(name&&confirmReplace(e.dirty))void action.act(()=>client.spacePreset(name),r=>{e.load(r.scene,name);setCoverage(false);});}
  const shelves=query?Object.keys(meta.space.labels):meta.space.shelves.find(x=>x.name===shelf)?.kinds||[];
  return <div className="w2-workspace space-workspace"><Toolbar editor={e} blank={{format:'opticslab.space',version:1,length_unit:'mm',angle_unit:'deg',elements:[]}} upload={async t=>(await client.importSpace(t)).scene} save={d=>client.exportSpace(d)}>
    <label>示例光路 <select value="" onChange={ev=>load(ev.target.value)}><option value="">选择…</option>{meta.space.chapter_presets.map(ch=><optgroup key={ch.key} label={ch.name}>{ch.presets.map(p=><option key={p} value={p}>{p}</option>)}</optgroup>)}</select></label>
    <button onClick={()=>setCoverage(true)}>专题对照表</button><CameraSelect editor={e} labels={labels}/><button onClick={onOpenAssistant}>AI 助手</button>
  </Toolbar><ErrorLine value={action.error||trace.error}/><div className="w2-space-layout">
    <aside className="w2-sidebar"><h3>24 器件库</h3><input type="search" placeholder="搜索 24 种光学器件…" value={query} onChange={x=>setQuery(x.target.value)}/>{!query&&<div className="w2-shelves">{meta.space.shelves.map(x=><button key={x.name} aria-pressed={shelf===x.name} onClick={()=>setShelf(x.name)}>{x.name}</button>)}</div>}<div className="w2-tiles">{shelves.filter(k=>!query||meta.space.labels[k].includes(query)).map(k=><button key={k} onClick={()=>void place(k)}>{meta.space.labels[k]}</button>)}</div><ElementList elements={e.doc.elements} labels={labels} selected={e.selectedId} onSelect={e.select}/></aside>
    <main className="w2-space-center"><div className="w2-view3d"><SpaceViewport3D bloom={bloom} dprMax={dprMax} scene={e.doc} result={result} selectedId={e.selectedId} onSelect={e.select} onMove={(id,p)=>update(id,x=>({...x,position:p}))}/></div><DetectorPanel benchName={e.name} onCaptureProfile={onCaptureProfile} onOpenAnalysis={onOpenAnalysis} mode="space" result={result} updating={trace.updating} onFlipCamera={()=>camera&&pose(camera.id,'yaw_deg',normalAngle(camera.yaw_deg+180))}/></main>
    <aside className="w2-inspector">{selected?<><header><h3>{meta.space.labels[selected.kind]}</h3><button onClick={()=>{e.edit({...e.doc,elements:e.doc.elements.filter(x=>x.id!==selected.id)});e.select('');}}>删除</button></header><button onClick={()=>pose(selected.id,'yaw_deg',normalAngle(selected.yaw_deg+180))}>翻转 180°</button>{(['X','Y','Z'] as const).map((axis,i)=><NumberControl key={axis} label={`${axis} (mm)`} value={selected.position[i]} step={.1} slider min={i===2?0:-2000} max={2000} onChange={v=>{const p:[number,number,number]=[...selected.position];p[i]=v;pose(selected.id,'position',p);}}/>)}{(['yaw_deg','pitch_deg','roll_deg'] as const).map((k,i)=><NumberControl key={k} label={['偏航 (°)','俯仰 (°)','滚转 (°)'][i]} value={selected[k]} step={.1} min={k==='pitch_deg'?-90:-180} max={k==='pitch_deg'?90:180} onChange={v=>pose(selected.id,k,v)}/>)}<Params specs={meta.space.specs[selected.kind]||[]} params={selected.params} change={(k,v)=>patch(selected.id,k,v)}/></>:<p>选择器件以查看参数。</p>}</aside>
  </div>{coverage&&<SpaceComparison meta={meta} onClose={()=>setCoverage(false)} onLoad={load} onEnter={onEnterExperiment}/>}</div>;
}
export const normalAngle=(n:number)=>((n+180)%360+360)%360-180;
