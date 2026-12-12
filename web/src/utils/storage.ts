import type {CapturedCurve} from '../api/types';

export type ThemeMode='dark'|'light';
export type RenderQuality='standard'|'high';
export type CompletedExperiments=string[];
export interface SavedNote {id:string;experimentKey:string;experimentName:string;domain:string;savedAt:string;note:string;params:Record<string,number>;readings:[string,string][]}
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const strings=(v:Record<string,unknown>,keys:string[])=>keys.every(k=>typeof v[k]==='string');
const nums=(v:unknown):v is number[]=>Array.isArray(v)&&v.length>0&&v.every(Number.isFinite);
function curve(v:unknown):v is CapturedCurve{return record(v)&&strings(v,['id','label','source','xlabel','ylabel','capturedAt'])&&nums(v.x)&&nums(v.y)&&v.x.length===v.y.length;}
function note(v:unknown):v is SavedNote{return record(v)&&strings(v,['id','experimentKey','experimentName','domain','savedAt','note'])&&record(v.params)&&Object.values(v.params).every(Number.isFinite)&&Array.isArray(v.readings)&&v.readings.every(r=>Array.isArray(r)&&r.length===2&&r.every(s=>typeof s==='string'));}
function read(key:string){try{return localStorage.getItem('opticslab.'+key);}catch{return null;}}
function list<T>(key:string,valid:(v:unknown)=>v is T,cap=Infinity):T[]{try{const v:unknown=JSON.parse(read(key)??'[]');return Array.isArray(v)?v.filter(valid).slice(0,cap):[];}catch{return [];}}
export const loadTheme=():ThemeMode=>read('theme')==='light'?'light':'dark';
export const loadBloom=():boolean=>read('bloom')!=='false';
export const loadQuality=():RenderQuality=>read('quality')==='high'?'high':'standard';
export const loadCompleted=():CompletedExperiments=>[...new Set(list('completed',(v):v is string=>typeof v==='string'))];
export const loadCurves=()=>list('capturedCurves',curve,16);
export const loadNotes=()=>list('notes',note,60);
export function persist(key:'theme'|'quality'|'bloom'|'completed'|'capturedCurves'|'notes',value:unknown){try{localStorage.setItem('opticslab.'+key,typeof value==='string'?value:JSON.stringify(value));return true;}catch{return false;}}
export function applyTheme(theme:ThemeMode){document.documentElement.dataset.theme=theme;const meta=document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')??document.head.appendChild(document.createElement('meta'));meta.name='theme-color';meta.content=theme==='dark'?'#0D0E14':'#F6F7FB';}
