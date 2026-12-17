import { Info } from 'lucide-react';
import type { ReactNode } from 'react';

import { sampleBanner } from '../copy/dashboard';

/** Every dashboard screen sits under this. It has no way to be closed. */
export function Dashboard({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col gap-7">
      <div role="note" aria-label="Sample data" className="banner bn-info">
        <Info size={20} aria-hidden="true" className="mt-0.5 flex-none" />
        <div className="font-semibold">{sampleBanner}</div>
      </div>
      {children}
    </div>
  );
}
