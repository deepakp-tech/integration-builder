import { Link, useLocation } from 'react-router-dom';

import type { Job } from '../api/types';
import { nav } from '../copy/common';
import { palette } from '../copy/dashboard';
import { attentionCount, jobPath } from './jobs';

/** `job` is the newest job, if any. The reference's user block is left out: there is no sign-in,
 *  and a made-up person must not appear next to real data. */
interface Props {
  jobs: Job[];
  /** Attention items that aren't jobs (the dashboards' sample apps). */
  extraAttention?: number;
  onSearch?: () => void;
}

export function Sidebar({ jobs, extraAttention = 0, onSearch }: Props) {
  const { pathname } = useLocation();
  const job = jobs[0];
  const attention = attentionCount(jobs) + extraAttention;
  const onJob = pathname.startsWith('/jobs/');
  const items = [
    { to: '/', label: nav.overview, on: pathname === '/', count: attention },
    { to: '/people', label: nav.people, on: pathname.startsWith('/people') },
    { to: '/connect', label: nav.connect, on: pathname === '/connect' },
    ...(job ? [{ to: jobPath(job), label: nav.current(job.app_name.replace(/^./, (c) => c.toUpperCase())), on: onJob }] : []),
  ];
  return (
    <nav aria-label={nav.label} className="flex w-sidebar flex-col gap-6 bg-night px-3.5 py-5 text-night-text">
      <Link to="/" className="sidebar-link flex items-center gap-2.5 rounded-md px-2 py-1 text-base font-bold text-paper no-underline hover:text-paper">
        <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true" fill="none" className="text-harbor-soft">
          <rect x="1" y="1" width="24" height="24" rx="6" stroke="currentColor" strokeWidth="2" />
          <circle cx="8" cy="13" r="2.5" fill="currentColor" />
          <circle cx="18" cy="13" r="2.5" fill="currentColor" />
          <path d="M10.5 13h5" stroke="currentColor" strokeWidth="2" />
        </svg>
        {nav.product}
      </Link>
      {onSearch && (
        <button type="button" onClick={onSearch} className="sidebar-link flex h-9 items-center justify-between rounded-md bg-night-2 px-2.5 text-sm text-night-text hover:text-paper">
          {palette.open} <span className="mono">{palette.shortcut}</span>
        </button>
      )}
      <ul className="flex flex-col gap-0.5">
        {items.map((it) => (
          <li key={it.label}>
            <Link
              to={it.to}
              aria-current={it.on ? 'page' : undefined}
              className={`sidebar-link flex h-10 items-center gap-3 rounded-md px-2.5 text-sm no-underline hover:text-paper ${
                it.on ? 'bg-night-2 font-semibold text-paper' : 'font-medium text-night-text'
              }`}
            >
              <span aria-hidden="true" className={`h-0.5 w-4 rounded-full ${it.on ? 'bg-harbor-soft' : ''}`} />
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
    </nav>
  );
}
