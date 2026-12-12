import { useMemo, useState } from 'react';
import type { CapturedCurve, FitModel } from '../../api/types';
import type { OpticsClient } from '../../api/client';
import { AnalysisPlot } from './AnalysisPlot';
import { useCalculation } from './useCalculation';

const demos = [
    ['高斯光斑截面', Array.from({ length: 61 }, (_, i) => -3 + i * .1), (x: number) => Math.exp(-x * x / 1.2)],
    ['F-P 洛伦兹共振峰', Array.from({ length: 61 }, (_, i) => -3 + i * .1), (x: number) => 1 / (1 + x * x)],
    ['光腔指数衰减', Array.from({ length: 61 }, (_, i) => i * .1), (x: number) => Math.exp(-x / 2)],
    ['双缝干涉条纹', Array.from({ length: 81 }, (_, i) => i * .1), (x: number) => .5 + .45 * Math.cos(2 * Math.PI * x / 2)]
] as const;

function parse(text: string) {
    return text.split(/\r?\n/).map(line => line.trim().split(/[\s,;\t]+/).map(Number))
        .filter(row => row.length >= 2 && row.slice(0, 2).every(Number.isFinite));
}

export function CurveFitTab({ client, curves, onRemove, onCapture }: {
    client: OpticsClient;
    curves: CapturedCurve[];
    onRemove: (id: string) => void;
    onCapture: (curve: Omit<CapturedCurve, 'id' | 'capturedAt'>) => void;
}) {
    const [selected, setSelected] = useState(curves[0]?.id ?? 'demo-0');
    const [model, setModel] = useState<FitModel>('gaussian');
    const [paste, setPaste] = useState('');
    const [revision, retry] = useState(0);
    const sources = useMemo(() => [...curves, ...demos.map((demo, i) => ({
        id: `demo-${i}`, label: demo[0], source: '内置示例', xlabel: 'x', ylabel: 'I',
        x: [...demo[1]], y: demo[1].map(demo[2])
    }))], [curves]);
    const parsed = useMemo(() => parse(paste), [paste]);
    const imported = useMemo<CapturedCurve>(() => ({
        id: 'paste', label: '导入数据', source: 'CSV', xlabel: 'x', ylabel: 'y', capturedAt: '',
        x: parsed.map(row => row[0]), y: parsed.map(row => row[1])
    }), [parsed]);
    const curve = selected === 'paste' ? imported : sources.find(item => item.id === selected) ?? sources[0];
    const run = useMemo(() => curve?.x.length >= 5
        ? () => client.fitCurve({ x: curve.x, y: curve.y, model })
        : undefined, [client, curve, model, revision]);
    const result = useCalculation(run, 160);

    function download(name: string, text: string, type = 'application/json') {
        const url = URL.createObjectURL(new Blob([text], { type }));
        const link = document.createElement('a');
        link.href = url;
        link.download = name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    function setImported(text: string) {
        setPaste(text);
        setSelected('paste');
        retry(value => value + 1);
    }

const demoModels: Record<string, FitModel> = { 'demo-0': 'gaussian', 'demo-1': 'lorentzian', 'demo-2': 'exp_decay', 'demo-3': 'sine' };
    function pickSource(id: string) {
        setSelected(id);
        if (demoModels[id]) setModel(demoModels[id]);
        retry(v => v + 1);
    }

    return <section className="as-grid">
        <aside className="as-panel">
            <h3>数据源</h3>
            <select aria-label="数据源" value={curve.id} onChange={e => pickSource(e.target.value)}>
                {paste && <option value="paste">导入数据</option>}
                {sources.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
            <div className="as-curve-list">{curves.map(item => <div key={item.id}>
                <button onClick={() => { setSelected(item.id); retry(v => v + 1); }}>{item.label}</button>
                <button aria-label={`删除 ${item.label}`} onClick={() => onRemove(item.id)}>×</button>
            </div>)}</div>
            <label>导入或粘贴两列数据
                <textarea value={paste} onChange={e => setImported(e.target.value)} rows={6}/>
            </label>
            <input aria-label="导入 CSV 或 TXT 文件" type="file" accept=".csv,.txt" onChange={async e => {
                const file = e.target.files?.[0];
                if (file) setImported(await file.text());
            }}/>
            <button disabled={parsed.length < 5} onClick={() => onCapture({ label: '导入数据', source: 'CSV', xlabel: 'x', ylabel: 'y', x: imported.x, y: imported.y })}>保存至曲线库</button>
            <label>拟合模型<select value={model} onChange={e => { setModel(e.target.value as FitModel); retry(v => v + 1); }}>
                {([['linear', '线性回归'], ['gaussian', '高斯分布'], ['lorentzian', '洛伦兹线型'], ['voigt', 'Voigt 卷积'], ['exp_decay', '指数衰减'], ['sine', '余弦/干涉条纹']] as [FitModel, string][]).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select></label>
            <button className="primary-control" disabled={!run} onClick={() => retry(v => v + 1)}>执行非线性拟合</button>
            {result?.error && <p role="alert">{result.error}</p>}
        </aside>
        <div className="as-panel">{result?.data && <>
            <div className="as-metrics"><b>R² {result.data.r2.toPrecision(5)}</b><b>RMSE {result.data.rmse.toPrecision(5)}</b><b>N {result.data.x.length}</b></div>
            <p className="as-formula">{result.data.formula}</p>
            <AnalysisPlot title="曲线与拟合" xlabel={curve?.xlabel} ylabel={curve?.ylabel} series={[
                { label: '数据', color: '#71c7d4', x: curve?.x ?? [], y: curve?.y ?? [], mode: 'scatter' },
                { label: '拟合', color: '#a986f5', x: result.data.x, y: result.data.y_fit }
            ]}/>
            <AnalysisPlot title="残差" zeroLine series={[{ label: 'y - y_fit', color: '#f1bd68', x: result.data.x, y: result.data.residuals }]}/>
            <div className="as-table-wrap"><table className="as-table"><thead><tr><th>参数</th><th>拟合值</th><th>±1σ 标准误差</th><th>单位</th></tr></thead><tbody>
                {result.data.params.map(p => <tr key={p.key}><td>{p.label}</td><td>{p.value.toPrecision(6)}</td><td>{p.stderr?.toPrecision(4) ?? '—'}</td><td>{p.unit}</td></tr>)}
            </tbody></table></div>
            <dl className="as-output">{result.data.derived.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
            <h4>导出</h4>
            <button onClick={() => download('fit-report.json', JSON.stringify(result.data, null, 2))}>导出拟合报告 JSON</button>
            <button onClick={() => download('fit-data.csv', ['x,y,y_fit,residual', ...result.data!.x.map((x, i) => `${x},${result.data!.y_fit[i] + result.data!.residuals[i]},${result.data!.y_fit[i]},${result.data!.residuals[i]}`)].join('\n'), 'text/csv')}>导出拟合数据 CSV</button>
        </>}{!result?.data && <p>{result?.error ?? '选择曲线并执行拟合。'}</p>}</div>
    </section>;
}
