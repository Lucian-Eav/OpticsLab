import {useMemo} from 'react';
import type {CurveDraft} from '../api/types';
import type {OpticsClient} from '../api/client';
import type {AxisBench,AxisElement,WorkbenchesMeta} from '../api/types';
import {AxisRail} from '../components/AxisRail';
import {DetectorPanel} from '../components/DetectorPanel';
import {CameraSelect,ElementList,ErrorLine,NumberControl,Params,Toolbar,elementLabels,confirmReplace,useDocAction} from '../workbench/Controls';
import {blankAxis,useSolve,type Editor} from '../workbench/documents';

export function AxisWorkbench({onCaptureProfile,onOpenAnalysis,client,meta,e,onSendToAnalysis}:{onCaptureProfile:(c:CurveDraft)=>void;onOpenAnalysis:()=>void;client:OpticsClient;meta:WorkbenchesMeta;e:Editor<AxisBench>;onSendToAnalysis:()=>void}){
 const labels=elementLabels(e.doc.elements,meta.axis.labels),selected=e.doc.elements.find(x=>x.id===e.selectedId);
 const state=useSolve(useMemo(()=>()=>client.solveAxis(e.doc,e.cameraId||undefined),[client,e.doc,e.cameraId])),action=useDocAction(e.doc);
 const add=(kind:string)=>{const z=Math.min(meta.axis.z_max_mm,(selected?.z_mm??-70)+70);const spec=meta.axis.specs[kind]||[];const item:AxisElement={id:crypto.randomUUID(),kind,z_mm:z,params:Object.fromEntries(spec.map(s=>[s.key,s.initial]))};e.edit({...e.doc,elements:[...e.doc.elements,item]});e.select(item.id);};
 const change=(id:string,fn:(x:AxisElement)=>AxisElement)=>e.edit({...e.doc,elements:e.doc.elements.map(x=>x.id===id?fn(x):x)});
 const focus=state.result?.focus;
 return <div className="w2-workspace"><Toolbar editor={e} blank={blankAxis} upload={async t=>(await client.importAxis(t)).bench} save={d=>client.exportAxis(d)}>
   <label>示例光路 <select value="" onChange={ev=>{const p=ev.target.value;if(p&&confirmReplace(e.dirty))void action.act(()=>client.axisPreset(p),r=>e.load(r.bench,p));}}><option value="">选择…</option>{meta.axis.presets.map(x=><option key={x}>{x}</option>)}</select></label><CameraSelect editor={e} labels={labels}/><button onClick={onSendToAnalysis}>发送至 ABCD 分析</button>
 </Toolbar><ErrorLine value={action.error||state.error}/><div className="w2-addbar">{Object.entries(meta.axis.labels).map(([k,label])=><button key={k} disabled={['source','object'].includes(k)&&e.doc.elements.some(el=>el.kind===k)} onClick={()=>add(k)}>{label}</button>)}</div>
 <div className="w2-axis-layout"><main className="w2-axis-main"><AxisRail bench={e.doc} result={state.result} selectedId={e.selectedId} onSelect={e.select} onMove={(id,z)=>change(id,x=>({...x,z_mm:z}))} min={meta.axis.z_min_mm} max={meta.axis.z_max_mm} labels={labels}/><DetectorPanel benchName={e.name} onCaptureProfile={onCaptureProfile} onOpenAnalysis={onOpenAnalysis} mode="axis" result={state.result} updating={state.updating}/></main>
 <aside className="w2-inspector"><ElementList elements={e.doc.elements} labels={labels} selected={e.selectedId} onSelect={e.select}/>{selected&&<><button onClick={()=>e.edit({...e.doc,elements:e.doc.elements.filter(x=>x.id!==selected.id)})}>删除</button><NumberControl label="轴向位置 z (mm)" value={selected.z_mm} min={meta.axis.z_min_mm} max={meta.axis.z_max_mm} slider onChange={z=>change(selected.id,x=>({...x,z_mm:z}))}/><Params specs={meta.axis.specs[selected.kind]||[]} params={selected.params} change={(k,v)=>change(selected.id,x=>({...x,params:{...x.params,[k]:v}}))}/></>}
 <button disabled={!focus||!e.cameraId||state.updating} onClick={()=>focus&&change(e.cameraId,x=>({...x,z_mm:focus.z_mm}))}>自动对焦到共轭像面</button></aside></div></div>;
}
