import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Job, JobStep } from '../api/types';
import { App } from '../App';

type Step = [name: string, status?: JobStep['status']];
const job = (steps: Step[], patch: Partial<Job> = {}): Job => ({
  id: 'job_1', app_name: 'Calendly', sample: false, docs_url: null, state: 'AWAITING_PLAN_APPROVAL', message: 'm', next_step: 'n',
  token_status: 'connected', steps: steps.map(([name, status = 'done'], seq) => ({ seq, name, label: null, status })),
  usage: null, reads: [], faults: null, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z', ...patch,
});
const plan = {
  content_hash: 'sha256:abc', notice: null, summary: '', limits: [], code_url: '',
  capabilities: { has_last_active: false, usage_is_proxy: true, coverage: 'full' },
  entities: [{ name: 'members', label: 'Members', reads: 'People in your Calendly account', technical: { method: 'GET', path: '/x' } }],
};

function serve(jobs: Job[], notice: string | null = null) {
  const routes: Record<string, unknown> = { '/api/jobs': { jobs }, '/api/jobs/job_1': jobs[0], '/api/jobs/job_1/plan': { ...plan, notice } };
  vi.stubGlobal('fetch', vi.fn(async (url: string) =>
    new Response(JSON.stringify(routes[url] ?? { error: { code: 'not_found', message: 'Missing.' } }), { status: url in routes ? 200 : 404 })));
}
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

beforeEach(() => {
  localStorage.setItem('tour-done', '1');
  sessionStorage.clear();
});

describe('who wrote the plan', () => {
  const LINE = "Written by AI from Calendly's API documentation, then checked against it.";

  it.each<[string, Step[]]>([
    ['at the first try', [['ingest'], ['connection_test'], ['profiling'], ['verifying'], ['rendering']]],
    ['after a repair', [['ingest'], ['profiling'], ['verifying', 'failed'], ['repairing'], ['verifying'], ['rendering']]],
  ])('says so when the AI wrote it %s', async (_, steps) => {
    serve([job(steps)]);
    open('/jobs/job_1/plan');
    expect(await screen.findByText(LINE)).toBeInTheDocument();
  });

  it.each<[string, Step[], string]>([
    ['a backup plan, when the AI step failed', [['ingest'], ['profiling', 'failed'], ['backup']], 'Backup plan'],
    ['a backup plan, when the AI plan failed its check', [['ingest'], ['profiling'], ['verifying', 'failed'], ['repairing'], ['verifying', 'failed'], ['backup']], 'Backup plan'],
    ['a reused plan', [['ingest'], ['reusing']], 'Using the approved Calendly connector'],
  ])('never says so for %s', async (_, steps, notice) => {
    serve([job(steps)], notice);
    open('/jobs/job_1/plan');
    expect(await screen.findByText(notice)).toBeInTheDocument();
    expect(screen.getByText('People in your Calendly account')).toBeInTheDocument();
    expect(screen.queryByText(/Written by AI/)).toBeNull();
  });
});

it('a finished sample run says Finished in Integrations, and a real connection still says Live', async () => {
  const ready = { state: 'READY' } as const;
  serve([job([], { ...ready, id: 'job_s', sample: true }), job([], { ...ready, id: 'job_r' }), job([], { id: 'job_t', sample: true, state: 'TESTING' })]);
  open('/integrations');
  const row = async (id: string) => within((await screen.findByText(id)).closest('tr')!);
  expect((await row('job_s')).getByText('Sample run')).toBeInTheDocument();
  expect((await row('job_s')).getByText('Finished')).toBeInTheDocument();
  expect((await row('job_s')).queryByText('Live')).toBeNull();
  expect((await row('job_r')).getByText('Live')).toBeInTheDocument();
  expect((await row('job_r')).queryByText('Finished')).toBeNull();
  expect((await row('job_t')).queryByText('Finished')).toBeNull();
  expect(screen.getByText('Connections built and tested with your apps, including sample runs.')).toBeInTheDocument();
});
