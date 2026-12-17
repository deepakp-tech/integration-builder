import type { ReactNode } from 'react';

interface Props {
  tone: 'ok' | 'warn' | 'risk' | 'info';
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}

export function Banner({ tone, title, children, actions }: Props) {
  return (
    <div className={`banner bn-${tone}`} role={tone === 'risk' ? 'alert' : 'status'}>
      <div className="flex-1">
        <div className="font-semibold">{title}</div>
        {children && <div className="text-sm">{children}</div>}
        {actions && <div className="mt-2.5 flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}
