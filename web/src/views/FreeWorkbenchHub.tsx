import type {CurveDraft} from '../api/types';
import type {OpticsClient} from '../api/client';
import type {AxisBench,RayScene,SpaceScene,WorkbenchesMeta} from '../api/types';
import type {Editor} from '../workbench/documents';
import {SpaceWorkbench} from './SpaceWorkbench';
import {AxisWorkbench} from './AxisWorkbench';
import {RayWorkbench} from './RayWorkbench';

export type BenchTab='space'|'axis'|'ray';
interface Props {bloom?:boolean;dprMax?:number;onCaptureCurves:(items:CurveDraft[])=>void;onOpenAnalysis:()=>void;client:OpticsClient;meta:WorkbenchesMeta;space:Editor<SpaceScene>;axis:Editor<AxisBench>;ray:Editor<RayScene>;tab:BenchTab;setTab:(t:BenchTab)=>void;onEnterExperiment:(key:string)=>void;onOpenAssistant:()=>void;onSendToAnalysis:()=>void}
const tabs:Record<BenchTab,string>={space:'三维自由光路',axis:'二维同轴台',ray:'二维几何追迹台'};
export function FreeWorkbenchHub(p:Props){const shared={onCaptureProfile:(c:CurveDraft)=>p.onCaptureCurves([c]),onOpenAnalysis:p.onOpenAnalysis,client:p.client,meta:p.meta};return <section className="w2-hub pl-fade-in"><nav className="w2-tabs" aria-label="自由光路工作台">{(Object.keys(tabs) as BenchTab[]).map(k=><button key={k} aria-current={p.tab===k} onClick={()=>p.setTab(k)}>{tabs[k]}{p[k].dirty?' *':''}</button>)}</nav>{p.tab==='space'?<SpaceWorkbench bloom={p.bloom} dprMax={p.dprMax} {...shared} e={p.space} onEnterExperiment={p.onEnterExperiment} onOpenAssistant={p.onOpenAssistant}/>:p.tab==='axis'?<AxisWorkbench {...shared} e={p.axis} onSendToAnalysis={p.onSendToAnalysis}/>:<RayWorkbench {...shared} e={p.ray}/>}</section>;}
