import { useCallback, useEffect, useState, type ReactNode } from 'react';

import { api, ApiError, onSignedOut } from '../api/client';
import type { Account } from '../api/types';
import { errors } from '../copy/common';
import { setWorkspace } from '../sample/workspace';
import { AccountContext } from './account';
import { DemoContext, recallDemo, rememberDemo } from './demo';
import { SignIn } from './SignIn';

type State = { status: 'checking' } | { status: 'out'; notice: string | null } | { status: 'in'; account: Account };

/** Shows the app only to a signed-in person. The server enforces this on every request; the gate
 *  just decides which screen to draw. */
export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ status: 'checking' });
  const [demo, setDemo] = useState(false);
  const enter = useCallback((account: Account) => {
    setWorkspace(account.tenant_id);
    if (account.demo_access !== undefined) setDemo(account.demo_access);
    setState({ status: 'in', account });
  }, []);
  useEffect(() => {
    let live = true;
    api.session().then(
      (account) => {
        if (!live) return;
        setDemo(recallDemo());
        enter(account);
      },
      (e) => {
        if (!live) return;
        const signedOut = e instanceof ApiError && e.status === 401;
        if (signedOut) {
          const on = e.details.demo_access === true;
          rememberDemo(on);
          setDemo(on);
        }
        setState({ status: 'out', notice: e instanceof ApiError && !signedOut ? errors.network : null });
      },
    );
    return () => {
      live = false;
    };
  }, [enter]);
  // A session that ends mid-use: load afresh, so nothing of the last customer stays in memory.
  useEffect(() => onSignedOut(() => window.location.reload()), []);
  if (state.status === 'checking') return null;
  if (state.status === 'out') return <SignIn demo={demo} notice={state.notice} onSignedIn={enter} />;
  return (
    <DemoContext.Provider value={demo}>
      <AccountContext.Provider value={state.account}>{children}</AccountContext.Provider>
    </DemoContext.Provider>
  );
}
