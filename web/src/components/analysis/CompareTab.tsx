import { useMemo, useState } from 'react';
import type { CapturedCurve, CompareResponse } from '../../api/types';
import type { OpticsClient } from '../../api/client';
import { AnalysisPlot } from './AnalysisPlot';
import { useCalculation } from './useCalculation';
const demo = (id: string, label: string, shift: number): CapturedCurve => ({ id, label, source: '内置示例', xlabel: 'x', ylabel: 'I', capturedAt: '', x: Array.from({ length: 61 }, (_, i) => -3 + i * .1), y: Array.from({ length: 61 }, (_, i) => Math.exp(-Math.pow(-3 + i * .1 - shift, 2))) });
const demoPair = [demo('demo-a', '基准曲线 A', 0), demo('demo-b', '偏移曲线 B', .45)];
const colors = ['#a986f5', '#60c5d5', '#f1bd68', '#e87878'];
export function CompareTab({ client, curves }: {
    client: OpticsClient;
    curves: CapturedCurve[];
}) {
    const all = useMemo(() => curves.length >= 2 ? curves : [...curves, ...demoPair.filter(d => !curves.some(c => c.id === d.id))], [curves]);
    const [ids, setIds] = useState<string[]>(()=>all.slice(0,2).map(c=>c.id));
    const effective = ids.filter(id => all.some(c => c.id === id));
    const selected = (effective.length >= 2 ? effective : all.slice(0, 2).map(c => c.id)).slice(0, 4);
    const chosen = all.filter(c => selected.includes(c.id)).sort((a, b) => selected.indexOf(a.id) - selected.indexOf(b.id));
    const run = useMemo(()=>chosen.length >= 2 ? () => client.compareCurves(chosen.map(({ id, label, x, y }) => ({ id, label, x, y }))) : undefined,[client,all,ids]);
    const response = useCalculation<CompareResponse>(run), result = response?.data;
    return <section className="as-grid"><aside className="as-panel"><h3>选择 2 至 4 条曲线</h3>{all.map(c => <label className="as-check" key={c.id}><input type="checkbox" checked={selected.includes(c.id)} disabled={!selected.includes(c.id) && selected.length >= 4} onChange={e => setIds(e.target.checked ? [...selected, c.id] : selected.filter(id => id !== c.id))}/><span>{c.label}</span>{selected.includes(c.id)&&<b>Curve {String.fromCharCode(65+selected.indexOf(c.id))}</b>}</label>)}</aside><div className="as-panel">{response?.error && <p role="alert">{response.error}</p>}{result && <><AnalysisPlot title="曲线叠加" series={chosen.map((c, i) => ({ label: c.label, color: colors[i], x: c.x, y: c.y }))}/><h3>{result.pair.has_overlap ? 'A/B 差异' : 'X 范围不重叠'}</h3>{result.pair.has_overlap && <AnalysisPlot title="差值 y_A - y_B" zeroLine series={[{ label: '差值', color: '#f1bd68', x: result.pair.x_common, y: result.pair.diff }]}/>}<div className="as-metrics">{[['峰值位移 Δx', result.pair.peak_shift], ['峰值比 y_B/y_A', result.pair.peak_ratio], ['RMS 差异', result.pair.rms_diff], ['最大绝对偏差', result.pair.max_abs_diff], ['Pearson r', result.pair.correlation]].map(([k, v]) => <b key={String(k)}>{k} {typeof v === 'number' ? v.toPrecision(5) : '—'}</b>)}</div><div className="as-table-wrap"><table className="as-table"><thead><tr>{['曲线', 'x_peak', '最大值', '最小值', 'FWHM', '积分面积', '质心'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{result.metrics.map(m => <tr key={m.id}>{[m.label, m.x_peak, m.y_max, m.y_min, m.fwhm, m.area, m.centroid].map((x, i) => <td key={i}>{typeof x === 'number' ? x.toPrecision(5) : x ?? '—'}</td>)}</tr>)}</tbody></table></div></>}{!result && !response?.error && <p>选择 2 至 4 条曲线以比较。</p>}</div></section>;
}
