import { invoke } from '@tauri-apps/api/core';
import type {CopilotConfig,CopilotConfigPatch,CopilotRequest,CopilotResponse,CopilotStreamEvent,CopilotTestResult} from './types';
import type { InspectedDocument, ObservationNote, ObservationsResponse, ProjectSummary } from './types';
import type { Catalog, Frame, Header, Lesson, MeshData, ScreenData } from './types';
import type { AnalysisResult, AssistantAnswer, AxisBench, AxisResult, ChatTurn, RayScene, RayTrace, SpaceScene, SpaceTrace, Vec3, WorkbenchesMeta } from './types';
import type {AbcdCascadeRequest,AbcdCascadeResponse,CompareCurve,CompareResponse,FitRequest,FitResponse,MaterialMeta,MaterialsEvalRequest,MaterialsEvalResponse,PhotonicsRequest} from './types';

export function decodeDetectorFloat32(b64:string){
  const raw=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
  if(raw.length%4) throw Error('探测器浮点数据不完整');
  const view=new DataView(raw.buffer);
  return Float32Array.from({length:raw.length/4},(_,i)=>view.getFloat32(i*4,true));
}

export function unpackBinaryFrame(buffer:ArrayBuffer): Frame {
  if (buffer.byteLength < 4) throw Error('缺少帧头');
  const end = 4 + new DataView(buffer).getUint32(0,true), body = Math.ceil(end/4)*4;
  if (body > buffer.byteLength) throw Error('帧头被截断');
  const header:Header = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(new Uint8Array(buffer,4,end-4)));
  if (!header?._blobs || typeof header._blobs !== 'object' || Array.isArray(header._blobs)) throw Error('缺少数据目录');
  const floats:Frame['floats'] = Object.create(null), bytes:Frame['bytes'] = Object.create(null);
  for (const [name,span] of Object.entries(header._blobs)) {
    if (!Array.isArray(span) || span.length!==2 || !span.every(n=>Number.isSafeInteger(n)&&n>=0)) throw Error('无效的数据范围');
    const [offset,size]=span;
    if (offset%4 || body+offset+size>buffer.byteLength) throw Error('数据越界');
    if (name==='camera') bytes[name]=new Uint8Array(buffer,body+offset,size);
    else {
      if(size%4) throw Error('浮点数据长度错误');
      floats[name]=new Float32Array(buffer,body+offset,size/4);
    }
  }
  return {header,floats,bytes};
}

function hydrate<T extends {id:number}>(items:T[], previous:Map<number,T>, field:keyof T) {
  const next=new Map<number,T>();
  for(const item of items){
    const value=field in item ? item : previous.get(item.id);
    if(!value) throw Error(`缺少场景部件 ${item.id}`);
    next.set(item.id,value);
  }
  return next;
}

export class OpticsClient {
  private socket?:WebSocket;
  private selected='';
  private pendingNote?:ObservationNote;
  private seq=0;
  private selectSeq=0;
  latestSeq=0;
  constructor(readonly baseUrl:string, private token:string) {}
  static async create(){
    const query=new URLSearchParams(location.search);
    const config='__TAURI_INTERNALS__' in window ? await invoke<{port:number;token:string}>('get_backend_config') : {
      port:Number(query.get('port')??import.meta.env.VITE_BACKEND_PORT??8765), token:query.get('token')??import.meta.env.VITE_BACKEND_TOKEN??''};
    if(!Number.isInteger(config.port)||config.port<1||config.port>65535) throw Error('后端端口无效');
    return new OpticsClient(`http://127.0.0.1:${config.port}`,config.token);
  }
  private async get<T>(path:string):Promise<T>{
    const response=await fetch(this.baseUrl+path,{headers:this.token?{'X-OpticsLab-Token':this.token}:{}});
    if(!response.ok) throw Error(`读取失败 (${response.status})`);
    return response.json();
  }
  fetchCatalog(){return this.get<Catalog>('/api/catalog');}
  copilotConfig(){return this.get<CopilotConfig>('/api/copilot/config');}
  saveCopilotConfig(patch:CopilotConfigPatch){return this.post<CopilotConfig>('/api/copilot/config',patch);}
  testCopilotConnection(patch:CopilotConfigPatch={}){return this.post<CopilotTestResult>('/api/copilot/test',patch);}
  copilotChat(body:CopilotRequest){return this.post<CopilotResponse>('/api/copilot/chat',body);}
  async copilotChatStream(body:CopilotRequest,onEvent:(event:CopilotStreamEvent)=>void,signal?:AbortSignal):Promise<void>{
    const response=await fetch(this.baseUrl+'/api/copilot/chat/stream',{
      method:'POST',headers:{'Content-Type':'application/json','X-OpticsLab-Token':this.token},body:JSON.stringify(body),signal
    });
    if(!response.ok || !response.body)throw Error(`副驾驶响应不可用 (${response.status})`);
    const reader=response.body.getReader(),decoder=new TextDecoder('utf-8');
    let buffer='';
    try{
      while(true){
        const {value,done}=await reader.read();
        const lines=(buffer+decoder.decode(value,{stream:!done})).split('\n');
        buffer=done?'':lines.pop()!;
        for(const line of lines){
          if(!line.startsWith('data:'))continue;
          const data=line.slice(5).trim();
          if(data)onEvent(JSON.parse(data));
        }
        if(done)return;
      }
    }finally{void reader.cancel().catch(()=>{});reader.releaseLock();}
  }
  private async post<T>(path:string,body:unknown):Promise<T>{
    const r=await fetch(this.baseUrl+path,{method:'POST',headers:{'Content-Type':'application/json','X-OpticsLab-Token':this.token},body:JSON.stringify(body)});
    if(!r.ok){const detail=(await r.json().catch(()=>({}))).detail;throw Error(typeof detail==='string'?detail:detail?JSON.stringify(detail):`${path} (${r.status})`);}
    return r.json();
  }
  workbenchesMeta(){return this.get<WorkbenchesMeta>('/api/workbenches/meta');}
  projectSummary(){return this.get<ProjectSummary>('/api/projects/summary');}
  projectObservations(){return this.get<ObservationsResponse>('/api/projects/observations');}
  parseObservations(json_text:string){return this.post<ObservationsResponse>('/api/projects/observations/parse',{json_text});}
  previewRestoreObservation(note:ObservationNote){return this.post<{key:string;name:string;domain:string;restored_params:Record<string,number>}>('/api/projects/observations/preview-restore',{note});}
  inspectProjectDocument(json_text:string){return this.post<InspectedDocument>('/api/projects/inspect-document',{json_text});}
  spacePreset(name:string){return this.get<{scene:SpaceScene;name:string;json_text:string}>('/api/space/preset/'+encodeURIComponent(name));}
  placeSpaceElement(scene:SpaceScene,active_id:string,kind:string,position?:Vec3){return this.post<{scene:SpaceScene;added_id:string}>('/api/space/place',{scene,active_id,kind,position});}
  importSpace(json_text:string){return this.post<{scene:SpaceScene;json_text:string}>('/api/space/import',{json_text});}
  exportSpace(scene:SpaceScene){return this.post<{json_text:string}>('/api/space/export',{scene});}
  traceSpace(scene:SpaceScene,camera_id?:string){return this.post<SpaceTrace>('/api/space/trace',{scene,camera_id:camera_id||null});}
  axisPreset(name:string){return this.get<{bench:AxisBench;name:string;json_text:string}>('/api/axis/preset/'+encodeURIComponent(name));}
  importAxis(json_text:string){return this.post<{bench:AxisBench;json_text:string}>('/api/axis/import',{json_text});}
  exportAxis(bench:AxisBench){return this.post<{json_text:string}>('/api/axis/export',{bench});}
  solveAxis(bench:AxisBench,camera_id?:string){return this.post<AxisResult>('/api/axis/solve',{bench,camera_id:camera_id||null});}
  rayExample(key:string){return this.get<{scene:RayScene;key:string;json_text:string}>('/api/ray/example/'+encodeURIComponent(key));}
  importRay(json_text:string){return this.post<{scene:RayScene;json_text:string}>('/api/ray/import',{json_text});}
  exportRay(scene:RayScene){return this.post<{json_text:string}>('/api/ray/export',{scene});}
  traceRay(scene:RayScene){return this.post<RayTrace>('/api/ray/trace',{scene});}
  runAnalysis(backend_key:string,bench?:AxisBench,camera_id?:string,lens_file?:string){return this.post<AnalysisResult>('/api/analysis/run',{backend_key,bench,camera_id:camera_id||null,lens_file});}
  fitCurve(body:FitRequest){return this.post<FitResponse>('/api/analysis/fit',body);}
  compareCurves(curves:CompareCurve[]){return this.post<CompareResponse>('/api/analysis/compare',{curves});}
  fetchMaterials(){return this.get<MaterialMeta[]>('/api/analysis/materials');}
  evalMaterials(body:MaterialsEvalRequest){return this.post<MaterialsEvalResponse>('/api/analysis/materials/eval',body);}
  calcPhotonics<T>(body:PhotonicsRequest){return this.post<T>('/api/analysis/photonics',body);}
  calcAbcdCascade(body:AbcdCascadeRequest){return this.post<AbcdCascadeResponse>('/api/analysis/abcd-cascade',body);}
  assistantStatus(){return this.get<{model_installed:boolean}>('/api/assistant/status');}
  assistantInspect(scene:SpaceScene,selected_id:string,camera_id:string){return this.post<{report:string;observation:string}>('/api/assistant/inspect',{scene,selected_id,camera_id});}
  assistantAlign(scene:SpaceScene){return this.post<{scene:SpaceScene;notes:string}>('/api/assistant/align',{scene});}
  assistantAsk(scene:SpaceScene,selected_id:string,camera_id:string,question:string,history:ChatTurn[]=[]){return this.post<AssistantAnswer>('/api/assistant/ask',{scene,selected_id,camera_id,question,history});}
  async fetchDefaultMask(): Promise<{shape:[number,number];mask:number[][]}>{
    const res=await this.get<{shape:[number,number];mask:number[]|number[][]}>('/api/aperture/default-mask');
    const [h,w]=res.shape;
    if(Array.isArray(res.mask)&&res.mask.length>0&&Array.isArray(res.mask[0])) return {shape:[h,w],mask:res.mask as number[][]};
    const flat=res.mask as number[];
    const mask=Array.from({length:h},(_,y)=>flat.slice(y*w,(y+1)*w));
    return {shape:[h,w],mask};
  }
  get requestedSeq(){return this.seq;}
  fetchLesson(key:string){return this.get<Lesson>('/api/lessons/'+encodeURIComponent(key));}
  connectWs(onFrame:(frame:Frame)=>void,onError:(message:string)=>void){
    let stopped=false, delay=300, timer=0;
    const open=()=>{
      const url=new URL('/ws/session',this.baseUrl); url.protocol='ws:';
      if(this.token)url.searchParams.set('token',this.token);
      const ws=this.socket=new WebSocket(url); ws.binaryType='arraybuffer';
      let meshes=new Map<number,MeshData>(),screens=new Map<number,ScreenData>();
      ws.onopen=()=>{if(this.pendingNote)this.sendRestoreNote(this.pendingNote);else if(this.selected)this.sendSelect(this.selected);};
      ws.onmessage=e=>{
        if(stopped)return;
        try {
          if(typeof e.data==='string'){const msg=JSON.parse(e.data);if(msg.type==='error')onError(msg.detail);return;}
          const frame=unpackBinaryFrame(e.data), h=frame.header;
          if(h.seq<this.selectSeq || h.key!==this.selected || h.seq<=this.latestSeq)return;
          meshes=hydrate(h.bench3d.meshes,meshes,'positions');screens=hydrate(h.bench3d.screens,screens,'vertices');
          h.bench3d.meshes=[...meshes.values()];h.bench3d.screens=[...screens.values()];
          this.latestSeq=h.seq;delay=300;onFrame(frame);
        }catch(error){onError(String(error));ws.close();}
      };
      ws.onclose=e=>{if(stopped)return;if(e.code===4401){onError('后端令牌无效');return;}
        onError('连接中断，正在重连。重新连接将开始新的实验会话。');timer=window.setTimeout(open,delay);delay=Math.min(5000,delay*2);};
    };
    open();return ()=>{stopped=true;clearTimeout(timer);if(this.socket){this.socket.onopen=null;this.socket.close();}this.selected='';this.pendingNote=undefined;};
  }
  private send(type:string,fields:object){if(this.socket?.readyState!==WebSocket.OPEN)return 0;
    this.socket.send(JSON.stringify({type,...fields,seq:++this.seq}));return this.seq;}
  sendSelect(key:string){this.pendingNote=undefined;this.selected=key;this.selectSeq=this.send('select',{key});}
  sendRestoreNote(note:ObservationNote){
    this.pendingNote=note;this.selected=note.id;
    this.selectSeq=this.send('restore_note',{note});
    if(this.selectSeq)this.pendingNote=undefined;
  }
  sendAdjust(key:string,value:number){return this.send('adjust',{key,value});}
  sendPreset(index:number){return this.send('preset',{index});}
  sendExposure(ev:number,noise:boolean){return this.send('exposure',{ev,noise});}
  sendAction(action:string,options?:string|{mask:number[][];select_freehand?:boolean}){
    return this.send('action',{action,...(typeof options==='string'?{polar_action:options}:options)});
  }
}
