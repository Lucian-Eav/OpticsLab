import {useEffect,useState} from 'react';
import type {OpticsClient} from '../api/client';
import type {AbcdCascadeElement,AxisBench,CapturedCurve,WorkbenchesMeta} from '../api/types';
import {CurveFitTab} from '../components/analysis/CurveFitTab';import {CompareTab} from '../components/analysis/CompareTab';import {MaterialsTab} from '../components/analysis/MaterialsTab';import {PhotonicsTab} from '../components/analysis/PhotonicsTab';import {AbcdZosTab} from '../components/analysis/AbcdZosTab';
export interface CascadeDesign {title:string; elements:AbcdCascadeElement[]; wavelength_nm:number}
export type ImportedAbcd=CascadeDesign & {nonce:number};
export interface Snapshot {bench:AxisBench;camera:string;name:string}
export type AnalysisTab='fit'|'compare'|'materials'|'photonics'|'abcd_zos';
export function AnalysisView({onSendToAxisBench,onTabChange,client,meta,current,initial,capturedCurves,onRemoveCapturedCurve,onClearCapturedCurves,onCaptureCurve,initialTab='fit',onSendToAbcd}:{onSendToAxisBench?:(bench:AxisBench,name:string)=>void;onTabChange?:(tab:AnalysisTab)=>void;client:OpticsClient;meta:WorkbenchesMeta;current:Snapshot;initial?:Snapshot;capturedCurves:CapturedCurve[];onRemoveCapturedCurve:(id:string)=>void;onClearCapturedCurves:()=>void;onCaptureCurve:(curve:Omit<CapturedCurve,'id'|'capturedAt'>)=>void;initialTab?:AnalysisTab;onSendToAbcd:(snapshot:Snapshot)=>void}){
 const [importedAbcd,setImportedAbcd]=useState<ImportedAbcd>();
 function importDesign(design:CascadeDesign){
   setImportedAbcd(old=>({...design,nonce:(old?.nonce??0)+1}));
   setStudioTab('abcd_zos');
 }
 const [studioTab,setStudioTab]=useState<AnalysisTab>(initialTab);
 useEffect(()=>setStudioTab(initialTab),[initialTab]);
 useEffect(()=>onTabChange?.(studioTab),[studioTab,onTabChange]);
 return <main className="w2-analysis as-view pl-fade-in"><header className="as-header"><div><h2>数据与分析</h2><p>光学定量反演、曲线对比、材料色散与近轴矩阵工作台</p></div><div>已采集曲线 {capturedCurves.length} 条{capturedCurves.length>0&&<button onClick={onClearCapturedCurves}>清空</button>}</div></header><nav className="w2-tabs as-tabs">{([['fit','曲线拟合'],['compare','A/B 对比'],['materials','材料色散'],['photonics','光子学换算'],['abcd_zos','ABCD 矩阵与 ZOS']] as [AnalysisTab,string][]).map(([id,label])=><button key={id} aria-current={studioTab===id} onClick={()=>setStudioTab(id)}>{label}</button>)}</nav>{studioTab==='fit'?<CurveFitTab client={client} curves={capturedCurves} onRemove={onRemoveCapturedCurve} onCapture={onCaptureCurve}/>:studioTab==='compare'?<CompareTab client={client} curves={capturedCurves}/>:studioTab==='materials'?<MaterialsTab client={client} meta={meta} onImport={importDesign} onSendToAxisBench={onSendToAxisBench}/>:studioTab==='photonics'?<PhotonicsTab client={client}/>:<AbcdZosTab importedAbcd={importedAbcd} client={client} meta={meta} current={current} initial={initial} onSend={onSendToAbcd}/>}</main>;
}
