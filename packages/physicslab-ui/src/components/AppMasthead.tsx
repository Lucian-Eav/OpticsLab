import type { ReactNode } from 'react';

export interface MastheadNavItem { id: string; label: string; href?: string }
export interface AppMastheadProps {
  logo: ReactNode;
  items: MastheadNavItem[];
  activeId?: string;
  onNavigate?: (id: string) => void;
  actions?: ReactNode;
}

export function AppMasthead({ logo, items, activeId, onNavigate, actions }: AppMastheadProps) {
  return <header className="pl-masthead"><div className="pl-masthead-logo">{logo}</div><nav className="pl-masthead-nav" aria-label="主导航">
    {items.map(item => <button key={item.id} type="button" className={`pl-masthead-link${activeId === item.id ? ' is-active' : ''}`} aria-current={activeId === item.id ? 'page' : undefined} onClick={() => onNavigate?.(item.id)}>{item.label}</button>)}
  </nav><div className="pl-masthead-actions">{actions}</div></header>;
}
