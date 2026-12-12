import type {WorkbenchesMeta} from '../api/types';
export function SpaceComparison({meta,onClose,onLoad,onEnter}:{meta:WorkbenchesMeta;onClose:()=>void;onLoad:(name:string)=>void;onEnter:(key:string)=>void}){
 return <dialog open className="w2-modal"><button className="w2-close" onClick={onClose}>关闭</button><h2>专题对照表</h2><div className="w2-coverage">{Object.entries(meta.space.coverage).map(([key,c])=><article key={key}><strong>{key}</strong><small>{c.status}</small><p>{c.description}</p>{c.preset&&<button onClick={()=>onLoad(c.preset!)}>载入可编辑光路</button>}<button onClick={()=>onEnter(key)}>进入专题实验</button></article>)}</div></dialog>;
}
