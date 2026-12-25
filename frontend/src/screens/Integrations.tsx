import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api } from '../api/client';
import { useLoad } from '../api/hooks';
import type { Job, JobState } from '../api/types';
import { AppTile } from '../components/AppTile';
import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { buttonClass } from '../components/Button';
import { DataTable, type Column } from '../components/DataTable';
import { jobPath } from '../components/jobs';
import { SourceBadge } from '../components/SampleRun';
import { StateMessage } from '../components/StateMessage';
import { integrationsPage as copy } from '../copy/dashboard';
import { appName } from './shared';

const TONE: Record<JobState, 'ok' | 'warn' | 'risk' | 'info' | 'idle'> = {
  NEW: 'idle',
  INGESTING: 'info',
  NEEDS_SPEC: 'warn',
  PROFILING: 'info',
  VERIFYING: 'info',
  AWAITING_PLAN_APPROVAL: 'info',
  TESTING: 'info',
  AWAITING_RESULTS_APPROVAL: 'info',
  READY: 'ok',
  FAILED: 'risk',
  PAUSED_AUTH: 'warn',
  PAUSED_PERMISSION: 'warn',
  HELD_FOR_REVIEW: 'warn',
  NEEDS_REVIEW: 'warn',
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Real jobs and connectors from GET /api/jobs only — never imports or renders sample data. */
export default function Integrations() {
  const { data: jobs, error } = useLoad(() => api.listJobs(), 'integrations');
  const loading = !jobs && !error;
  const [sources, setSources] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!jobs || jobs.length === 0) return;
    let live = true;
    Promise.all(
      jobs.map((j) =>
        api
          .getDetail(j.id)
          .then((d) => [j.id, d.source ?? ''] as const, () => [j.id, ''] as const),
      ),
    ).then((entries) => {
      if (live) setSources(Object.fromEntries(entries));
    });
    return () => {
      live = false;
    };
  }, [jobs]);

  const rows = jobs ?? [];

  const columns: Column<Job>[] = [
    {
      key: 'app',
      header: copy.columns.app,
      render: (j) => {
        const name = appName(j);
        return (
          <div className="flex items-center gap-3">
            <AppTile name={name} />
            <div>
              <div className="font-semibold">{name}</div>
              <div className="small mono">{j.id}</div>
            </div>
          </div>
        );
      },
    },
    {
      key: 'status',
      header: copy.columns.status,
      render: (j) => (
        <div className="flex flex-wrap items-center gap-2">
          {j.sample && <SourceBadge sample />}
          <Badge tone={TONE[j.state]}>{j.sample && j.state === 'READY' ? copy.finished : (copy.status[j.state] ?? j.state)}</Badge>
        </div>
      ),
    },
    {
      key: 'source',
      header: copy.columns.source,
      render: (j) => (sources[j.id] === 'engineer-corrected' ? copy.sourceEngineer : copy.sourceAi),
    },
    {
      key: 'lastRun',
      header: copy.columns.lastRun,
      render: (j) => <span className="small">{formatDate(j.updated_at)}</span>,
    },
    {
      key: 'actions',
      header: copy.columns.actions,
      render: (j) => {
        const id = encodeURIComponent(j.id);
        const hasResults = j.state === 'READY' || j.state === 'AWAITING_RESULTS_APPROVAL';
        return (
          <div className="flex flex-wrap items-center gap-4 text-sm font-medium">
            <Link to={hasResults ? `/jobs/${id}/results` : jobPath(j)}>
              {hasResults ? copy.resultsLink : copy.continueLink}
            </Link>
            <Link to={`/jobs/${id}/detail`}>{copy.technicalLink}</Link>
          </div>
        );
      },
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 className="h1">{copy.title}</h1>
          <p className="lede">{copy.lede}</p>
        </div>
        <Link to="/connect" className={buttonClass('primary')}>{copy.connect}</Link>
      </div>

      {error && <Banner tone="risk" title={error.message} />}

      <section aria-label={copy.title} className="panel px-6 pb-4 pt-5">
        <div className="overflow-x-auto">
          <DataTable
            caption={copy.title}
            columns={columns}
            rows={rows}
            rowKey={(j) => j.id}
            loading={loading}
            empty={
              !error ? (
                <StateMessage
                  title={copy.emptyTitle}
                  actions={<Link to="/connect" className={buttonClass('primary', true)}>{copy.connect}</Link>}
                >
                  {copy.emptyBody}
                </StateMessage>
              ) : null
            }
          />
        </div>
      </section>
    </div>
  );
}
