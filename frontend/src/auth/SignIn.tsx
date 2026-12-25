import { useState, type FormEvent } from 'react';

import { api, ApiError } from '../api/client';
import type { Account } from '../api/types';
import { Banner } from '../components/Banner';
import { Button } from '../components/Button';
import { Field } from '../components/Field';
import { Logo } from '../components/Logo';
import { signIn as copy } from '../copy/auth';
import { errors, nav } from '../copy/common';
import { SavedAccounts } from './SavedAccounts';

const FORM = 'form';

interface Props {
  /** Offer the saved demo accounts as well as the password form. */
  demo: boolean;
  notice: string | null;
  onSignedIn: (account: Account) => void;
}

export function SignIn({ demo, notice, onSignedIn }: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  /** What is signing in now: the form, or one demo account. */
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const enterDemo = async (account: string) => {
    if (busy) return;
    setError(null);
    setBusy(account);
    try {
      onSignedIn(await api.demoSignIn(account));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : errors.unknown);
      setBusy(null);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    setError(null);
    if (busy || !email.trim() || !password) return;
    setBusy(FORM);
    try {
      onSignedIn(await api.signIn(email.trim(), password));
    } catch (err) {
      setPassword('');
      setTried(false);
      setError(err instanceof ApiError ? err.message : errors.unknown);
      setBusy(null);
    }
  };

  return (
    <div className="signin shell min-h-screen">
      <section aria-label={nav.product} className="signin-aside flex flex-col gap-10 px-10 py-10 text-night-text">
        <p className="flex items-center gap-2.5 text-base font-bold text-paper"><Logo /> {nav.product}</p>
        <div className="signin-more my-auto flex flex-col gap-6">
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
        <p className="signin-more text-sm">{copy.prototype}</p>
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
              <SavedAccounts picked={busy} disabled={busy !== null} onPick={(a) => void enterDemo(a)} />
              <p className="small flex items-center gap-3">
                <span aria-hidden="true" className="h-px flex-1 bg-line" />
                {copy.orEmail}
                <span aria-hidden="true" className="h-px flex-1 bg-line" />
              </p>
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
            <Button type="submit" busy={busy === FORM} disabled={busy !== null}>{busy === FORM ? copy.busy : copy.submit}</Button>
          </form>
          {demo && (
            <div className="flex flex-col items-center gap-2 text-center">
              <Button variant="quiet" small busy={busy === copy.demoOther.account} disabled={busy !== null} onClick={() => void enterDemo(copy.demoOther.account)}>
                {busy === copy.demoOther.account ? copy.busy : copy.demoOther.label}
              </Button>
              <p className="small">{copy.demoNote}</p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
