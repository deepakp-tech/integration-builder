import type { ReactNode } from 'react';

export type Tone = 'ok' | 'warn' | 'risk' | 'info' | 'idle';

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`badge b-${tone}`}>{children}</span>;
}
