import type { Job } from '../api/types';

const ATTENTION = ['HELD_FOR_REVIEW', 'PAUSED_AUTH', 'PAUSED_PERMISSION'];

export const attentionCount = (jobs: Job[]) => jobs.filter((j) => ATTENTION.includes(j.state)).length;

/** Where a job is worked on, given its state. */
export function jobPath(job: Pick<Job, 'id' | 'state'>): string {
  const id = encodeURIComponent(job.id);
  switch (job.state) {
    case 'NEW':
    case 'INGESTING':
    case 'PROFILING':
    case 'VERIFYING':
      return `/connect?job=${id}`;
    case 'AWAITING_PLAN_APPROVAL':
      return `/jobs/${id}/plan`;
    case 'AWAITING_RESULTS_APPROVAL':
    case 'READY':
      return `/jobs/${id}/results`;
    default:
      return `/jobs/${id}/progress`;
  }
}
