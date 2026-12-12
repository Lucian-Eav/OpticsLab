import {useCallback,useEffect,useRef,useState} from 'react';
import type {OpticsClient} from '../api/client';
import type {AxisBench,ObservationNote,ObservationsResponse,ProjectSummary,RayScene,SpaceScene} from '../api/types';
import {downloadJsonFile,readUploadedText} from '../utils/jsonFile';
import {confirmReplace,ErrorLine} from '../workbench/Controls';
import type {Document,Editor} from '../workbench/documents';
import type {BenchTab} from './FreeWorkbenchHub';
import type {SavedNote} from '../utils/storage';

interface Props {
  client:OpticsClient; space:Editor<SpaceScene>; axis:Editor<AxisBench>; ray:Editor<RayScene>;
  onOpenBench:(tab:BenchTab)=>void; onRestoreObservation:(note:ObservationNote)=>void;
  savedNotes:SavedNote[];onRestoreSavedNote:(note:SavedNote)=>void;onDeleteSavedNote:(id:string)=>void;onClearSavedNotes:()=>void;
}
function FileButton({label,onFile,disabled}:{label:string;onFile:(f:File)=>void;disabled?:boolean}){
  const input=useRef<HTMLInputElement>(null);
  return <><button disabled={disabled} onClick={()=>input.current?.click()}>{label}</button>
    <input hidden ref={input} type="file" accept=".json,application/json" onChange={ev=>{
      const file=ev.target.files?.[0];ev.target.value='';if(file)onFile(file);
    }}/></>;
}
function DocumentCard<D extends Document>({title,editor,open,serialize}:{title:string;editor:Editor<D>;open:()=>void;serialize:(d:D)=>Promise<{json_text:string}>}){
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const latest=useRef<D|null>(editor.doc);
  useEffect(()=>{latest.current=editor.doc;return ()=>{latest.current=null;};},[editor.doc]);
  async function save(){
    setBusy(true);setError('');
    try{const {json_text}=await serialize(editor.doc);if(!latest.current)return;
      downloadJsonFile(editor.name+'.json',json_text);if(latest.current===editor.doc)editor.markSaved(editor.doc);
    }catch(e){setError(String(e));}finally{setBusy(false);}
  }
  return <article><small>{editor.doc.format}</small><h3>{title}</h3><p>{editor.name} · {editor.doc.elements.length} 个元件</p>
    <span className={editor.dirty?'w3-dirty':'w3-tag'}>{editor.dirty?'未保存更改 *':'已同步'}</span>
    <footer><button onClick={open}>打开工作台</button><button disabled={busy} onClick={save}>导出 v1 JSON</button></footer><ErrorLine value={error}/></article>;
}
function Observations({client,path,refresh,onRestore}:{client:OpticsClient;path?:string;refresh:number;onRestore:Props['onRestoreObservation']}){
  const [data,setData]=useState<ObservationsResponse>(),[fileName,setFileName]=useState('');
  const [query,setQuery]=useState(''),[index,select]=useState<number>(),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const seq=useRef(0);
  const read=useCallback(async(file?:File)=>{
    const id=++seq.current;setBusy(true);setError('');
    try{const result=file?await client.parseObservations(await readUploadedText(file)):await client.projectObservations();
      if(seq.current===id){setData(result);setFileName(file?.name??'');select(undefined);setQuery('');}
    }catch(e){if(seq.current===id)setError(String(e));}finally{if(seq.current===id)setBusy(false);}
  },[client]);
  useEffect(()=>{void read();return ()=>{seq.current++;};},[read,refresh]);
  const term=query.trim().toLocaleLowerCase();
  const entries=(data?.entries??[]).filter(e=>[e.experiment_name,e.note.name,e.domain,e.note.text].some(s=>s.toLocaleLowerCase().includes(term)))
    .sort((a,b)=>b.note.date.localeCompare(a.note.date)||b.index-a.index);
  const selected=entries.find(e=>e.index===index)??entries[0];
  return <section><header><h2>历史实验记录</h2><span className="w3-badge-readonly">只读恢复 · 永不覆盖原文件</span></header>
    <p className="w3-path">本地记录：{path||(data?.source==='local'&&data.path)||'observations.json'}</p>
    <div className="w3-actions"><button onClick={()=>void read()}>刷新本地记录</button><FileButton label="只读浏览外部 observations.json" onFile={read}/></div>
    {data?.source==='uploaded'&&<p>正在浏览外部文件：{fileName}</p>}
    <input className="w3-search" type="search" aria-label="筛选历史实验记录" placeholder="按实验名、领域或备注筛选…" value={query} onChange={e=>setQuery(e.target.value)}/>
    <ErrorLine value={error}/>{busy?<p role="status">正在读取实验记录…</p>:selected?<div className="w3-obs-grid">
      <div className="w3-obs-list" aria-label="历史实验记录">{entries.map(e=><button key={e.index} aria-pressed={selected.index===e.index} onClick={()=>select(e.index)}>
        <small>{e.note.date}</small><strong>{e.experiment_name}</strong><span><i className="w3-tag">{e.domain||'未知领域'}{e.sub_category?` · ${e.sub_category}`:''}</i> · {e.archived?'已归档兼容':e.known?'已知专题':'旧版未收录'}</span></button>)}</div>
      <article className="w3-obs-detail"><small>{selected.note.date} · {selected.domain||'未知领域'}{selected.sub_category?` · ${selected.sub_category}`:''}{selected.archived?' · 已归档旧实验（仍可只读恢复）':''}</small><h3>{selected.experiment_name}</h3>
        <p className="w3-note">{selected.note.text||'无备注'}</p><div className="w3-param-chips">{selected.formatted_params.map(p=><span key={p.key}>{p.label}: {p.display}</span>)}</div>
        <button className="w3-restore" disabled={!selected.known} onClick={()=>onRestore(selected.note)}>使用这组参数继续实验</button></article>
    </div>:data&&<p className="w3-empty">{data.entries.length?'没有匹配的实验记录。':!data.exists&&data.source==='local'?`未找到本地记录：${path||data.path}。可导入归档的 observations.json 只读浏览。`:'此文件中没有实验记录。'}</p>}</section>;
}
export function ProjectsView(props:Props){
  const {client,space,axis,ray,onOpenBench,onRestoreObservation}=props;
  const [summary,setSummary]=useState<ProjectSummary>(),[refresh,setRefresh]=useState(0),[summaryError,setSummaryError]=useState('');
  const [importing,setImporting]=useState(false),[error,setError]=useState('');
  const latest=useRef<Props|null>(props);
  useEffect(()=>{latest.current=props;return ()=>{latest.current=null;};},[props]);
  useEffect(()=>{let live=true;setSummaryError('');client.projectSummary().then(s=>{if(live)setSummary(s);}).catch(e=>{if(live)setSummaryError(String(e));});return ()=>{live=false;};},[client,refresh]);
  async function inspect(file:File){
    setImporting(true);setError('');
    try{const result=await client.inspectProjectDocument(await readUploadedText(file)),p=latest.current;
      if(!p||!confirmReplace(p[result.kind].dirty))return;
      const name=result.title||file.name.replace(/\.json$/i,'');
      switch(result.kind){case 'space':p.space.load(result.document,name);break;case 'axis':p.axis.load(result.document,name);break;case 'ray':p.ray.load(result.document,name);break;}
      p.onOpenBench(result.kind);
    }catch(e){setError(String(e));}finally{setImporting(false);}
  }
  function exportNotes(){downloadJsonFile('opticslab-notes.json',JSON.stringify(props.savedNotes,null,2));}
  return <main className="w3-projects pl-fade-in"><header><h1>项目与实验管理</h1><button onClick={()=>setRefresh(v=>v+1)}>刷新</button></header>
    <section><header><h2>自由光路工程与当前会话文档</h2><FileButton disabled={importing} label="打开本地光路文件 (.json)" onFile={inspect}/></header><ErrorLine value={error}/>
      <div className="w3-cards"><DocumentCard title="三维自由光路" editor={space} open={()=>onOpenBench('space')} serialize={d=>client.exportSpace(d)}/>
        <DocumentCard title="二维同轴台" editor={axis} open={()=>onOpenBench('axis')} serialize={d=>client.exportAxis(d)}/>
        <DocumentCard title="二维几何追迹台" editor={ray} open={()=>onOpenBench('ray')} serialize={d=>client.exportRay(d)}/></div></section>
    <section className="w3-saved-notes"><header><h2>实验笔记（本地持久化）</h2><div><button onClick={exportNotes}>导出全部笔记 JSON</button><button disabled={!props.savedNotes.length} onClick={props.onClearSavedNotes}>清空笔记</button></div></header>
      {props.savedNotes.length?props.savedNotes.map(n=><article key={n.id}><small>{new Date(n.savedAt).toLocaleString()} · {n.domain}</small><h3>{n.experimentName}</h3><p>{n.note||'无备注'}</p><div className="w3-param-chips">{Object.entries(n.params).map(([k,v])=><span key={k}>{k}: {v}</span>)}{n.readings.map(([k,v])=><span key={k}>{k}: {v}</span>)}</div><footer><button className="w3-restore" onClick={()=>props.onRestoreSavedNote(n)}>使用此参数恢复实验</button><button onClick={()=>props.onDeleteSavedNote(n.id)}>删除</button></footer></article>):<p className="w3-empty">尚未保存实验笔记。</p>}
    </section>
    <Observations client={client} path={summary?.observations_path} refresh={refresh} onRestore={onRestoreObservation}/>
    <section><h2>版本与运行环境信息</h2><ErrorLine value={summaryError}/>{summary?<div className="w3-env-strip"><strong>OpticsLab · 交互式物理光学桌面实验室 (Tauri 2 + React + Three.js)</strong>
      <span>{summary.experiment_count} 个精选物理光学专题{summary.archived_count?`（另保留 ${summary.archived_count} 项归档兼容）`:''} · {summary.domain_count} 大领域 · 3 套独立自由工作台</span><span>科学内核：原生 Python 求解器（零重写）</span>
      <span>回退保护：{summary.fallback_available?'PyQt5 桌面入口完整保留':'未检测到 PyQt5 桌面入口'}</span></div>:!summaryError&&<p role="status">正在读取版本信息…</p>}</section></main>;
}
