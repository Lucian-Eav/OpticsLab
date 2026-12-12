import {useCallback,useEffect,useRef,useState} from 'react';
import type {SpaceScene,AxisBench,RayScene} from '../api/types';

export type Document = SpaceScene|AxisBench|RayScene;
export const blankSpace:SpaceScene={format:'opticslab.space',version:1,length_unit:'mm',angle_unit:'deg',elements:[]};
export const blankAxis:AxisBench={format:'opticslab.axis',version:1,length_unit:'mm',elements:[]};
export const blankRay:RayScene={format:'opticslab.rays',version:1,unit:'mm',title:'空白光路',extensions:false,elements:[]};

export function useDocument<D extends Document>(blank:D){
  const [s,set]=useState({doc:blank,saved:blank,name:'未命名',past:[] as D[],future:[] as D[],selectedId:'',cameraId:''});
  const revision=useRef(0),savedRevision=useRef(0);
  const load=useCallback((doc:D,name:string)=>{revision.current++;savedRevision.current=revision.current;set({doc,saved:doc,name,past:[],future:[],selectedId:'',cameraId:''});},[]);
  const edit=(doc:D)=>set(v=>{if(v.doc===doc)return v;revision.current++;return {...v,doc,past:[...v.past.slice(-199),v.doc],future:[]};});
  const detectors=s.doc.elements.filter(e=>e.kind==='camera'||e.kind==='probe');
  return {...s,load,edit,dirty:revision.current!==savedRevision.current,
    selectedId:s.doc.elements.some(e=>e.id===s.selectedId)?s.selectedId:s.doc.elements[0]?.id||'',
    cameraId:detectors.find(e=>e.id===s.cameraId)?.id||detectors[0]?.id||'',
    select:(selectedId:string)=>set(v=>({...v,selectedId})),camera:(cameraId:string)=>set(v=>({...v,cameraId})),
    markSaved:(saved:D)=>{savedRevision.current=revision.current;set(v=>({...v,saved}));},undo:()=>set(v=>{if(!v.past.length)return v;revision.current++;return {...v,doc:v.past.at(-1)!,past:v.past.slice(0,-1),future:[v.doc,...v.future]};}),
    redo:()=>set(v=>{if(!v.future.length)return v;revision.current++;return {...v,doc:v.future[0],past:[...v.past,v.doc],future:v.future.slice(1)};})};
}
export type Editor<D extends Document> = ReturnType<typeof useDocument<D>>;

// Only the latest debounced request is queued behind the running solver.
export function useSolve<T>(solve:()=>Promise<T>){
  const [state,set]=useState<{result?:T;updating:boolean;error:string}>({updating:true,error:''});
  const queue=useRef<(()=>void)|null>(null),busy=useRef(false);
  useEffect(()=>{
    let active=true;queue.current=null;set(v=>({...v,updating:true,error:''}));
    const run=async()=>{busy.current=true;
      try{const result=await solve();if(active)set({result,updating:false,error:''});}
      catch(e){if(active)set({updating:false,error:String(e)});}
      finally{busy.current=false;const next=queue.current;queue.current=null;next?.();}
    };
    const timer=setTimeout(()=>{if(busy.current)queue.current=run;else void run();},60);
    return ()=>{active=false;clearTimeout(timer);queue.current=null;};
  },[solve]);return state;
}
