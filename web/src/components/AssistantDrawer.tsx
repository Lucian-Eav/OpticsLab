import {useEffect,useRef,useState} from 'react';
import type {OpticsClient} from '../api/client';
import type {ChatTurn,CopilotAction,CopilotConfig,CopilotConfigPatch,CopilotContext,CopilotToolUsed,SpaceScene} from '../api/types';
import type {AnalysisTab} from '../views/AnalysisView';
import {CopilotMessage} from './CopilotMessage';

interface Props {
  client:OpticsClient; context:CopilotContext; open:boolean; onClose:()=>void;
  onOpenExperiment:(id:string)=>void;
  onOpenAnalysis:(tab:AnalysisTab)=>void;
  onApplyExperimentParams:(key:string,params:Record<string,number>)=>boolean;
  onApplySpaceScene:(scene:SpaceScene)=>void;
}
type Message=ChatTurn & {status?:string;tools?:CopilotToolUsed[];actions?:CopilotAction[];base?:SpaceScene;error?:string;applied?:number[]};
const prompts={
  experiment:['解释当前实验的原理与公式','解读当前参数与实时读数','推荐相关进阶实验','查 N-BK7 在 532nm 折射率'],
  space:['检查当前三维台面与光路','一键同轴等高预览','为什么相机没拍到光斑？'],
  analysis:['查 N-BK7 与 N-SF11 消色差配对','换算 532 nm 光子能量与频率','计算 200-f100-200 的 ABCD 矩阵'],
  home:['推荐入门波动光学实验','推荐激光与谐振腔实验','查熔融石英在 532nm 的折射率','换算 532 nm 光子能量与频率']
};
const labels:Record<string,string>={fit:'曲线拟合',compare:'A/B 对比',materials:'材料色散',photonics:'光子学换算',abcd_zos:'ABCD 矩阵与 ZOS'};
function summary({view,experiment:e,space,analysis:a}:CopilotContext){
  switch(view){
    case 'experiment':return e?`实验「${e.name}」· ${Object.keys(e.params).length} 参数 / ${e.readings.length} 读数`:'正在读取实验…';
    case 'space':return `三维自由光路 · ${space?.scene.elements.length??0} 个器件`;
    case 'axis':return '二维同轴台';
    case 'ray':return '二维几何追迹台';
    case 'analysis':return `数据与分析 (${labels[a?.tab??'fit']}) · 已采集 ${a?.captured_count??0} 条曲线`;
    default:return `${view==='projects'?'项目管理':'实验中心'} · 99 项光学实验可用`;
  }
}

function Settings({client,config,onSave}:{client:OpticsClient;config:CopilotConfig;onSave:(c:CopilotConfig)=>void}){
  const {provider,base_url,model,temperature}=config;
  const [draft,set]=useState<CopilotConfigPatch>({provider,base_url,model,temperature});
  const [result,report]=useState<{ok:boolean;text:string}>(),[pending,wait]=useState(false);
  const local=draft.provider==='offline'||draft.provider==='local_gguf';
  const changed=config.has_api_key&&(draft.provider!==provider||draft.base_url!==base_url);
  function edit(p:CopilotConfigPatch){set({...draft,...p});report(undefined);}
  async function submit(test:boolean){
    const patch={...draft,api_key:draft.api_key?.trim()||undefined};
    if(changed&&!patch.api_key&&!patch.clear_api_key){
      if(!test&&!window.confirm('服务已更换。保存将清除原服务的密钥，是否继续？'))return;
      patch.clear_api_key=true;
    }
    wait(true);report(undefined);
    try{
      if(test){
        const r=await client.testCopilotConnection(patch);
        report({ok:r.ok,text:`${r.ok?'连接成功':'连接失败'} · ${r.latency_ms} ms · ${r.message}`});
      }else onSave(await client.saveCopilotConfig(patch));
    }catch(e){report({ok:false,text:String(e)});}finally{wait(false);}
  }
  return <form className="cp-settings pl-fade-in" onSubmit={e=>{e.preventDefault();void submit(false);}}>
    <fieldset disabled={pending}>
      <label>服务提供商<select value={draft.provider} onChange={e=>{
        const p=config.presets.find(item=>item.id===e.target.value)!;
        edit({provider:p.id,model:p.default_model,base_url:p.base_url,api_key:undefined,clear_api_key:false});
      }}>{config.presets.map(p=><option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
      {!local&&<><label>服务地址 Base URL<input value={draft.base_url} onChange={e=>edit({base_url:e.target.value})}/></label>
        <label>模型名 Model<input value={draft.model} onChange={e=>edit({model:e.target.value})}/></label>
        <label>API Key<input type="password" autoComplete="new-password" value={draft.api_key??''} placeholder={config.has_api_key&&!changed&&!draft.clear_api_key?'已保存密钥（留空保持不变）':'输入 API Key'} onChange={e=>edit({api_key:e.target.value,clear_api_key:false})}/></label>
        {config.has_api_key&&<button type="button" onClick={()=>edit({api_key:undefined,clear_api_key:!draft.clear_api_key})}>{draft.clear_api_key?'保存时清除 · 撤销':'清除密钥'}</button>}
        <label>Temperature · {draft.temperature}<input type="range" min="0" max="1.5" step="0.1" value={draft.temperature} onChange={e=>edit({temperature:+e.target.value})}/></label></>}
      {draft.provider==='local_gguf'&&!config.local_gguf_installed&&<small>尚未安装本地 GGUF 模型</small>}
      <div className="cp-row"><button type="button" onClick={()=>void submit(true)}>测试连接</button><button className="cp-primary">保存配置</button></div>
      {pending&&<small>正在处理…</small>}{result&&<span role="status" className={result.ok?'cp-tool':'cp-error'}>{result.text}</span>}
    </fieldset>
  </form>;
}

function Action({a,host,stale,applied,mark}:{a:CopilotAction;host:Props;stale:boolean;applied:boolean;mark:()=>void}){
  const [failed,setFailed]=useState(false);
  switch(a.type){
    case 'open_experiment':return <><strong>{a.name}</strong> <small>{a.domain}</small><p>{a.summary}</p><button onClick={()=>host.onOpenExperiment(a.key)}>打开实验 →</button></>;
    case 'open_analysis':return <button onClick={()=>host.onOpenAnalysis(a.tab)}>前往数据与分析 · {a.label} →</button>;
    case 'apply_space_scene':return <>{a.notes.map((note,i)=><p key={i}>{note}</p>)}
      <button disabled={applied||stale} onClick={()=>{host.onApplySpaceScene(a.scene);mark();}}>{applied?'已应用 ✓':stale?'台面已变化，请重新生成预览':'应用到三维自由台'}</button></>;
    case 'apply_params':{
      const current=host.context.view==='experiment'&&host.context.experiment?.key===a.experiment_key;
      return <><strong>{a.experiment_name}</strong>
        {a.changes.map(c=><div key={c.key}>{c.label}: {c.before??'未设置'} → {c.after} {c.unit}</div>)}<p>{a.rationale}</p>
        {current?<button disabled={applied} onClick={()=>{
          const ok=host.onApplyExperimentParams(a.experiment_key,a.params);setFailed(!ok);if(ok)mark();
        }}>{applied?'已应用 ✓':'一键应用到当前实验'}</button>:<button onClick={()=>host.onOpenExperiment(a.experiment_key)}>先打开该实验</button>}
        {current&&failed&&<p className="cp-error">未能应用，请检查连接和参数是否可调。</p>}</>;
    }
  }
}

export function AssistantDrawer(props:Props){
  const {client,context,open,onClose}=props;
  const [messages,setMessages]=useState<Message[]>([]),[text,setText]=useState(''),[busy,setBusy]=useState(false);
  const [settings,toggle]=useState(false),[config,setConfig]=useState<CopilotConfig>(),[error,setError]=useState('');
  const [engine,setEngine]=useState<{provider:string;model:string}>();
  const request=useRef<AbortController|null>(null),log=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(!open){toggle(false);return;}
    let live=true;setError('');
    client.copilotConfig().then(c=>{if(live){setConfig(c);setEngine(c);}}).catch(e=>{if(live)setError(String(e));});
    return ()=>{live=false;};
  },[open,client]);
  useEffect(()=>()=>request.current?.abort(),[]);
  useEffect(()=>{if(open&&log.current)log.current.scrollTop=log.current.scrollHeight;},[messages,open]);
  function clear(){request.current?.abort();request.current=null;setBusy(false);setMessages([]);}
  async function send(input:string){
    const question=input.trim();if(!question||request.current)return;
    const controller=new AbortController();request.current=controller;setBusy(true);setText('');
    const history=messages.filter(m=>!m.error&&m.content).slice(-12).map(({role,content})=>({role,content}));
    let answer:Message={role:'assistant',content:'',status:'正在分析…',base:context.space?.scene};
    setMessages([...messages,{role:'user',content:question},answer]);
    function update(patch:Partial<Message>){
      if(request.current!==controller)return;
      const next=answer={...answer,...patch};
      setMessages(old=>[...old.slice(0,-1),next]);
    }
    let complete=false;
    try{
      await client.copilotChatStream({question,history,context},event=>{
        if(controller.signal.aborted||complete)return;
        switch(event.type){
          case 'status':update({status:event.text});break;
          case 'tool':update({tools:[...answer.tools??[],event.tool]});break;
          case 'delta':update({content:answer.content+event.text,status:'正在生成…'});break;
          case 'error':throw Error(event.detail);
          case 'done':complete=true;setEngine({provider:event.provider,model:event.model});
            update({status:undefined,content:event.reply||answer.content,tools:event.tools_used,actions:event.actions});break;
        }
      },controller.signal);
      if(!complete)throw Error('回复中断，请重试');
    }catch(e){update({status:undefined,error:controller.signal.aborted?'已停止':String(e)});}
    finally{if(request.current===controller){request.current=null;setBusy(false);}}
  }
  if(!open)return null;
  const mode=!engine?error||'读取配置中…':engine.provider==='offline'?'本地离线光学引擎':`${config?.presets.find(p=>p.id===engine.provider)?.label??engine.provider} · ${engine.model}`;
  const bar='当前上下文 · '+summary(context);
  const choices=prompts[context.view==='experiment'||context.view==='space'||context.view==='analysis'?context.view:'home'];
  const chips=<div className="cp-row cp-chips">{choices.map(q=><button disabled={busy} key={q} onClick={()=>void send(q)}>{q}</button>)}</div>;
  return <aside className="cp-drawer pl-fade-in" aria-label="光学 AI 副驾驶" onKeyDown={e=>{if(e.key==='Escape')onClose();}}>
    <header className="cp-row"><h2>光学 AI 副驾驶</h2><button aria-expanded={settings} onClick={()=>toggle(!settings)}>模型配置</button><button onClick={clear}>清空</button><button aria-label="关闭助手" onClick={onClose}>×</button></header>
    <div className="cp-mode" title={mode}>{mode}</div>
    {settings&&(config?<Settings client={client} config={config} onSave={c=>{setEngine(c);setConfig(c);toggle(false);}}/>:<div role="status">{error||'正在读取配置…'}</div>)}
    <div className="cp-context" title={bar}>{bar}</div>
    <div className="cp-log" ref={log} role="log">
      {!messages.length&&chips}
      {messages.map((m,i)=>m.role==='user'?<div className="cp-user" key={i}>{m.content}</div>:<article key={i} className="pl-fade-in">
        {m.tools?.map((t,k)=><span key={k} className="cp-tool">✓ {t.label} · {t.summary}</span>)}
        <CopilotMessage content={m.content}/>
        {m.status&&<small role="status">{m.status}</small>}{m.error&&<div className="cp-error">{m.error}</div>}
        {m.actions?.map((a,j)=><div key={j} className="cp-action"><Action a={a} host={props} stale={m.base!==context.space?.scene} applied={!!m.applied?.includes(j)} mark={()=>setMessages(old=>old.map((item,k)=>k===i?{...item,applied:[...item.applied??[],j]}:item))}/></div>)}
      </article>)}
    </div>
    {!!messages.length&&<details><summary>快捷提问</summary>{chips}</details>}
    <div className="cp-composer"><textarea rows={2} aria-label="问题" value={text} placeholder="询问光学问题…" onChange={e=>setText(e.target.value)} onKeyDown={e=>{
      if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void send(text);}
    }}/>{busy?<button onClick={()=>request.current?.abort()}>停止</button>:<button className="cp-primary" disabled={!text.trim()} onClick={()=>void send(text)}>发送</button>}</div>
  </aside>;
}
