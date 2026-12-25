import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Job, Results } from '../api/types';
import { App } from '../App';
import { AuthGate } from '../auth/AuthGate';
import { sampleRun } from '../copy/sample';

const priya = { name: 'Priya Sharma', email: 'priya@northwind.example', title: 'IT admin', tenant_id: 'northwind', tenant_name: 'Northwind', role: 'admin', person_id: null, demo_access: true };
const TESTED = { seq: 2, name: 'connection_test', label: 'Checking', status: 'done' as const };
const job = (patch: Partial<Job> = {}): Job => ({
  id: 'job_s', app_name: 'Calendly', sample: true, docs_url: null, state: 'READY', message: 'Your Calendly sample run is finished.',
  next_step: 'n', token_status: 'connected', steps: [], usage: null, reads: [], faults: null,
  created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z', ...patch,
});
const results = (members: number, active: number): Results => ({
  content_hash: 'sha256:abc',
  run_metadata: { app_id: 'calendly', connector_version: 'v1', token_role: 'admin', coverage: 'full', entity_results: {} },
  counts: {}, people: { members, pending_invitations: 2 },
  usage: { metrics: 1, people: active, total: 1, is_proxy: true, period_start: null, period_end: null },
  preview: [], mappings: [], checks: [], faults: [],
});
const plan = {
  content_hash: 'sha256:abc', notice: null, summary: '', limits: [], code_url: '', entities: [],
  capabilities: { has_last_active: false, usage_is_proxy: true, coverage: 'full' },
};
const detail = (j: Job) => ({
  job: j, hold: null, source: null, steps: [], requests: [], config: null, code: null, content_hash: null, approvals: [],
  model_usage: { input_tokens: 0, output_tokens: 0, cost_usd: 0 },
});

type Routes = Record<string, [number, unknown]>;
function serve(routes: Routes) {
  const sent: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method} ${url.replace('/api', '')}`;
    sent.push(init.body ? `${key} ${String(init.body)}` : key);
    const [status, body] = routes[key] ?? [404, { error: { code: 'not_found', message: 'Missing.' } }];
    return new Response(JSON.stringify(body), { status });
  }));
  return sent;
}
const session = (demo_access: boolean): Routes => ({ 'GET /session': [200, { ...priya, demo_access }], 'GET /jobs': [200, { jobs: [] }] });
const forJob = (j: Job): Routes => ({
  ...session(true),
  'GET /jobs': [200, { jobs: [j] }],
  [`GET /jobs/${j.id}`]: [200, j],
  [`GET /jobs/${j.id}/plan`]: [200, plan],
  [`GET /jobs/${j.id}/results`]: [200, results(24, 18)],
  [`GET /jobs/${j.id}/detail`]: [200, detail(j)],
});
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><AuthGate><App /></AuthGate></MemoryRouter>);
const NOTE = /This is a shared demo/;
const main = () => screen.getByRole('main');

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem('tour-done', '1');
});

describe('the two choices', () => {
  it('show when demo access is on, and the sample run sends no key', async () => {
    const sent = serve({ ...session(true), 'POST /jobs': [201, job({ state: 'INGESTING' })], 'GET /jobs/job_s': [200, job({ state: 'INGESTING', steps: [TESTED] })] });
    open('/connect');
    const start = await screen.findByRole('button', { name: 'Try a sample run' });
    expect(start).toHaveClass('btn-primary');
    expect(start).toHaveAccessibleDescription(sampleRun.tryBody);
    expect(screen.getByRole('button', { name: 'Connect a real Calendly account' })).toHaveClass('btn-secondary');
    expect(screen.queryByLabelText('Which app?')).toBeNull();
    expect(sent.filter((s) => s.includes('/session'))).toEqual(['GET /session']);
    await userEvent.click(start);
    expect(await screen.findByText(sampleRun.connected)).toBeInTheDocument();
    expect(sent.filter((s) => s.startsWith('POST'))).toEqual(['POST /jobs {"app_name":"Calendly","sample":true}']);
  });

  it('the real one opens the current form', async () => {
    serve(session(true));
    open('/connect');
    await userEvent.click(await screen.findByRole('button', { name: 'Connect a real Calendly account' }));
    expect(screen.getByLabelText('Which app?')).toHaveValue('Calendly');
    expect(screen.queryByRole('button', { name: 'Try a sample run' })).toBeNull();
  });

  it('are hidden when demo access is off, even if this browser saw a demo before', async () => {
    localStorage.setItem('demo-access', '1');
    serve(session(false));
    open('/connect');
    expect(await screen.findByLabelText('Which app?')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Try a sample run' })).toBeNull();
  });
});

describe('the key step of a sample job', () => {
  it('has no key box or shared-demo warning, tests itself, then lets the person continue', async () => {
    const waiting = job({ state: 'AWAITING_PLAN_APPROVAL' });
    const routes: Routes = { ...forJob(waiting), 'POST /jobs/job_s/connection-test': [200, { ok: true, token_role: 'admin', message: 'm', next_step: 'n', technical: null }] };
    const sent = serve(routes);
    open('/connect?job=job_s');
    expect(await screen.findByText('Sample account connected. No key needed.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review the plan' })).toBeDisabled();
    routes['GET /jobs/job_s'] = [200, { ...waiting, steps: [TESTED] }];
    expect(await screen.findByRole('link', { name: 'Review the plan' })).toHaveAttribute('href', '/jobs/job_s/plan');
    expect(document.querySelector('input')).toBeNull();
    expect(screen.queryByText(NOTE)).toBeNull();
    expect(sent.filter((s) => s.startsWith('POST'))).toEqual(['POST /jobs/job_s/connection-test {}']);
  });

  it('does not test again after a reload, and waits for the plan', async () => {
    const sent = serve(forJob(job({ state: 'PROFILING', steps: [TESTED] })));
    open('/connect?job=job_s');
    expect(await screen.findByText('Connection test passed')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review the plan' })).toBeDisabled();
    expect(sent.some((s) => s.startsWith('POST'))).toBe(false);
  });

  it('offers another try when the test fails', async () => {
    serve(forJob(job({ state: 'AWAITING_PLAN_APPROVAL' })));
    open('/connect?job=job_s');
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing.');
    expect(screen.getByRole('button', { name: 'Test again' })).toBeEnabled();
  });
});

describe('a sample job says so', () => {
  it.each([
    ['/connect?job=job_s', 'AWAITING_PLAN_APPROVAL'],
    ['/jobs/job_s/plan', 'AWAITING_PLAN_APPROVAL'],
    ['/jobs/job_s/progress', 'TESTING'],
    ['/jobs/job_s/progress', 'READY'],
    ['/jobs/job_s/results', 'AWAITING_RESULTS_APPROVAL'],
    ['/jobs/job_s/results', 'READY'],
    ['/jobs/job_s/detail', 'READY'],
  ] as const)('on %s while %s', async (path, state) => {
    serve(forJob(job({ state, steps: [TESTED] })));
    open(path);
    const note = await screen.findByRole('note', { name: 'About this run' });
    expect(note).toHaveTextContent("Sample runCalendly's answers are invented. Everything else is real.");
    expect(screen.queryByText('Live')).toBeNull();
    expect(main()).not.toHaveTextContent(/: Live|connector is live/);
  });

  it('gives the member count beside an empty box', async () => {
    serve(forJob(job({ state: 'AWAITING_RESULTS_APPROVAL' })));
    open('/jobs/job_s/results');
    const box = await screen.findByLabelText('Expected number of members');
    expect(box).toHaveValue('');
    expect(box).toHaveAccessibleDescription('The sample account has 24 members.');
  });

  it('in Integrations, beside a real connection that is live', async () => {
    const real = job({ id: 'job_r', sample: false });
    serve({ ...forJob(job()), 'GET /jobs': [200, { jobs: [job(), job({ id: 'job_t', state: 'TESTING' }), real] }] });
    open('/integrations');
    const row = async (id: string) => within((await screen.findByText(id)).closest('tr')!);
    expect((await row('job_s')).getByText('Sample run')).toBeInTheDocument();
    expect((await row('job_s')).queryByText('Live')).toBeNull();
    expect((await row('job_t')).getByText('Sample run')).toBeInTheDocument();
    expect((await row('job_t')).getByText('Testing safely')).toBeInTheDocument();
    expect((await row('job_r')).getByText('Live')).toBeInTheDocument();
    expect((await row('job_r')).queryByText('Sample run')).toBeNull();
  });
});

describe('dashboards', () => {
  const calendly = () => document.querySelector<HTMLElement>('[data-app="calendly"]')!;

  it.each(['/', '/savings', '/people/arjun'])('%s shows a sample run with its badge, never as live', async (path) => {
    serve(forJob(job()));
    open(path);
    await waitFor(() => expect(within(calendly()).getByText('Sample run')).toBeInTheDocument());
    expect(screen.queryByText('Live')).toBeNull();
    if (path === '/') {
      expect(calendly()).toHaveTextContent('24');
      expect(calendly()).toHaveTextContent('18');
      expect(main()).toHaveTextContent('Calendly is a sample run, not counted');
    }
    if (path === '/savings') expect(calendly()).toHaveTextContent('6 members with no meetings');
  });

  it.each(['/', '/savings', '/people/arjun'])('%s shows the real connection when there are both', async (path) => {
    const real = job({ id: 'job_r', sample: false });
    serve({ ...forJob(job()), 'GET /jobs': [200, { jobs: [job(), real] }], 'GET /jobs/job_r/results': [200, results(7777, 7000)] });
    open(path);
    await waitFor(() => expect(within(calendly()).getByText('Live')).toBeInTheDocument());
    expect(screen.queryByText('Sample run')).toBeNull();
    if (path === '/') expect(calendly()).toHaveTextContent('7777');
    if (path === '/savings') expect(calendly()).toHaveTextContent('777 members');
  });

  it('the drawer of a sample run says so', async () => {
    serve(forJob(job()));
    open('/?app=calendly');
    const drawer = await screen.findByRole('dialog', { name: 'Calendly' });
    expect(await within(drawer).findByText('Sample run')).toBeInTheDocument();
    expect(drawer).toHaveTextContent('24');
    expect(drawer).not.toHaveTextContent(/live/i);
  });
});
