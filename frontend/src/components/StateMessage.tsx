import type { ReactNode } from 'react';

interface Props {
  title: string;
  children?: ReactNode;
  actions?: ReactNode;
}

/** Empty states: what happened, and what to do next. */
export function StateMessage({ title, children, actions }: Props) {
  return (
    <div className="rounded-md border border-dashed border-line p-6 text-center">
      <div className="font-semibold">{title}</div>
      {children && <p className="small mt-1">{children}</p>}
      {actions && <div className="mt-3 flex flex-wrap justify-center gap-2.5">{actions}</div>}
    </div>
  );
}
