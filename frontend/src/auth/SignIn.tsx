import { useState, type FormEvent } from 'react';

import { api, ApiError } from '../api/client';
import type { Account } from '../api/types';
import { Banner } from '../components/Banner';
import { Button } from '../components/Button';
import { Field } from '../components/Field';
import { Logo } from '../components/Logo';
import { signIn as copy } from '../copy/auth';
import { errors, nav } from '../copy/common';

interface Props {
  /** Offer the demo accounts as well as the password form. */
  demo: boolean;
  notice: string | null;
  onSignedIn: (account: Account) => void;
}

export function SignIn({ demo, notice, onSignedIn }: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const enterDemo = async (account: string) => {
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      onSignedIn(await api.demoSignIn(account));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : errors.unknown);
      setBusy(false);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    setError(null);
    if (busy || !email.trim() || !password) return;
    setBusy(true);
    try {
      onSignedIn(await api.signIn(email.trim(), password));
    } catch (err) {
      setPassword('');
      setTried(false);
      setError(err instanceof ApiError ? err.message : errors.unknown);
      setBusy(false);
    }
  };

  return (
    <div className="shell min-h-screen">
      <section aria-label={nav.product} className="signin-aside flex flex-col gap-10 px-10 py-10 text-night-text">
        <p className="flex items-center gap-2.5 text-base font-bold text-paper"><Logo /> {nav.product}</p>
        <div className="my-auto flex flex-col gap-6">
          <p className="text-2xl font-bold text-paper">{copy.promise}</p>
          <ul className="flex flex-col gap-4">
            {copy.points.map((p) => (
              <li key={p.title}>
                <p className="font-semibold text-paper">{p.title}</p>
                <p className="text-sm">{p.body}</p>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm">{copy.prototype}</p>
      </section>
      <main className="main flex items-center justify-center">
        <div className="signin-form flex flex-col gap-5">
          <div>
            <h1 className="h1">{copy.title}</h1>
            <p className="mt-2 text-ink-2">{copy.lede}</p>
          </div>
          {(error ?? notice) && <Banner tone="risk" title={error ?? notice ?? ''} />}
          {demo && (
            <>
              <div className="flex flex-col gap-3">
                {copy.demoAccounts.map((a) => (
                  <Button key={a.account} variant="secondary" disabled={busy} onClick={() => void enterDemo(a.account)}>{a.label}</Button>
                ))}
                <p className="small">{copy.demoNote}</p>
              </div>
              <p className="border-t border-line pt-5 text-sm font-semibold">{copy.demoOr}</p>
            </>
          )}
          <form onSubmit={submit} noValidate className="flex flex-col gap-5">
            <Field
              label={copy.email} type="email" name="email" autoComplete="username" autoFocus={!demo} value={email}
              onChange={(e) => setEmail(e.target.value)} error={tried && !email.trim() ? copy.emptyEmail : null}
            />
            <Field
              label={copy.password} type="password" name="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} error={tried && !password ? copy.emptyPassword : null}
            />
            <Button type="submit" busy={busy}>{busy ? copy.busy : copy.submit}</Button>
          </form>
          {demo && (
            <div className="text-center">
              <Button variant="quiet" small disabled={busy} onClick={() => void enterDemo(copy.demoOther.account)}>{copy.demoOther.label}</Button>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
