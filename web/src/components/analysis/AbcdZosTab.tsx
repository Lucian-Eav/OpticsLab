import { useEffect, useMemo, useState } from 'react';
import type { AbcdCascadeElement, WorkbenchesMeta } from '../../api/types';
import type { OpticsClient } from '../../api/client';
import type { ImportedAbcd, Snapshot } from '../../views/AnalysisView';
import {AnalysisPlot} from './AnalysisPlot';
import { ErrorLine } from '../../workbench/Controls';
import { useCalculation } from './useCalculation';
const labels:Record<string,string>={space:'自由空间',thin_lens:'薄透镜',curved_mirror:'球面反射镜',flat_interface:'平面折射面',curved_interface:'球面折射面',dielectric_slab:'介质平板'};
const defaultElement = (kind: AbcdCascadeElement['kind']): AbcdCascadeElement => ({
    kind,
    ...(kind === 'space' || kind === 'dielectric_slab' ? { d_mm: 100 } : kind === 'thin_lens' ? { f_mm: 100 } : kind === 'curved_mirror' || kind === 'curved_interface' ? { R_mm: 100 } : {}),
    ...(kind === 'flat_interface' || kind === 'curved_interface' ? { n1: 1, n2: 1.5 } : kind === 'dielectric_slab' ? { n: 1.5 } : {})
});
const presets: Record<string, AbcdCascadeElement[]> = { '单透镜成像 (200-f100-200)': [{ kind: 'space', d_mm: 200 }, { kind: 'thin_lens', f_mm: 100 }, { kind: 'space', d_mm: 200 }], '2f 傅里叶变换': [{ kind: 'space', d_mm: 100 }, { kind: 'thin_lens', f_mm: 100 }, { kind: 'space', d_mm: 100 }], '厚双凸透镜 (N-BK7)': [{ kind: 'curved_interface', R_mm: 50, n1: 1, n2: 1.5168 }, { kind: 'dielectric_slab', d_mm: 8, n: 1.5168 }, { kind: 'curved_interface', R_mm: -50, n1: 1.5168, n2: 1 }], '对称共焦谐振腔': [{ kind: 'space', d_mm: 100 }, { kind: 'curved_mirror', R_mm: 100 }, { kind: 'space', d_mm: 100 }, { kind: 'curved_mirror', R_mm: 100 }] };
export function AbcdZosTab({ client, meta, current, initial, importedAbcd }: {
    importedAbcd?: ImportedAbcd;
    client: OpticsClient;
    meta: WorkbenchesMeta;
    current: Snapshot;
    initial?: Snapshot;
    onSend?: (s: Snapshot) => void;
}) {
    const [elements, setElements] = useState<AbcdCascadeElement[]>(presets['单透镜成像 (200-f100-200)']), [key, select] = useState(meta.analysis.find(b=>b.uses_bench)?.key??meta.analysis[0]?.key??''), [path, setPath] = useState(''), [backendResult, setBackendResult] = useState(''), [snapshot, setSnapshot] = useState<Snapshot | undefined>(initial);
    useEffect(() => { if (initial) setSnapshot(initial); }, [initial]);
    const [beam,setBeam]=useState({n_in:1,y0_mm:2,theta0_mrad:0,wavelength_nm:532,w0_mm:.5,z0_mm:0});
    const [source,setSource]=useState('');
    useEffect(()=>{
        if(!importedAbcd)return;
        setElements(importedAbcd.elements);
        setBeam(old=>({...old,n_in:1,wavelength_nm:importedAbcd.wavelength_nm}));
        setSource(importedAbcd.title);
    },[importedAbcd]);
    const request = useMemo(() => ({ elements:elements.map(el=>({...el,label:el.label??labels[el.kind]})),n_in:beam.n_in, ray: {y0_mm:beam.y0_mm,theta0_mrad:beam.theta0_mrad}, gaussian: {wavelength_nm:beam.wavelength_nm,w0_mm:beam.w0_mm,z0_mm:beam.z0_mm} }), [elements,beam]);
    const calculation = useCalculation(useMemo(()=>()=>client.calcAbcdCascade(request),[client,request]),140), result = calculation?.data, error = calculation?.error??'';
    async function run(lens?:string) { try {
        const r = await client.runAnalysis(key, meta.analysis.find(x => x.key === key)?.uses_bench ? snapshot?.bench : undefined, meta.analysis.find(x => x.key === key)?.uses_bench ? snapshot?.camera : undefined, lens);
        setBackendResult(`${r.title}\n${r.metrics.map(([k, v]) => `${k}: ${v}`).join('\n')}\n${r.detail}`);
    }
    catch (e) {
        setBackendResult(String(e));
    } }

    const fields: Record<AbcdCascadeElement['kind'], (keyof AbcdCascadeElement)[]> = { space: ['d_mm'], thin_lens: ['f_mm'], curved_mirror: ['R_mm'], flat_interface: ['n1', 'n2'], curved_interface: ['R_mm', 'n1', 'n2'], dielectric_slab: ['d_mm', 'n'] };
    
    return <div className="as-stack"><section className="as-panel"><h3>通用 ABCD 级联矩阵</h3>
    {source&&<p className="as-doublet" role="status">已从材料色散库导入：{source}</p>}
    <div className="as-chips">{Object.entries(presets).map(([name, list]) => <button key={name} onClick={() => {setSource('');setElements(list.map(item => ({ ...item })));}}>{name}</button>)}</div><div className="as-fields">{(Object.keys(beam) as (keyof typeof beam)[]).map(k=><label key={k}>{{n_in:'入射折射率',y0_mm:'光线高度 (mm)',theta0_mrad:'倾角 (mrad)',wavelength_nm:'波长 (nm)',w0_mm:'束腰 (mm)',z0_mm:'束腰偏移 (mm)'}[k]}<input type="number" step="any" value={beam[k]} onChange={e=>{const v=e.currentTarget.valueAsNumber;if(Number.isFinite(v))setBeam({...beam,[k]:v});}}/></label>)}</div><div className="as-element-list">{elements.map((el, i) => <div key={i}><strong>{i + 1}. {el.label??labels[el.kind]}</strong><select aria-label="元件类型" value={el.kind} onChange={e => setElements(elements.map((x, j) => j === i ? defaultElement(e.target.value as AbcdCascadeElement['kind']) : x))}>{Object.entries(labels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>{fields[el.kind].map(k => <label key={k}>{String(k)}<input aria-label={String(k)} type="number" step="any" value={el[k] ?? ''} onChange={e => {const value=e.currentTarget.valueAsNumber;if(Number.isFinite(value))setElements(elements.map((x,j)=>j===i?{...x,[k]:value}:x))}}/></label>)}<button aria-label="上移元件" disabled={!i} onClick={() => setElements(elements.map((x, j) => j === i - 1 ? elements[i] : j === i ? elements[i - 1] : x))}>↑</button><button aria-label="下移元件" disabled={i === elements.length - 1} onClick={() => setElements(elements.map((x, j) => j === i + 1 ? elements[i] : j === i ? elements[i + 1] : x))}>↓</button><button disabled={elements.length <= 1} onClick={() => setElements(elements.filter((_, j) => j !== i))}>删除</button></div>)}</div><div className="as-add-element">{Object.entries(labels).map(([kind, label]) => <button key={kind} disabled={elements.length >= 40} onClick={() => setElements(old => [...old, defaultElement(kind as AbcdCascadeElement['kind'])])}>+ {label}</button>)}</div>{calculation?.error && <ErrorLine value={error}/>}</section>{result && <><section className="as-matrix-results"><div className="as-panel"><h3>总矩阵 · 焦距与主面 (mm)</h3><pre>{`[ ${result.matrix[0].map(n => n.toPrecision(6)).join('  ')} ]\n[ ${result.matrix[1].map(n => n.toPrecision(6)).join('  ')} ]`}</pre><p>det {result.det.toPrecision(5)} · EFL {result.efl_mm?.toPrecision(5) ?? '—'} · BFL {result.bfl_mm?.toPrecision(5) ?? '—'} · FFL {result.ffl_mm?.toPrecision(5) ?? '—'}</p><p>H₁ {result.h1_mm?.toPrecision(5) ?? '—'} · H₂ {result.h2_mm?.toPrecision(5) ?? '—'} · (A+D)/2 {result.half_trace.toPrecision(5)} · <span className="w2-pill">{result.stable ? '稳定腔' : '非稳定腔'}</span></p></div><div className="as-panel"><h3>光线与高斯光束包络</h3><AnalysisPlot title="近轴传播" xlabel="z (mm)" ylabel="y, w (mm)" zeroLine fillEnvelope markers={result.steps.filter(s=>elements[s.index-1]?.kind!=='space').map(s=>({x:s.z_mm,label:s.index+' '+s.label}))} series={[1,-1,0].map(sign=>({label:sign===1?'+w':sign===-1?'−w':'近轴光线',color:sign?'#a986f5':'#63c6d5',x:[0,...result.steps.map(s=>s.z_mm)],y:[sign?sign*beam.w0_mm*Math.hypot(1,beam.z0_mm*beam.wavelength_nm*1e-6/(Math.PI*beam.n_in*beam.w0_mm**2)):beam.y0_mm,...result.steps.map(s=>sign?s.w_mm*sign:s.y_mm)]}))} /></div></section><div className="as-table-wrap"><table className="as-table"><thead><tr>{['序号', '元件', 'z (mm)', 'y (mm)', 'θ (mrad)', 'w (mm)', 'R (mm)'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{result.steps.map(s => <tr key={s.index}>{[s.index, s.label, s.z_mm, s.y_mm, s.theta_mrad, s.w_mm, s.R_mm].map((v, i) => <td key={i}>{typeof v === 'number' ? v.toPrecision(5) : v ?? '—'}</td>)}</tr>)}</tbody></table></div></>}
    <section className="as-panel"><h3>现有自由台副本与 ZOS-API</h3>{meta.analysis.find(b=>b.key===key)?.uses_bench&&<><label><input type="radio" checked={!snapshot} onChange={() => setSnapshot(undefined)}/>单透镜成像示例</label><label><input type="radio" checked={!!snapshot} onChange={() => setSnapshot(structuredClone(current))}/>导入当前二维同轴台副本</label>{snapshot&&<small>{snapshot.name} · {snapshot.bench.elements.length} 个元件</small>}</>}<select value={key} onChange={e => {setBackendResult('');select(e.target.value)}}>{meta.analysis.map(b => <option key={b.key} value={b.key}>{b.title}</option>)}</select>{!meta.analysis.find(b=>b.key===key)?.uses_bench&&<input type="text" placeholder="本机 .zmx 文件路径" value={path} onChange={e => setPath(e.target.value)}/>}<button onClick={() => void run()}>{meta.analysis.find(b=>b.key===key)?.uses_bench?'计算':'检测本机 API 许可'}</button>{!meta.analysis.find(b=>b.key===key)?.uses_bench&&<button disabled={!path.trim()} onClick={()=>void run(path.trim())}>计算镜头副本一阶数据</button>}{backendResult && <pre>{backendResult}</pre>}</section></div>;
}
