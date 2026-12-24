import { motion, useReducedMotion } from 'framer-motion';
import { Link, useLocation } from 'react-router-dom';

import { api } from '../api/client';
import type { Job } from '../api/types';
import { useAccount } from '../auth/account';
import { account as accountCopy } from '../copy/auth';
import { nav } from '../copy/common';
import { palette } from '../copy/dashboard';
import { attentionCount, jobPath } from './jobs';
import { Logo } from './Logo';

/** Reloads even if the call fails, so nothing of this customer stays in memory. */
const signOut = () => {
  sessionStorage.clear();
  void api.signOut().catch(() => undefined).finally(() => window.location.assign('/'));
};

/** `job` is the newest job, if any. The user block shows the signed-in account. */
interface Props {
  jobs: Job[];
  /** Attention items that aren't jobs (the dashboards' sample apps). */
  extraAttention?: number;
  onSearch?: () => void;
}

export function Sidebar({ jobs, extraAttention = 0, onSearch }: Props) {
  const { pathname } = useLocation();
  const still = useReducedMotion();
  const account = useAccount();
  const job = jobs[0];
  const attention = attentionCount(jobs) + extraAttention;
  const onJob = pathname.startsWith('/jobs/');
  const items = [
    { to: '/', label: nav.dashboard, on: pathname === '/', count: attention },
    { to: '/savings', label: nav.savings, on: pathname === '/savings' },
    { to: '/renewals', label: nav.renewals, on: pathname === '/renewals' },
    { to: '/people', label: nav.people, on: pathname.startsWith('/people') },
    { to: '/integrations', label: nav.integrations, on: pathname === '/integrations' },
    { to: '/connect', label: nav.connect, on: pathname === '/connect' },
    ...(job ? [{ to: jobPath(job), label: nav.current(job.app_name.replace(/^./, (c) => c.toUpperCase())), on: onJob }] : []),
  ];
  return (
    <nav aria-label={nav.label} className="sidebar flex w-sidebar flex-col gap-6 bg-night px-3.5 py-5 text-night-text">
      <Link to="/" className="sidebar-link flex items-center gap-2.5 rounded-md px-2 py-1 text-base font-bold text-paper no-underline hover:text-paper">
        <Logo />
        {nav.product}
      </Link>
      {onSearch && (
        <button type="button" onClick={onSearch} className="sidebar-link flex h-9 items-center justify-between rounded-md bg-night-2 px-2.5 text-sm text-night-text transition-colors hover:text-paper">
          {palette.open} <span className="mono">{palette.shortcut}</span>
        </button>
      )}
      <ul className="flex flex-col gap-0.5">
        {items.map((it) => (
          <li key={it.label}>
            <Link
              to={it.to}
              aria-current={it.on ? 'page' : undefined}
              className={`sidebar-link relative flex h-10 items-center gap-3 rounded-md px-2.5 text-sm no-underline transition-colors hover:text-paper ${
                it.on ? 'bg-night-2 font-semibold text-paper' : 'font-medium text-night-text'
              }`}
            >
              {it.on ? (
                <motion.span
                  aria-hidden="true"
                  layoutId={still ? undefined : 'sidebar-indicator'}
                  transition={{ duration: 0.2, ease: [0.2, 0.7, 0.2, 1] }}
                  className="h-0.5 w-4 rounded-full bg-harbor-soft"
                />
              ) : (
                <span aria-hidden="true" className="h-0.5 w-4 rounded-full" />
              )}
              {it.label}
              {!!it.count && (
                <span className="num ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-ochre px-1.5 text-xs font-bold text-paper">
                  <span aria-hidden="true">{it.count}</span>
                  <span className="sr-only">{nav.attention(it.count)}</span>
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      {account && (
        <section aria-label={accountCopy.label} className="mt-auto flex flex-col gap-2 border-t border-ink-2 px-2 pt-4 text-sm">
          <div>
            <div className="font-semibold text-paper">{account.name}</div>
            <div>{account.tenant_name} · {account.title}</div>
          </div>
          <button type="button" onClick={signOut} className="sidebar-link self-start rounded-md py-1 text-sm font-semibold text-harbor-soft transition-colors hover:text-paper">
            {accountCopy.signOut}
          </button>
        </section>
      )}
    </nav>
  );
}
