import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { AuthGate } from '../auth/AuthGate';
import { DemoAccess } from '../auth/DemoAccess';

const tom = { name: 'Tom Reyes', email: 'tom@alderhealth.example', title: 'SaaS operations', tenant_id: 'alder-health', tenant_name: 'Alder Health' };
const job = {
  id: 'job_1', app_name: 'Calendly', docs_url: null, state: 'AWAITING_PLAN_APPROVAL', message: 'm', next_step: 'n',
  token_status: 'missing', steps: [], usage: null, reads: [], faults: null, created_at: '', updated_at: '',
};
const note = /^This is a shared demo\. Use a test Calendly account/;

type Routes = Record<string, [number, unknown]>;
const out: Routes = { 'GET /session': [401, { error: { code: 'signed_out', message: 'Sign in to continue.' } }] };
const inside: Routes = { 'GET /session': [200, tom], 'GET /jobs': [200, { jobs: [] }], 'GET /jobs/job_1': [200, job] };
const options = (on: boolean): Routes => ({ 'GET /session/options': [200, { demo_access: on }] });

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
const open = (path = '/') =>
  render(<MemoryRouter initialEntries={[path]}><DemoAccess><AuthGate><App /></AuthGate></DemoAccess></MemoryRouter>);

beforeEach(() => localStorage.setItem('tour-done', '1'));

describe('demo sign-in', () => {
  it('shows one button per customer instead of the form when on', async () => {
    const sent = serve({ ...out, ...options(true), 'POST /session/demo': [200, tom], 'GET /jobs': [200, { jobs: [] }] });
    open();
    expect(await screen.findByRole('button', { name: 'Continue as Priya, Northwind' })).toBeInTheDocument();
    expect(screen.queryByLabelText('Password')).toBeNull();
    expect(screen.getByText(/^Demo with invented companies\. No password needed\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Continue as Tom, Alder Health' }));
    expect(await screen.findByRole('region', { name: 'Your account' })).toHaveTextContent('Tom Reyes');
    expect(sent).toContain('POST /session/demo {"customer":"alder-health"}');
  });

  it.each([['off', options(false)], ['unknown because the check failed', {}]])('shows the password form when %s', async (_, routes) => {
    serve({ ...out, ...routes });
    open();
    expect(await screen.findByLabelText('Password')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Continue as/ })).toBeNull();
  });

  it('says so when the demo cannot be opened', async () => {
    serve({ ...out, ...options(true) });
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Continue as Priya, Northwind' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing.');
    expect(screen.getByRole('button', { name: 'Continue as Priya, Northwind' })).toBeEnabled();
  });
});

describe('inside the app', () => {
  it('offers to switch customer and warns next to the key when on', async () => {
    serve({ ...inside, ...options(true) });
    open('/connect?job=job_1');
    expect(await screen.findByLabelText('Access key')).toBeInTheDocument();
    expect(await screen.findByText(note)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Switch customer' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out' })).toBeNull();
  });

  it('changes nothing when off', async () => {
    serve({ ...inside, ...options(false) });
    open('/connect?job=job_1');
    expect(await screen.findByLabelText('Access key')).toBeInTheDocument();
    expect(screen.queryByText(note)).toBeNull();
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });
});
