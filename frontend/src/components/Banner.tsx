import type { ReactNode } from 'react';

interface Props {
  tone: 'ok' | 'warn' | 'risk' | 'info';
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
  icon?: ReactNode;
}

export function Banner({ tone, title, children, actions, icon }: Props) {
  return (
    <div className={`banner bn-${tone}`} role={tone === 'risk' ? 'alert' : 'status'}>
      {icon && <span aria-hidden="true" className="mt-0.5 flex-none">{icon}</span>}
      <div className="flex-1">
        <div className="font-semibold">{title}</div>
        {children && <div className="text-sm">{children}</div>}
        {actions && <div className="mt-2.5 flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}
