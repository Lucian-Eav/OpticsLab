import { useMemo } from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';
export interface KaTeXFormulaProps { formula: string; displayMode?: boolean; className?: string; throwOnError?: boolean }
export function KaTeXFormula({ formula, displayMode = false, className, throwOnError = false }: KaTeXFormulaProps) {
  const html = useMemo(() => { try { return katex.renderToString(formula, { displayMode, throwOnError, strict: 'ignore', output: 'htmlAndMathml' }); } catch { return null; } }, [formula, displayMode, throwOnError]);
  return <span className={className} role="img" aria-label={formula} style={displayMode ? { display: 'block', textAlign: 'center', overflowX: 'auto' } : undefined}>{html ? <span dangerouslySetInnerHTML={{ __html: html }} /> : <code>{formula}</code>}</span>;
}
