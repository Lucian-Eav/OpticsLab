import { useState, type ReactNode } from 'react';

export interface WorkbenchShellProps {
  toolbar?: ReactNode; sidebar?: ReactNode; viewport: ReactNode; analysis?: ReactNode;
  inspector?: ReactNode; readout?: ReactNode; defaultSidebarOpen?: boolean;
  defaultAnalysisOpen?: boolean; defaultInspectorOpen?: boolean;
}

export function WorkbenchShell(p: WorkbenchShellProps) {
  const [left, setLeft] = useState(p.defaultSidebarOpen ?? true);
  const [bottom, setBottom] = useState(p.defaultAnalysisOpen ?? true);
  const [right, setRight] = useState(p.defaultInspectorOpen ?? true);
  return <div className="pl-workbench">
    <div className="pl-toolbar">{p.toolbar}<div className="pl-workbench-toggles">
      {p.sidebar != null && <button type="button" aria-pressed={left} onClick={() => setLeft(!left)}>左侧栏</button>}
      {p.analysis != null && <button type="button" aria-pressed={bottom} onClick={() => setBottom(!bottom)}>分析区</button>}
      {p.inspector != null && <button type="button" aria-pressed={right} onClick={() => setRight(!right)}>检查器</button>}
    </div></div>
    <div className="pl-workbench-main">
      {p.sidebar != null && <aside className="pl-sidebar" hidden={!left}>{p.sidebar}</aside>}
      <main className="pl-workspace"><section className="pl-viewport">{p.viewport}</section>
        {p.analysis != null && <section className="pl-analysis" hidden={!bottom}>{p.analysis}</section>}
      </main>
      {p.inspector != null && <aside className="pl-inspector" hidden={!right}>{p.inspector}</aside>}
    </div>{p.readout != null && <footer>{p.readout}</footer>}
  </div>;
}
