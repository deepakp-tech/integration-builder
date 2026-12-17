import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Job, Results } from '../api/types';
import { App } from '../App';
import { isMismatch, parseExpected } from '../screens/results-logic';

const job = (patch: Partial<Job> = {}): Job => ({
  id: 'job_1', app_name: 'Calendly', docs_url: null, state: 'AWAITING_PLAN_APPROVAL',
  message: 'msg', next_step: 'next', token_status: 'connected', steps: [], usage: null, reads: [],
  faults: null, created_at: '', updated_at: '', ...patch,
});

const plan = {
  content_hash: 'sha256:abc', notice: null, summary: '', limits: [], code_url: '',
  capabilities: { has_last_active: false, usage_is_proxy: true, coverage: 'partial' },
  entities: [{ name: 'members', label: 'Members', reads: 'People in your Calendly account', technical: { method: 'GET', path: '/organization_memberships' } }],
};

const results = (members: number | null): Results => ({
  content_hash: 'sha256:abc',
  run_metadata: { app_id: 'calendly', connector_version: 'v1', token_role: 'admin', coverage: 'full', entity_results: {} },
  counts: {}, people: { members, pending_invitations: 2 },
  usage: { metrics: null, people: null, total: null, is_proxy: null, period_start: null, period_end: null },
  preview: [], mappings: [], checks: [], faults: [],
});

/** A fake server: "METHOD /path" to [status, body]. Records what was sent. */
function serve(routes: Record<string, [number, unknown]>) {
  const sent: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method} ${url.replace('/api', '')}`;
    if (init.method === 'POST') sent.push(`${key} ${String(init.body)}`);
    const [status, body] = routes[key] ?? [404, { error: { code: 'not_found', message: 'Missing.' } }];
    return new Response(JSON.stringify(body), { status });
  }));
  return sent;
}

const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

const connectRoutes = (test: object, state: Job['state'] = 'AWAITING_PLAN_APPROVAL') => ({
  'GET /jobs': [200, { jobs: [] }] as [number, unknown],
  'GET /jobs/job_1': [200, job({ state })] as [number, unknown],
  'POST /jobs/job_1/token': [200, { token_status: 'connected' }] as [number, unknown],
  'POST /jobs/job_1/connection-test': [200, { ok: true, message: 'm', next_step: 'n', technical: { method: 'GET', path: '/users/me', status: 200 }, ...test }] as [number, unknown],
});

async function testKey(key = 'some-key') {
  await userEvent.type(await screen.findByLabelText('Access key'), key);
  await userEvent.click(screen.getByRole('button', { name: 'Test connection' }));
}

beforeEach(() => sessionStorage.clear());

describe('connect', () => {
  it('asks for a key before testing, and sends nothing without one', async () => {
    const sent = serve(connectRoutes({ token_role: 'admin' }));
    open('/connect?job=job_1');
    await userEvent.click(await screen.findByRole('button', { name: 'Test connection' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Paste your key first, then test it.');
    expect(sent).toEqual([]);
  });

  it('warns a regular user and keeps Continue locked until accepted', async () => {
    serve(connectRoutes({ token_role: 'user' }));
    open('/connect?job=job_1');
    await testKey();
    expect(await screen.findByText('This key belongs to a regular user')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review the plan' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Continue with my data only' }));
    expect(screen.getByRole('link', { name: 'Review the plan' })).toHaveAttribute('href', '/jobs/job_1/plan');
  });

  it('says when the key is not accepted', async () => {
    serve(connectRoutes({ ok: false, token_role: null, technical: { method: 'GET', path: '/users/me', status: 401 } }));
    open('/connect?job=job_1');
    await testKey();
    expect(await screen.findByText("Calendly didn't accept this key")).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review the plan' })).toBeDisabled();
  });

  it('can test the key while the plan is still being prepared', async () => {
    serve(connectRoutes({ token_role: 'admin' }, 'PROFILING'));
    open('/connect?job=job_1');
    await testKey();
    expect(await screen.findByText('Connected as an admin')).toBeInTheDocument();
    expect(screen.getByText('Preparing your plan…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review the plan' })).toBeDisabled();
  });
});

describe('progress', () => {
  it('a held job says it stopped and shows one next step', async () => {
    serve({
      'GET /jobs': [200, { jobs: [] }],
      'GET /jobs/job_1': [200, job({ state: 'HELD_FOR_REVIEW', app_name: 'calendly' })],
    });
    open('/jobs/job_1/progress');
    expect(await screen.findByText('This connection needs an engineer')).toBeInTheDocument();
    expect(screen.getByText('Stopped, nothing published')).toBeInTheDocument();
    expect(screen.queryByText('Test data arriving')).toBeNull();
    expect(screen.getByRole('link', { name: 'See what we checked' })).toHaveAttribute('href', '/jobs/job_1/detail');
  });
});

describe('send to engineer', () => {
  afterEach(() => vi.useRealTimers());

  const routes = {
    'GET /jobs': [200, { jobs: [] }] as [number, unknown],
    'GET /jobs/job_1': [200, job()] as [number, unknown],
    'GET /jobs/job_1/plan': [200, plan] as [number, unknown],
    'POST /jobs/job_1/approvals/plan': [200, {}] as [number, unknown],
  };

  async function start() {
    const sent = serve(routes);
    open('/jobs/job_1/plan');
    const button = await screen.findByRole('button', { name: 'Something looks wrong? Send to an engineer' });
    vi.useFakeTimers();
    fireEvent.click(button);
    return sent;
  }

  it('sends nothing when undone in time', async () => {
    const sent = await start();
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }));
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(sent).toEqual([]);
  });

  it('rejects the plan after the delay, and Undo is gone', async () => {
    const sent = await start();
    expect(sent).toEqual([]);
    await act(() => vi.advanceTimersByTimeAsync(6_000));
    expect(sent).toHaveLength(1);
    expect(sent[0]).toContain('"decision":"reject"');
    expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull();
  });
});

describe('results', () => {
  const routes = (members: number | null) => ({
    'GET /jobs': [200, { jobs: [] }] as [number, unknown],
    'GET /jobs/job_1': [200, job({ state: 'AWAITING_RESULTS_APPROVAL' })] as [number, unknown],
    'GET /jobs/job_1/results': [200, results(members)] as [number, unknown],
    'POST /jobs/job_1/approvals/results': [200, {}] as [number, unknown],
  });

  it('needs an acknowledgment when the count is far from expected', async () => {
    const sent = serve(routes(3));
    open('/jobs/job_1/results');
    await userEvent.type(await screen.findByLabelText('Expected number of members'), '50');
    const approve = screen.getByRole('button', { name: 'Approve results' });
    expect(approve).toBeDisabled();
    await userEvent.click(screen.getByRole('checkbox', { name: "I've checked and these 3 people are correct" }));
    await userEvent.click(approve);
    expect(sent[0]).toContain('"expected_count":{"kind":"exact","value":50}');
    expect(sent[0]).toContain('"acknowledgment":"Checked: 3 members are correct."');
  });

  it('never shows an unknown count as zero', async () => {
    serve(routes(null));
    open('/jobs/job_1/results');
    expect(await screen.findByText("We couldn't count everyone. Is this right?")).toBeInTheDocument();
    expect(screen.getAllByText('Not known').length).toBeGreaterThanOrEqual(2); // members and active
  });

  it('mirrors the server count rule', () => {
    expect(parseExpected('40-50')).toEqual({ kind: 'range', min: 40, max: 50 });
    expect(parseExpected('  ')).toEqual({ kind: 'unsure' });
    expect(parseExpected('50-40')).toBeNull();
    expect(isMismatch(16, { kind: 'exact', value: 22 })).toBe(true);
    expect(isMismatch(18, { kind: 'exact', value: 22 })).toBe(false);
    expect(isMismatch(null, { kind: 'exact', value: 1 })).toBe(true);
    expect(isMismatch(null, { kind: 'unsure' })).toBe(false);
  });
});
