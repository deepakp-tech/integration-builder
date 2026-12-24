import { motion, useReducedMotion } from 'framer-motion';
import { CalendarClock, ChartColumn, LayoutDashboard, Menu, PiggyBank, Plug, Plus, Settings2, Users, X } from 'lucide-react';
import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';

import { api } from '../api/client';
import type { Job } from '../api/types';
import { useAccount } from '../auth/account';
import { useDemo } from '../auth/demo';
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
  /** An employee has one page: nothing about jobs or other people. */
  employee?: boolean;
  /** Attention items that aren't jobs (the dashboards' sample apps). */
  extraAttention?: number;
  onSearch?: () => void;
}

export function Sidebar({ jobs, employee = false, extraAttention = 0, onSearch }: Props) {
  const { pathname } = useLocation();
  const still = useReducedMotion();
  const account = useAccount();
  const demo = useDemo();
  const [open, setOpen] = useState(false);
  const job = jobs[0];
  const attention = attentionCount(jobs) + extraAttention;
  const onJob = pathname.startsWith('/jobs/');
  const mine = [{ to: '/', label: nav.myUsage, icon: ChartColumn, on: true, count: 0 }];
  const items = employee ? mine : [
    { to: '/', label: nav.dashboard, icon: LayoutDashboard, on: pathname === '/', count: attention },
    { to: '/savings', label: nav.savings, icon: PiggyBank, on: pathname === '/savings' },
    { to: '/renewals', label: nav.renewals, icon: CalendarClock, on: pathname === '/renewals' },
    { to: '/people', label: nav.people, icon: Users, on: pathname.startsWith('/people') },
    { to: '/integrations', label: nav.integrations, icon: Plug, on: pathname === '/integrations' },
    { to: '/connect', label: nav.connect, icon: Plus, on: pathname === '/connect' },
    ...(job ? [{ to: jobPath(job), label: nav.current(job.app_name.replace(/^./, (c) => c.toUpperCase())), icon: Settings2, on: onJob }] : []),
  ];
  return (
    <nav aria-label={nav.label} className="sidebar flex flex-col bg-night bg-brand-night px-4 text-night-text">
      <div className="flex items-center justify-between">
        <Link to="/" className="sidebar-link flex items-center gap-2.5 rounded-md px-2 py-1 text-base font-bold text-paper no-underline hover:text-paper">
          <Logo />
          {nav.product}
        </Link>
        <button type="button" aria-expanded={open} aria-controls="sidebar-body" aria-label={open ? nav.closeMenu : nav.openMenu} onClick={() => setOpen(!open)} className="sidebar-toggle sidebar-link h-11 w-11 items-center justify-center rounded-md text-paper">
          {open ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
        </button>
      </div>
      <div id="sidebar-body" className={`sidebar-body flex-col gap-6 ${open ? 'is-open' : ''}`}>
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
                onClick={() => setOpen(false)}
                aria-current={it.on ? 'page' : undefined}
                className={`sidebar-link relative flex h-10 items-center gap-3 rounded-md px-2.5 text-sm no-underline transition-colors hover:text-paper ${
                  it.on ? 'bg-night-2 font-semibold text-paper' : 'font-medium text-night-text'
                }`}
              >
                {it.on && (
                  <motion.span
                    aria-hidden="true"
                    layoutId={still ? undefined : 'sidebar-indicator'}
                    transition={{ duration: 0.2, ease: [0.2, 0.7, 0.2, 1] }}
                    className="absolute inset-y-2 left-0 w-1 rounded-full bg-accent"
                  />
                )}
                <it.icon size={18} aria-hidden="true" className="flex-none" />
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
              {demo ? accountCopy.switchAccount : accountCopy.signOut}
            </button>
          </section>
        )}
      </div>
    </nav>
  );
}
