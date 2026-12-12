import {useEffect,useRef,useState} from 'react';
import {WorkbenchShell, ParameterControl, AcquisitionCard, ReadoutStrip, KaTeXFormula} from '@physicslab/ui';
import {Bench3DCanvas} from '../components/Bench3DCanvas';
import {Analysis,Camera} from '../components/Observation';
import {MaskEditorModal} from '../components/MaskEditorModal';
import {Topography3DCanvas} from '../components/Topography3DCanvas';
import {CavityVolume3D} from '../components/CavityVolume3D';
import {VectorScope3D} from '../components/VectorScope3D';
import type {OpticsClient} from '../api/client';
import type {CopilotContext,CurveDraft,Experiment,Frame,Lesson,ObservationNote} from '../api/types';
import type {RenderQuality,SavedNote,ThemeMode} from '../utils/storage';
import {exportMarkdownReport,exportPrintableHtmlReport,exportWorkbenchPng} from '../utils/exportReport';

const actions:Record<string,[string,string,string?][] >={wedge:[['记录此级暗环','record_ring'],['清除记录','clear_rings']],whitescan:[['采集白光扫描','acquire_white_scan']],hologram:[['曝光底片','record_hologram']],polarimeter:[['记录当前通道','polar','record'],['清空六态记录','polar','clear']],compensator:[['记录消光位置','polar','null'],['清空记录','polar','clear']],rotation:[['记录消光刻度','polar','null']],lcdpixel:[['采集亮度曲线','polar','sweep'],['记录亮度','polar','record'],['写入像素','polar','write']]};
interface Props {capturedCount:number;onCaptureCurves:(c:CurveDraft[])=>void;onOpenAnalysis:(tab:'fit'|'compare')=>void;client:OpticsClient; exp:Experiment; experiments:Experiment[]; subcategories?:Record<string,string[]>; home:()=>void; enter:(key:string)=>void; guided:boolean; setGuided:(v:boolean)=>void; initialNote?:ObservationNote; onClearInitialNote?:()=>void;theme:ThemeMode;quality:RenderQuality;bloom?:boolean;completed:boolean;onToggleComplete:(key:string)=>void;onSaveNote:(note:Omit<SavedNote,'id'|'savedAt'>)=>void}
export type ParamApplier=(key:string,params:Record<string,number>)=>boolean;
interface CopilotProps {
  onContextChange?:(ctx:CopilotContext['experiment'])=>void;
  registerParamApplier?:(fn:ParamApplier|null)=>void;
}
export function ExperimentWorkbench({onContextChange,registerParamApplier,capturedCount,onCaptureCurves,onOpenAnalysis,client,exp,experiments,subcategories,home,enter,guided,setGuided,initialNote,onClearInitialNote,theme,quality,bloom,completed,onToggleComplete,onSaveNote}:Props & CopilotProps){
  const mountNote=useRef(initialNote);
  const [frame,setFrame]=useState<Frame>(),[lesson,setLesson]=useState<Lesson>(),[error,setError]=useState(''),[lessonError,setLessonError]=useState('');
  const views=exp.key==='rect_cavity'?['volume','analysis']:exp.key==='vectorlight'?['scope','bench','analysis']:['bench',...(exp.has_camera?['camera']:[]),'analysis',...(exp.key==='whitescan'?['surface']:[])];
  const labels:Record<string,string>={volume:'三维腔模',scope:'场演化',bench:'三维光学台',analysis:'定量分析',surface:'重建表面',camera:'观测相机'};
  const [view,setView]=useState(views.includes(exp.default_view)?exp.default_view:views[0]);
  const [maskOpen,setMaskOpen]=useState(false),[mask,setMask]=useState<number[][]>(),[speed,setSpeed]=useState(1);
  const clock=useRef<{key:string;phase:number;last:number}|null>(null);
  const [playing,setPlaying]=useState(true),[reset,setReset]=useState(0),[scan,setScan]=useState(false),dialog=useRef<HTMLDialogElement>(null);
  const root=useRef<HTMLDivElement>(null),[noteOpen,setNoteOpen]=useState(false),[noteText,setNoteText]=useState(''),[noteSaved,setNoteSaved]=useState(false);
  useEffect(()=>{const close=client.connectWs(f=>{const h=f.header;setFrame(f);setError('');
    if(exp.key==='hologram'&&h.next_view&&views.includes(h.next_view))setView(h.next_view);
    if(exp.key==='whitescan'&&(!h.white_scan_ready||h.invalidated?.includes('white_scan')))setView(v=>v==='surface'?'camera':v);
  },message=>{setError(message);setScan(false);clock.current=null;});
    if(mountNote.current?.id===exp.key)client.sendRestoreNote(mountNote.current);
    else client.sendSelect(exp.key);
    return close;},[client,exp.key]);
  useEffect(()=>{let live=true;client.fetchLesson(exp.key).then(l=>{if(live)setLesson(l);}).catch(e=>{if(live)setLessonError(String(e));});return ()=>{live=false;};},[client,exp.key]);
  const h=frame?.header,scanKnob=exp.knobs.find(k=>k.key===h?.scan_knob);
  const [captured,setCaptured]=useState<{count:number}>();useEffect(()=>{if(!captured)return;const t=setTimeout(()=>setCaptured(undefined),6000);return()=>clearTimeout(t)},[captured]);
  const trace=h?.trace,xs=trace&&frame?.floats[trace.x_blob];
  const valid=!!xs&&trace?.curves.some(c=>frame?.floats[c.blob]?.some((v,i)=>Number.isFinite(v)&&Number.isFinite(xs[i])));
  function capture(){if(!trace||!frame||!xs)return;const knobs=exp.knobs.filter(k=>Number.isFinite(h?.params[k.key])).slice(0,2).map(k=>k.label+'='+frame.header.params[k.key]+k.unit).join(', ');const items=trace.curves.flatMap(c=>{const x:number[]=[],y:number[]=[];frame.floats[c.blob]?.forEach((v,i)=>{if(Number.isFinite(v)&&Number.isFinite(xs[i])){x.push(xs[i]);y.push(v)}});return x.length?[{label:exp.name+' · '+c.name+(knobs?' ('+knobs+')':''),source:exp.name,xlabel:trace.xlabel,ylabel:trace.ylabel,x,y}]:[]});onCaptureCurves(items);setCaptured({count:items.length})}
  function stopScan(){clock.current=null;setScan(false);}
  function toggleScan(){clock.current=null;setScan(!scan);}
  useEffect(()=>{
    if(!scan||!scanKnob||!h||h.seq<client.requestedSeq)return;
    const k=scanKnob,range=k.high-k.low,isTime=k.key==='time';
    if(h.enabled_controls[k.key]===false||range<=0){stopScan();return;}
    const finite=isTime&&['fdtd','cavity_decay','dual_cavity'].includes(exp.key);
    if(!clock.current||clock.current.key!==k.key)clock.current={key:k.key,phase:(h.params[k.key]-k.low)/range,last:performance.now()};
    const c=clock.current;
    const timer=window.setTimeout(()=>{
      if(clock.current!==c||client.requestedSeq!==h.seq)return;
      const now=performance.now();c.phase+=(now-c.last)*speed/(isTime?5500:18000);c.last=now;
      const fraction=finite?Math.min(1,c.phase):isTime?c.phase%1:1-Math.abs(c.phase%2-1);
      const step=exp.key==='fdtd'&&isTime||k.choices.length?k.step:Math.min(k.step/4,range/360);
      const value=fraction===1?k.high:Math.min(k.high,k.low+Math.round(fraction*range/step)*step);
      if(!client.sendAdjust(k.key,+value.toPrecision(12))||(finite&&fraction===1))stopScan();
    },Math.max(0,Math.ceil(c.last+28-performance.now())));
    return ()=>clearTimeout(timer);
  },[scan,scanKnob,h,client,speed,exp.key]);
  function triggerCavity(){clock.current=null;client.sendAdjust('mode',1);client.sendAdjust('time',0);setScan(true);}
  function adjust(key:string,v:number){const k=exp.knobs.find(k=>k.key===key);if(!k||!Number.isFinite(v)||h?.enabled_controls[key]===false)return;
    if(key===scanKnob?.key)stopScan();
    return client.sendAdjust(key,Math.min(k.high,Math.max(k.low,Number((k.low+Math.round((v-k.low)/k.step)*k.step).toFixed(k.decimals)))));}
  useEffect(()=>{
    if(h)onContextChange?.({key:exp.key,name:exp.name,domain:exp.domain,view,params:h.params,readings:h.readings});
  },[h,exp,view,onContextChange]);
  useEffect(()=>()=>onContextChange?.(undefined),[onContextChange]);
  useEffect(()=>{
    registerParamApplier?.((key,params)=>{
      if(key!==exp.key||!h)return false;
      const entries=Object.entries(params);
      if(!entries.length||entries.some(([k,v])=>!Number.isFinite(v)||!exp.knobs.some(n=>n.key===k)||h.enabled_controls[k]===false))return false;
      stopScan();
      return entries.every(([k,v])=>!!adjust(k,v));
    });
    return ()=>registerParamApplier?.(null);
  },[registerParamApplier,h,exp,client]);
  const visible=h&&(exp.key!=='wedge'||Math.round(h.params.mode)===2)&&(exp.key!=='compensator'||Boolean(h.params.mode));
  const status=visible&&h.acquisition_status,card=status&&<AcquisitionCard title={status[0]} status={status[1]} detail={h?.polar_feedback||undefined}/>;
  const acquisition=status&&h&&<><h3>采集与标定</h3>{card}{actions[exp.key]?.map(([label,action,polar])=>{
    if(action==='clear_rings'){if(!(h.ring_count??0))return null;label='清除环径记录';}
    if(action==='record_hologram'){if(h.params.stage!==0)return null;const slot=h.params.slot;label=(h.hologram_slots?.includes(slot)?'重新曝光底片 ':'记录到底片 ')+(slot?'B':'A');}
    return <button key={label} onClick={()=>client.sendAction(action,polar)}>{label}</button>;
  })}{exp.key==='aperturefield'&&<button onClick={()=>setMaskOpen(true)}>绘制孔径…</button>}</>;
  const items=(h?.readings??[]).map(([label,value],i)=>({id:String(i),label,value}));
  const plots=frame&&<Analysis frame={frame} adjust={adjust}/>;
  const domainList=experiments.filter(e=>e.domain===exp.domain);
  const orderedSubs=subcategories?.[exp.domain]??[...new Set(domainList.map(e=>e.sub_category))];
  const grouped=orderedSubs.map(sub=>({sub,items:domainList.filter(e=>e.sub_category===sub)})).filter(g=>g.items.length>0);
  return <div ref={root} className="workbench-page pl-fade-in"><WorkbenchShell toolbar={<><h2>{exp.name}</h2><small>{exp.domain}{exp.sub_category?` · ${exp.sub_category}`:''}</small>{exp.archived&&<small className="w3-dirty">已归档旧实验</small>}<button aria-pressed={completed} onClick={()=>onToggleComplete(exp.key)}>{completed?'✓ 已完成':'打卡完成'}</button><div className="exp-export-menu"><details><summary>导出 ▾</summary><menu><button onClick={()=>void exportWorkbenchPng(root.current,{name:exp.name,domain:exp.domain,readings:h?.readings??[],params:exp.knobs.filter(k=>Number.isFinite(h?.params[k.key])).map(k=>({label:k.label,value:String(h!.params[k.key])+k.unit})),theme})}>高清实验图 (.png)</button><button onClick={()=>exportMarkdownReport({exp,lesson,params:h?.params??{},readings:h?.readings??[]})}>Markdown 实验报告 (.md)</button><button onClick={()=>exportPrintableHtmlReport(root.current,{exp,lesson,params:h?.params??{},readings:h?.readings??[]})}>可打印 HTML 报告 (.html)</button></menu></details></div><button onClick={()=>{setNoteOpen(!noteOpen);setNoteSaved(false);}}>保存笔记</button>{noteOpen&&<span className="exp-note-pop"><input aria-label="实验备注" placeholder="可选短备注" value={noteText} onChange={e=>setNoteText(e.target.value)}/><button onClick={()=>{onSaveNote({experimentKey:exp.key,experimentName:exp.name,domain:exp.domain,note:noteText,params:{...(h?.params??{})},readings:h?.readings??[]});setNoteText('');setNoteOpen(false);setNoteSaved(true);}}>保存</button></span>}{noteSaved&&<small role="status">已保存 ✓</small>}<button aria-pressed={guided} onClick={()=>setGuided(!guided)}>引导</button><button disabled={!valid} onClick={capture}>送入数据分析</button>{captured&&<span className="as-capture-status" role="status">已采集 {captured.count} 条 <button onClick={()=>onOpenAnalysis('fit')}>前往分析 →</button>{capturedCount>=2&&<button onClick={()=>onOpenAnalysis('compare')}>A/B 对比</button>}<button aria-label="关闭采集状态" onClick={()=>setCaptured(undefined)}>×</button></span>}<div className="view-tabs">{views.map(id=><button key={id} disabled={id==='surface'&&!h?.white_scan_ready} aria-pressed={view===id} onClick={()=>setView(id)}>{labels[id]}</button>)}</div></>}
    sidebar={<><button onClick={home}>← 实验中心</button><h3>{exp.domain}</h3><div>{['自由探索','引导实验'].map((s,i)=><button key={s} aria-pressed={guided===Boolean(i)} onClick={()=>setGuided(Boolean(i))}>{s}</button>)}</div>{card}{guided?<><h3>观察目标</h3><p>{lesson?.lead??(lessonError||'正在读取讲解…')}</p><h3>动手步骤</h3><p>{exp.knobs.find(k=>k.key===h?.scan_knob)?.hint??exp.summary}</p><h3>物理机理</h3><p>{lesson?.mechanism}</p>{items.map(v=><p key={v.id}>{v.label}　{v.value}</p>)}<button disabled={!lesson} onClick={()=>dialog.current?.showModal()}>打开完整公式与讲解</button></>:<div className="entries">{grouped.map(g=><div className="subcat-group" key={g.sub}><h4 className="subcat-heading">{g.sub}</h4>{g.items.map(e=><button aria-current={e.key===exp.key} key={e.key} onClick={()=>enter(e.key)}>{e.name}</button>)}</div>)}</div>}</>}
    viewport={!frame?<p>正在准备光学台…</p>:view==='volume'?<CavityVolume3D frame={frame}/>:view==='surface'?<Topography3DCanvas frame={frame}/>:view==='scope'?<VectorScope3D params={frame.header.params} scan={scan} speed={speed} toggle={toggleScan} setSpeed={setSpeed} adjust={adjust}/>:view==='bench'?<Bench3DCanvas bloom={bloom} data={frame.header.bench3d} playing={playing} reset={reset} onDragParameter={adjust} dprMax={quality==='high'?2.5:1.5}/>:view==='camera'?<Camera frame={frame}/>:plots} analysis={plots} readout={<ReadoutStrip items={items}/>}
    inspector={<>{initialNote?.id===exp.key&&<div className="w3-badge-readonly">只读恢复自历史记录 · {initialNote.date}<button aria-label="关闭恢复提示" onClick={onClearInitialNote}>×</button></div>}{view==='bench'&&<><button aria-pressed={playing} onClick={()=>setPlaying(!playing)}>{playing?'暂停光路动画':'播放光路动画'}</button><button onClick={()=>setReset(reset+1)}>复位视角</button></>}{acquisition}
      {exp.presets.length>0&&<><h3>实验预设</h3><select aria-label="实验预设" value="" disabled={!frame} onChange={e=>{stopScan();client.sendPreset(+e.target.value);onClearInitialNote?.();}}><option value="" disabled>选择实验预设</option>{exp.presets.map((s,i)=><option value={i} key={i}>{s}</option>)}</select></>}
      <h3>物理参数</h3>{exp.knobs.map(k=>{const common={label:k.label,description:k.hint,value:h?.params[k.key]??k.initial,disabled:!h||h.enabled_controls[k.key]===false};return k.choices.length?<ParameterControl key={k.key} {...common} kind="discrete" options={k.choices.map((label,value)=>({label,value}))} onChange={v=>adjust(k.key,+v)}/>:<ParameterControl key={k.key} {...common} min={k.low} max={k.high} step={k.step} unit={k.unit} onChange={v=>adjust(k.key,v)}/>;})}
      <h3>相机与扫描</h3>{view==='camera'&&h&&<><ParameterControl label="曝光补偿" unit="EV" min={-4} max={4} step={.1} value={h.ev} onChange={v=>client.sendExposure(v,h.sensor_noise)}/><label><input type="checkbox" checked={h.sensor_noise} onChange={e=>client.sendExposure(h.ev,e.target.checked)}/>传感器噪声</label></>}
      {['cavity_decay','dual_cavity'].includes(exp.key)&&<button disabled={!h} onClick={triggerCavity}>{exp.key==='cavity_decay'?'关断光源':'向腔 1 注入短脉冲'}</button>}
      <div className="scan-controls"><button className="primary-control" aria-pressed={scan} disabled={!scanKnob||h?.enabled_controls[scanKnob.key]===false} onClick={toggleScan}>{scan?'暂停扫描':`扫描 ${scanKnob?.label??''}`}</button>
      <div className="speed-buttons" role="group" aria-label="扫描速度">{[.5,1,2].map(v=><button key={v} aria-pressed={speed===v} onClick={()=>setSpeed(v)}>{v}×</button>)}</div></div></>}/>
    {maskOpen&&<MaskEditorModal client={client} previous={mask} close={()=>setMaskOpen(false)} applied={m=>{setMask(m);setMaskOpen(false);}}/>}
    {error&&<output className="notice" role="status">{error}</output>}<dialog ref={dialog}><button onClick={()=>dialog.current?.close()}>← 返回实验</button><h2>{exp.name}</h2>{lesson&&<><p>{lesson.lead}</p><p>{lesson.mechanism}</p>{lesson.formulas.map(([formula,note],i)=><section key={i}><KaTeXFormula formula={formula} displayMode/><p>{note}</p></section>)}<p>{lesson.assumption}</p><p>{lesson.takeaway}</p></>}</dialog></div>;
}
