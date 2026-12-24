import { useEffect, useState, type ReactNode } from 'react';

import { api } from '../api/client';
import { DemoContext } from './demo';

/** Asks once whether demo access is on. If that fails it counts as off: the password form shows. */
export function DemoAccess({ children }: { children: ReactNode }) {
  const [demo, setDemo] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    api.sessionOptions().then(
      (o) => live && setDemo(o.demo_access === true),
      () => live && setDemo(false),
    );
    return () => {
      live = false;
    };
  }, []);
  return <DemoContext.Provider value={demo}>{children}</DemoContext.Provider>;
}
