import { useEffect, useMemo, useState } from 'react';
import type { CascadeDesign } from '../../views/AnalysisView';
import type { AxisBench, AxisElement, WorkbenchesMeta, MaterialEvalRow, MaterialMeta, MaterialsEvalResponse } from '../../api/types';
import type { OpticsClient } from '../../api/client';
import { AnalysisPlot, PlotSeries } from './AnalysisPlot';
import { useCalculation } from './useCalculation';
const colors = ['#a986f5', '#60c5d5', '#f1bd68', '#e87878', '#87c77d'];
type Glass = MaterialEvalRow & {probe:{n:number}};
function isGlass(m:MaterialEvalRow):m is Glass {
    return !m.is_metal && !!m.probe && Number.isFinite(m.probe.n) && m.probe.n>0;
}
function singleLens(m:Glass,wavelength_nm:number):CascadeDesign {
    const n=m.probe.n;
    return {title:m.name+' 双凸厚透镜',wavelength_nm,elements:[
        {kind:'curved_interface',R_mm:50,n1:1,n2:n,label:m.name+' 前面'},
        {kind:'dielectric_slab',d_mm:8,n,label:m.name+' 厚度'},
        {kind:'curved_interface',R_mm:-50,n1:n,n2:1,label:m.name+' 后面'},
        {kind:'space',d_mm:100,label:'像方焦距观察段'},
    ]};
}
function doublet(data:MaterialsEvalResponse):CascadeDesign|undefined {
    // Keep the same Abbe-number order as the solver, even when metals are selected.
    const visible=data.materials.filter(m=>m.vd!=null);
    const [a,b]=visible;
    if(!data.doublet_pair||visible.length!==2||!isGlass(a)||!isGlass(b))return;
    const {f1_mm,f2_mm}=data.doublet_pair;
    const n1=a.probe.n,n2=b.probe.n;
    if(n1<=1||n2<=1||![f1_mm,f2_mm].every(f=>Number.isFinite(f)&&f!==0))return;
    const R1=2*(n1-1)*f1_mm,R2=-R1;
    const invR3=1/R2-1/((n2-1)*f2_mm);
    const R3=Math.abs(invR3)>1e-9?1/invR3:1e6;
    return {title:a.name+' + '+b.name+' 消色差双胶合',wavelength_nm:data.probe_nm,elements:[
        {kind:'curved_interface',R_mm:R1,n1:1,n2:n1,label:a.name+' 前面'},
        {kind:'dielectric_slab',d_mm:6,n:n1,label:a.name+' 厚度'},
        {kind:'curved_interface',R_mm:R2,n1,n2,label:'胶合界面'},
        {kind:'dielectric_slab',d_mm:3,n:n2,label:b.name+' 厚度'},
        {kind:'curved_interface',R_mm:R3,n1:n2,n2:1,label:b.name+' 后面'},
        {kind:'space',d_mm:100,label:'像方焦距观察段'},
    ]};
}
function axisDesign(meta:WorkbenchesMeta,data:MaterialsEvalResponse){
    const {specs}=meta.axis;
    const pair=data.doublet_pair;
    if(!pair)return;
    const wave=specs.source?.find(s=>s.key==='wavelength_nm');
    const focal=specs.lens?.find(s=>s.key==='f_mm');
    if(!wave||!focal||!specs.camera)return {error:'同轴台元件规格不可用'};
    if(data.probe_nm<wave.low||data.probe_nm>wave.high)return {error:'同轴台波长范围：'+wave.low+'–'+wave.high+' nm'};
    if([pair.f1_mm,pair.f2_mm].some(f=>Math.abs(f)<10||f<focal.low||f>focal.high))
        return {error:'同轴台焦距须在 '+focal.low+' 至 '+focal.high+' mm 内，且绝对值不小于 10 mm'};
    function build():AxisBench {
        function part(kind:string,z_mm:number,override:Record<string,number>={}):AxisElement {
            const params=Object.fromEntries(specs[kind].map(s=>[s.key,s.initial]));
            return {id:crypto.randomUUID(),kind,z_mm,params:{...params,...override}};
        }
        return {format:'opticslab.axis',version:1,length_unit:'mm',elements:[
            part('source',0,{wavelength_nm:data.probe_nm}),
            part('lens',80,{f_mm:pair!.f1_mm}),part('lens',92,{f_mm:pair!.f2_mm}),part('camera',186),
        ]};
    }
    return {build};
}
export function MaterialsTab({ client,meta,onImport,onSendToAxisBench }: {
    meta:WorkbenchesMeta;
    onImport:(design:CascadeDesign)=>void;
    onSendToAxisBench?:(bench:AxisBench,name:string)=>void;
    client: OpticsClient;
}) {
    const [materials, setMaterials] = useState<MaterialMeta[]>([]), [selection, setSelection] = useState(['nbk7', 'nsf11', 'fused_silica']);
    const [min, setMin] = useState(350), [max, setMax] = useState(1600), [probe, setProbe] = useState(587.6), [quantity, setQuantity] = useState('n'), [fetchError, setFetchError] = useState('');
    useEffect(() => { let live = true; client.fetchMaterials().then(v => { if (live)
        setMaterials(v); }).catch(e => live && setFetchError(String(e))); return () => { live = false; }; }, [client]);
    const keys = useMemo(() => selection.filter(k => materials.some(m => m.key === k)).slice(0, 5), [selection, materials]);
    const run = useMemo(()=>keys.length && Number.isFinite(min) && Number.isFinite(max) && Number.isFinite(probe) && max > min ? () => client.evalMaterials({ keys, w_min_nm: min, w_max_nm: max, probe_nm: probe }) : undefined,[client,keys,min,max,probe]);
    const response = useCalculation<MaterialsEvalResponse>(run), data = response?.data;
    const fields = quantity === 'metal_r' ? [['垂直反射率 R', 'reflectance']] as const : quantity === 'metal_k' ? [['消光系数 κ', 'kappa']] as const : quantity === 'ng' ? [['群折射率 n_g', 'ng']] as const : quantity === 'gvd' ? [['GVD fs²/mm', 'gvd_fs2_mm']] as const : [['折射率 n', 'n']] as const;
    const chartSeries: PlotSeries[] = (data?.materials ?? []).flatMap((m, i) => fields.map(([label, key]) => ({ label: `${m.name} ${label}`, color: colors[i % colors.length], x: data!.wavelength_nm, y: (m[key] ?? data!.wavelength_nm.map(() => null)) as (number | null)[] })));
    const toggle = (key: string) => setSelection(old => old.includes(key) ? old.filter(x => x !== key) : old.length < 5 ? [...old, key] : old);
    const pickQuantity = (q: string) => {
        setQuantity(q);
        if ((q === 'metal_r' || q === 'metal_k') && !selection.includes('gold')) {
            setSelection(old => old.length < 5 ? [...old, 'gold'] : [...old.slice(0, 4), 'gold']);
        }
    };
    const design=data&&doublet(data);
    const axis=data&&design&&axisDesign(meta,data);
    const probeFields = [['n', 'n'], ['ng', 'ng'], ['gvd_fs2_mm', 'GVD'], ['brewster_deg', 'θB'], ['critical_deg', 'θc'], ['vd', 'Vd'], ['kappa', 'κ'], ['reflectance', 'R'], ['skin_depth_nm', 'δ']] as const;
    return <section className="as-grid"><aside className="as-panel"><h3>材料数据库</h3>{fetchError && <p role="alert">{fetchError}</p>}<div className="as-materials">{[...new Set(materials.map(m=>m.category))].map(category=><fieldset key={category}><legend>{category}</legend>{materials.filter(m=>m.category===category).map(m => <button key={m.key} aria-pressed={selection.includes(m.key)} disabled={selection.includes(m.key)?selection.length===1:selection.length>=5} onClick={() => toggle(m.key)}>{m.name}</button>)}</fieldset>)}</div><label>最短波长 (nm)<input type="number" min={1} value={min} onChange={e => setMin(+e.target.value)}/></label><label>最长波长 (nm)<input type="number" min={1} value={max} onChange={e => setMax(+e.target.value)}/></label><label>探测波长 (nm)<input type="number" min={1} value={probe} onChange={e => setProbe(+e.target.value)}/></label><div className="as-chips">{[[486.1, 'F'], [532, '532'], [587.6, 'd'], [632.8, 'He-Ne'], [656.3, 'C'], [1064, '1064'], [1550, '1550']].map(([n, label]) => <button key={n} onClick={() => setProbe(+n)}>{n} nm ({label})</button>)}</div><select value={quantity} onChange={e => pickQuantity(e.target.value)}><option value="n">折射率 n(λ)</option><option value="ng">群折射率 n_g(λ)</option><option value="gvd">群速度色散 GVD (fs²/mm)</option><option value="metal_r">金属反射率 R(λ)</option><option value="metal_k">金属消光系数 κ(λ)</option></select></aside><div className="as-panel">{response?.error && <p role="alert">{response.error}</p>}{data && <><AnalysisPlot title="材料色散" xlabel="波长 (nm)" ylabel={fields.map(x => x[0]).join(', ')} vline={{ x: probe, label: `探测 ${probe} nm` }} series={chartSeries}/><div className="as-table-wrap"><table className="as-table"><thead><tr>{['材料', '有效波段', 'n', 'n_g', 'GVD (fs²/mm)', 'θB', 'θc', 'Vd', 'κ', 'R', 'δ'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{data.materials.map(m => <tr key={m.key}><td>{m.name} {isGlass(m)&&<button onClick={()=>onImport(singleLens(m,data.probe_nm))}>→ ABCD</button>}</td><td>{m.range_nm.join('–')} nm</td>{probeFields.map(([key]) => { const value = m.probe?.[key]; return <td key={key}>{value == null ? '—' : Number(value).toPrecision(5)}</td>; })}</tr>)}</tbody></table></div>{data.doublet_pair && <section className="as-doublet"><h3>消色差双胶合透镜配对 (f = 100 mm)</h3>f₁ {data.doublet_pair.f1_mm.toPrecision(5)} mm · f₂ {data.doublet_pair.f2_mm.toPrecision(5)} mm · 二级光谱 Δf {data.doublet_pair.secondary_spectrum_mm.toPrecision(5)} mm
    {design?<div className="as-chips">
        <button onClick={()=>onImport(design)}>送入 ABCD 厚透镜级联 →</button>
        {onSendToAxisBench&&<button disabled={!axis?.build} onClick={()=>axis?.build&&onSendToAxisBench(axis.build(),design.title)}>发送至二维同轴台 →</button>}
        {axis?.error&&<small>{axis.error}</small>}
    </div>:<p>当前波长下缺少有效的双胶合折射率数据。</p>}
    </section>}</>}</div></section>;
}
