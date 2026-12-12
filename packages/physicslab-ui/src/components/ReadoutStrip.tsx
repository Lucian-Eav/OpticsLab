import { useState } from 'react';
export interface ReadoutItem { id: string; label: string; value: string | number; unit?: string }
export interface ReadoutStripProps { items: ReadoutItem[]; allLabel?: string }
export function ReadoutStrip({ items, allLabel = '全部读数' }: ReadoutStripProps) {
  const [open, setOpen] = useState(false);
  return <div className="pl-readouts"><div className="pl-readouts-primary">{items.slice(0, 3).map(item => <div className="pl-readout" key={item.id}><span>{item.label}</span><strong>{item.value}<small>{item.unit && ` ${item.unit}`}</small></strong></div>)}</div><button className="pl-readouts-toggle" type="button" aria-expanded={open} onClick={() => setOpen(value => !value)}>{allLabel}</button>{open && <div className="pl-readouts-popover pl-fade-in" role="dialog" aria-label="全部读数">{items.map(item => <div className="pl-readout-row" key={item.id}><span>{item.label}</span><strong>{item.value}{item.unit && ` ${item.unit}`}</strong></div>)}</div>}</div>;
}
