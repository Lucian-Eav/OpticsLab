import { useId, type ChangeEvent } from 'react';
export interface ParameterOption { label: string; value: string | number }
interface CommonProps { label: string; description?: string; disabled?: boolean }
export interface ContinuousParameterProps extends CommonProps { kind?: 'continuous'; value: number; min: number; max: number; step?: number; unit?: string; onChange: (value: number) => void }
export interface DiscreteParameterProps extends CommonProps { kind: 'discrete'; value: string | number; options: ParameterOption[]; onChange: (value: string) => void }
export type ParameterControlProps = ContinuousParameterProps | DiscreteParameterProps;
export function ParameterControl(props: ParameterControlProps) {
  const id = useId(), tip = props.description ? `${id}-tip` : undefined;
  const updateNumber = (event: ChangeEvent<HTMLInputElement>) => {
    const value = event.currentTarget.valueAsNumber;
    if (props.kind !== 'discrete' && Number.isFinite(value) && event.currentTarget.validity.valid) props.onChange(value);
  };
  return <div className="pl-parameter"><div className="pl-parameter-heading">
    <label htmlFor={id} className="pl-parameter-label" tabIndex={tip ? 0 : undefined}>{props.label}
      {tip && <span id={tip} className="pl-parameter-tip" role="tooltip">{props.description}</span>}
    </label>
    {props.kind === 'discrete' ? <select id={id} aria-describedby={tip} disabled={props.disabled} value={String(props.value)} onChange={e => props.onChange(e.target.value)}>
      {props.options.map(option => <option key={String(option.value)} value={option.value}>{option.label}</option>)}
    </select> : <div className="pl-parameter-number"><input id={id} aria-describedby={tip} disabled={props.disabled} type="number" value={props.value} min={props.min} max={props.max} step={props.step ?? 'any'} onChange={updateNumber}/>{props.unit && <span>{props.unit}</span>}</div>}
  </div>{props.kind !== 'discrete' && <input className="pl-parameter-range" aria-label={`${props.label}滑条`} disabled={props.disabled} type="range" min={props.min} max={props.max} step={props.step ?? 'any'} value={props.value} onChange={updateNumber}/>}</div>;
}
