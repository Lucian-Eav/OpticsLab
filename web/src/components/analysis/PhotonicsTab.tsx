import {useMemo,useState} from 'react';
import type {OpticsClient} from '../../api/client';
import type {PhotonicsRequest} from '../../api/types';
import {useCalculation} from './useCalculation';

const labels:Record<string,string>={wavelength_nm:'波长 λ (nm)',frequency_thz:'频率 ν (THz)',wavenumber_cm1:'波数 (cm⁻¹)',energy_ev:'光子能量 (eV)',angular_freq_rad_ps:'角频率 ω (rad/ps)',bandwidth_ghz:'频率带宽 Δν (GHz)',pulse_fwhm_fs:'转换极限脉宽 FWHM (fs)',coherence_length_um:'相干长度 (μm)',rayleigh_mm:'瑞利长度 (mm)',divergence_mrad:'远场半发散角 (mrad)',peak_irradiance_w_cm2:'峰值光强 (W/cm²)',peak_field_v_m:'峰值电场 (V/m)',airy_diameter_um:'艾里斑直径 (μm)',f_number_paraxial:'近轴 F/#',f_number_exact:'精确 F/#',transmittance_pct:'透过率 (%)',od:'光密度 OD',loss_db:'损耗 (dB)',amplitude_ratio:'振幅比 √T',power_mw:'功率 (mW)',power_dbm:'功率 (dBm)',waist_mm:'腰斑半径 w₀ (mm)',m2:'M²',na:'数值孔径 NA'};
function Outputs({body,client}:{body:PhotonicsRequest;client:OpticsClient}){
  const run=useMemo(()=>()=>client.calcPhotonics<Record<string,number>>(body),[client,body]);const response=useCalculation(run);
  if(!response)return <small role="status">计算中…</small>;if(response.error)return <p role="alert">{response.error}</p>;
  return <dl className="as-output">{Object.entries(response.data??{}).map(([k,v])=><div key={k}><dt>{labels[k]??k}</dt><dd>{Number.isFinite(v)?Number(v).toPrecision(6):'—'}</dd></div>)}</dl>
}
function Numeric({name,value,change}:{name:string;value:number;change:(v:number)=>void}){return <label>{name}<input type="number" step="any" value={Number.isFinite(value)?value:''} onChange={e=>change(e.currentTarget.valueAsNumber)}/></label>}
type Spectral=Extract<PhotonicsRequest,{mode:'spectral'}>;type Attenuation=Extract<PhotonicsRequest,{mode:'attenuation'}>;
function Conversion({client,power}:{client:OpticsClient;power?:boolean}){const [body,set]=useState<Attenuation>({mode:'attenuation',input_kind:power?'power_mw':'transmittance_pct',value:power?1:50});const options=power?['power_mw','power_dbm']:['transmittance_pct','od','loss_db'];return <fieldset><legend>{power?'功率':'光学衰减'}</legend><label>输入量<select value={body.input_kind} onChange={e=>set({...body,input_kind:e.target.value as Attenuation['input_kind']})}>{options.map(k=><option key={k} value={k}>{labels[k]}</option>)}</select></label><Numeric name={labels[body.input_kind]} value={body.value} change={value=>set({...body,value})}/><Outputs client={client} body={body}/></fieldset>}
export function PhotonicsTab({client}:{client:OpticsClient}){
  const [s,setS]=useState<Spectral>({mode:'spectral',input_kind:'wavelength_nm',value:532,pulse_shape:'gaussian',bandwidth_nm:1});
  const [g,setG]=useState({mode:'gaussian_link' as const,wavelength_nm:532,waist_mm:.5,power_mw:1,m2:1,na:.1});
  return <div className="as-photonics"><section className="as-panel"><h3>光谱与量子换算</h3><label>输入量<select value={s.input_kind} onChange={e=>setS({...s,input_kind:e.target.value as Spectral['input_kind']})}>{['wavelength_nm','frequency_thz','wavenumber_cm1','energy_ev'].map(k=><option key={k} value={k}>{labels[k]}</option>)}</select></label><Numeric name={labels[s.input_kind]} value={s.value} change={value=>setS({...s,value})}/><Numeric name="带宽 Δλ (nm)" value={s.bandwidth_nm??NaN} change={n=>setS({...s,bandwidth_nm:Number.isFinite(n)?n:undefined})}/><label>脉冲形状<select value={s.pulse_shape} onChange={e=>setS({...s,pulse_shape:e.target.value as Spectral['pulse_shape']})}><option value="gaussian">高斯</option><option value="sech2">sech²</option></select></label><Outputs client={client} body={s}/></section>
  <section className="as-panel"><h3>高斯光束与激光链路</h3>{(['wavelength_nm','waist_mm','power_mw','m2','na'] as const).map(k=><Numeric key={k} name={labels[k]} value={g[k]} change={v=>setG({...g,[k]:v})}/>)}<Outputs client={client} body={g}/></section><section className="as-panel"><h3>透过率 / OD / dB 与功率 dBm</h3><Conversion client={client}/><Conversion client={client} power/></section></div>
}
