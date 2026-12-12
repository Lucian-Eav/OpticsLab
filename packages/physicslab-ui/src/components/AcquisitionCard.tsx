import type { ReactNode } from 'react';
export interface AcquisitionCardProps { title: string; status?: string; detail?: ReactNode; tone?: 'info' | 'success' | 'warning' | 'error' }
export function AcquisitionCard({ title, status, detail, tone = 'info' }: AcquisitionCardProps) {
  if (!status && detail == null) return null;
  return <section className={`pl-acquisition pl-acquisition-${tone}`} aria-live="polite"><div className="pl-acquisition-title">{title}</div>{status && <div className="pl-acquisition-status">{status}</div>}{detail != null && <div className="pl-acquisition-detail">{detail}</div>}</section>;
}
