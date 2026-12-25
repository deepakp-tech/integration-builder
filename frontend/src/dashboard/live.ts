/** Calendly on the dashboards: a READY job's results, or nothing. A real connection always wins over
 *  a sample run, and `job.sample` says which one this is. */
import { api } from '../api/client';
import { useLoad } from '../api/hooks';
import type { Job, Results } from '../api/types';

export interface CalendlyLive {
  job: Job;
  results: Results;
  members: number | null;
  active: number | null;
  /** Members with no meetings in 30 days; null when it can't be worked out. */
  unused: number | null;
}

export type Calendly =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'none'; jobs: Job[] }
  | { status: 'live'; jobs: Job[]; live: CalendlyLive };

export function fromResults(job: Job, results: Results): CalendlyLive {
  const members = results.people.members;
  const active = results.usage.people;
  const full = results.run_metadata.coverage === 'full';
  return {
    job,
    results,
    members,
    active,
    unused: full && members !== null && active !== null ? Math.max(0, members - active) : null,
  };
}

async function load(): Promise<Exclude<Calendly, { status: 'loading' | 'error' }>> {
  const jobs = await api.listJobs();
  const ready = jobs.filter((j) => j.state === 'READY' && j.app_name.trim().toLowerCase() === 'calendly');
  const job = ready.find((j) => !j.sample) ?? ready[0];
  if (!job) return { status: 'none', jobs };
  return { status: 'live', jobs, live: fromResults(job, await api.getResults(job.id)) };
}

export function useCalendly(): Calendly {
  const { data, error } = useLoad(load, 'calendly');
  return data ?? { status: error ? 'error' : 'loading' };
}
