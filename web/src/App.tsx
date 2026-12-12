import {lazy,Suspense,useCallback,useEffect,useRef,useState} from 'react';
import type {CopilotContext} from './api/types';
import type {ParamApplier} from './views/ExperimentWorkbench';
import {AppMasthead,QuickSearchModal} from '@physicslab/ui';
import {OpticsClient} from './api/client';
import type {CapturedCurve,Catalog,ObservationNote,WorkbenchesMeta} from './api/types';
import type {BenchTab} from './views/FreeWorkbenchHub';
import type {AnalysisTab,Snapshot} from './views/AnalysisView';
import {blankAxis,blankRay,blankSpace,useDocument} from './workbench/documents';
import {HomeGallery} from './views/HomeGallery';
import {confirmReplace} from './workbench/Controls';
import {applyTheme,loadBloom,loadCompleted,loadCurves,loadNotes,loadQuality,loadTheme,persist,type RenderQuality,type SavedNote,type ThemeMode} from './utils/storage';

const ExperimentWorkbench=lazy(()=>import('./views/ExperimentWorkbench').then(m=>({default:m.ExperimentWorkbench})));
const FreeWorkbenchHub=lazy(()=>import('./views/FreeWorkbenchHub').then(m=>({default:m.FreeWorkbenchHub})));
const AnalysisView=lazy(()=>import('./views/AnalysisView').then(m=>({default:m.AnalysisView})));
const LearningHubView=lazy(()=>import('./views/LearningHubView').then(m=>({default:m.LearningHubView})));
const ProjectsView=lazy(()=>import('./views/ProjectsView').then(m=>({default:m.ProjectsView})));
const AssistantDrawer=lazy(()=>import('./components/AssistantDrawer').then(m=>({default:m.AssistantDrawer})));
const SettingsDrawer=lazy(()=>import('./components/SettingsDrawer').then(m=>({default:m.SettingsDrawer})));
const loading=<div className="startup" role="status">正在载入工作区…</div>;

const names=['实验中心','自由光路','数据与分析','学习与实验指南','项目与实验管理'];
export default function App(){
  const [session,setSession]=useState<{client:OpticsClient;catalog:Catalog}>(),[attempt,retry]=useState(0),[error,setError]=useState('');
  const [key,setKey]=useState(''),[guided,setGuided]=useState(false),[panel,setPanel]=useState('');
  const [restoredNote,setRestoredNote]=useState<ObservationNote>(),[restoreCount,countRestore]=useState(0);
  const [notice,setNotice]=useState(''),[assistant,openAssistant]=useState<boolean>(),[tab,setTab]=useState<BenchTab>('space');
  const [meta,setMeta]=useState<WorkbenchesMeta>(),[w2Error,setW2Error]=useState(''),[w2Attempt,retryW2]=useState(0),[requested,request]=useState(false),[snapshot,setSnapshot]=useState<Snapshot>();
  const [capturedCurves,setCapturedCurves]=useState<CapturedCurve[]>(loadCurves),[analysisInitialTab,setAnalysisInitialTab]=useState<AnalysisTab>('fit');
  const [bloom,setBloom]=useState(loadBloom);
  useEffect(()=>{persist('bloom',bloom);},[bloom]);
  const [theme,setTheme]=useState<ThemeMode>(loadTheme),[quality,setQuality]=useState<RenderQuality>(loadQuality),[completed,setCompleted]=useState<string[]>(loadCompleted),[savedNotes,setSavedNotes]=useState<SavedNote[]>(loadNotes);
  const [settingsOpen,setSettingsOpen]=useState(false),[learning,setLearning]=useState(false);
  const space=useDocument(blankSpace),axis=useDocument(blankAxis),ray=useDocument(blankRay);
  const [expContext,setExpContext]=useState<CopilotContext['experiment']>();
  const activeAnalysisTab=analysisInitialTab;
  useEffect(()=>{applyTheme(theme);persist('theme',theme);},[theme]);
  useEffect(()=>{persist('quality',quality);},[quality]);
  useEffect(()=>{persist('completed',completed);},[completed]);
  useEffect(()=>{persist('capturedCurves',capturedCurves);},[capturedCurves]);
  useEffect(()=>{persist('notes',savedNotes);},[savedNotes]);
  const paramApplierRef=useRef<ParamApplier|null>(null),sceneApplied=useRef(false);
  const register=useCallback((fn:ParamApplier|null)=>{paramApplierRef.current=fn;},[]);
  const loadSpace=space.load,loadAxis=axis.load,loadRay=ray.load;
  useEffect(()=>{if(!session||!requested)return;let live=true;setW2Error('');const c=session.client;
    Promise.all([c.workbenchesMeta(),c.spacePreset('立体折转'),c.axisPreset('单透镜成像'),c.rayExample('lens')]).then(([m,s,a,r])=>{if(live){if(!sceneApplied.current)loadSpace(s.scene,s.name);loadAxis(a.bench,a.name);loadRay(r.scene,r.scene.title);setMeta(m);}}).catch(ex=>{if(live)setW2Error(String(ex));});return ()=>{live=false;};
  },[session,requested,w2Attempt,loadSpace,loadAxis,loadRay]);
  const dirty=space.dirty||axis.dirty||ray.dirty;
  useEffect(()=>{if(!dirty)return;const warn=(ev:BeforeUnloadEvent)=>{ev.preventDefault();ev.returnValue='';};window.addEventListener('beforeunload',warn);return ()=>window.removeEventListener('beforeunload',warn);},[dirty]);
  useEffect(()=>{let live=true;setError('');(async()=>{const client=await OpticsClient.create(),catalog=await client.fetchCatalog();if(live)setSession({client,catalog});})().catch(e=>{if(live)setError(String(e));});return ()=>{live=false;};},[attempt]);
  const allExps=session?[...session.catalog.experiments,...(session.catalog.archived_experiments??[])]:[];
  const exp=allExps.find(e=>e.key===key);
  function enter(id:string){setRestoredNote(undefined);setNotice('');setLearning(false);setPanel('');setKey(id);}
  function navigate(id:string){setRestoredNote(undefined);setNotice('');if(id===names[3]){setLearning(true);setPanel('');return;}setLearning(false);if(id===names[4]||id===names[1]||id===names[2]){request(true);setPanel(id);setAnalysisInitialTab('fit');setSnapshot(undefined);return;}setPanel('');if(id===names[0]){setGuided(false);setKey('');}else{setGuided(true);if(!key)setKey('double');}}
  function captureCurves(items:Omit<CapturedCurve,'id'|'capturedAt'>[]){const stamp=new Date().toTimeString().slice(0,8);const batch=items.map(c=>({...c,id:crypto.randomUUID(),capturedAt:stamp}));setCapturedCurves(old=>[...batch,...old].slice(0,16));}
  function openAnalysis(t:AnalysisTab='fit'){request(true);setAnalysisInitialTab(t);setPanel(names[2]);}
  const liveAxis={bench:axis.doc,name:axis.name,camera:axis.cameraId};
  const showAssistant=()=>openAssistant(v=>!v);
  const copilotContext:CopilotContext=panel===names[4]?{view:'projects'}:
    panel===names[2]?{view:'analysis',analysis:{tab:activeAnalysisTab,captured_count:capturedCurves.length}}:
    panel===names[1]?{view:tab}:exp?{view:'experiment',experiment:expContext?.key===exp.key?expContext:undefined}:{view:'home'};
  if(space.doc.elements.length)copilotContext.space={scene:space.doc,selected_id:space.selectedId,camera_id:space.cameraId};
  if(axis.doc.elements.length)copilotContext.axis={name:axis.name,element_count:axis.doc.elements.length};
  const loading=<div className="startup" role="status">{w2Error?<>{w2Error} <button onClick={()=>retryW2(v=>v+1)}>重新连接工作台</button></>:'正在载入光学工作台…'}</div>;
  let content;
  if(!session)content=<div className="startup" role="status">{error?<><p>无法读取实验目录 · {error}</p><button onClick={()=>retry(v=>v+1)}>重新连接</button></>:'正在连接光学实验服务…'}</div>;
  else if(learning)content=<LearningHubView catalog={session.catalog} completed={completed} onToggle={id=>setCompleted(old=>old.includes(id)?old.filter(k=>k!==id):[...old,id])} onLaunch={(id,isGuided)=>{setGuided(isGuided);enter(id);}}/>;
  else if(panel&&!meta)content=loading;
  else if(panel===names[4])content=<ProjectsView client={session.client} space={space} axis={axis} ray={ray} savedNotes={savedNotes} onRestoreSavedNote={note=>{setRestoredNote({id:note.experimentKey,date:note.savedAt,name:note.experimentName,text:note.note,params:note.params});countRestore(v=>v+1);setGuided(false);setPanel('');setKey(note.experimentKey);}} onDeleteSavedNote={id=>setSavedNotes(old=>old.filter(n=>n.id!==id))} onClearSavedNotes={()=>setSavedNotes([])} onOpenBench={target=>{setTab(target);request(true);setPanel(names[1]);}} onRestoreObservation={note=>{setRestoredNote(note);countRestore(v=>v+1);setGuided(false);setPanel('');setKey(note.id);}}/>;
  else if(panel===names[1]&&meta)content=<FreeWorkbenchHub bloom={bloom} dprMax={quality==='high'?2.5:1.5} onCaptureCurves={captureCurves} onOpenAnalysis={openAnalysis} client={session.client} meta={meta} space={space} axis={axis} ray={ray} tab={tab} setTab={setTab} onEnterExperiment={id=>{setGuided(false);enter(id);}} onOpenAssistant={()=>openAssistant(true)} onSendToAnalysis={()=>{setSnapshot(structuredClone(liveAxis));openAnalysis('abcd_zos');}}/>;
  else if(panel===names[2]&&meta)content=<AnalysisView onSendToAxisBench={(bench,name)=>{
    if(!confirmReplace(axis.dirty))return;
    axis.load(bench,name);
    setTab('axis');
    navigate(names[1]);
  }} onTabChange={setAnalysisInitialTab} client={session.client} meta={meta} current={liveAxis} initial={snapshot} initialTab={activeAnalysisTab} capturedCurves={capturedCurves} onRemoveCapturedCurve={id=>setCapturedCurves(old=>old.filter(c=>c.id!==id))} onClearCapturedCurves={()=>setCapturedCurves([])} onCaptureCurve={c=>captureCurves([c])} onSendToAbcd={setSnapshot}/>;
  else if(exp)content=<ExperimentWorkbench theme={theme} quality={quality} bloom={bloom} completed={completed.includes(exp.key)} onToggleComplete={id=>setCompleted(old=>old.includes(id)?old.filter(k=>k!==id):[...old,id])} onSaveNote={note=>setSavedNotes(old=>[{...note,id:crypto.randomUUID(),savedAt:new Date().toISOString()},...old].slice(0,60))} onContextChange={setExpContext} registerParamApplier={register} capturedCount={capturedCurves.length} onCaptureCurves={captureCurves} onOpenAnalysis={openAnalysis} key={`${exp.key}:${restoreCount}`} initialNote={restoredNote} onClearInitialNote={()=>setRestoredNote(undefined)} client={session.client} exp={exp} experiments={session.catalog.experiments} subcategories={session.catalog.subcategories} home={()=>navigate(names[0])} enter={enter} guided={guided} setGuided={setGuided}/>;
  else content=<HomeGallery catalog={session.catalog} baseUrl={session.client.baseUrl} enter={enter} onOpenBench={target=>{setTab(target);request(true);setPanel(names[1]);}}/>;
  return <><AppMasthead logo={session?<img alt="OpticsLab" width="34" height="34" src={session.client.baseUrl+'/assets/brand-app-rounded.png'}/>:<i>O</i>} items={names.map(id=>({id,label:id}))} activeId={learning?names[3]:panel||(guided&&exp?names[3]:names[0])} onNavigate={navigate} actions={<><button onClick={showAssistant}>AI 助手</button><button onClick={()=>setSettingsOpen(true)}>更多</button></>}/>
    <div className="page"><Suspense fallback={loading}>{content}</Suspense></div>
    <Suspense fallback={loading}>
    {session&&assistant!==undefined&&<AssistantDrawer client={session.client} context={copilotContext} open={assistant} onClose={()=>openAssistant(false)}
      onOpenExperiment={id=>{setGuided(false);enter(id);}} onOpenAnalysis={openAnalysis}
      onApplyExperimentParams={(key,params)=>paramApplierRef.current?.(key,params)??false}
      onApplySpaceScene={scene=>{sceneApplied.current=true;space.edit(scene);setTab('space');request(true);setPanel(names[1]);}}/>}
    {settingsOpen&&<SettingsDrawer theme={theme} quality={quality} bloom={bloom} onTheme={setTheme} onQuality={setQuality} onBloom={setBloom} onClose={()=>setSettingsOpen(false)} onAssistant={()=>{setSettingsOpen(false);openAssistant(true);}} onProjects={()=>{setSettingsOpen(false);navigate(names[4]);}}/>}
    </Suspense>
    {notice&&<aside className="notice pl-fade-in" aria-live="polite"><button aria-label="关闭" onClick={()=>setNotice('')}>×</button><h3>{notice}</h3><p>快速查找专题　Ctrl+K</p></aside>}
    <QuickSearchModal items={(session?.catalog.experiments??[]).map(e=>({id:e.key,label:e.name,keywords:[e.domain,e.sub_category,e.summary,...e.phenomena,...e.aliases].join(' ')}))} onSelect={item=>enter(item.id)} placeholder="查找现象、专题或领域"/></>;
}
