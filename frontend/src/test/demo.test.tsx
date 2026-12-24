import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { AuthGate } from '../auth/AuthGate';

const priya = { name: 'Priya Sharma', email: 'priya@northwind.example', title: 'IT admin', tenant_id: 'northwind', tenant_name: 'Northwind', role: 'admin', person_id: null };
const mei = { ...priya, name: 'Mei Lin', email: 'mei@example.com', title: 'Product designer', role: 'employee', person_id: 'mei' };
const job = {
  id: 'job_1', app_name: 'Calendly', docs_url: null, state: 'AWAITING_PLAN_APPROVAL', message: 'm', next_step: 'n',
  token_status: 'missing', steps: [], usage: null, reads: [], faults: null, created_at: '', updated_at: '',
};
const NOTE = 'This is a shared demo. Use a test Calendly account, because other visitors can see the results.';

type Routes = Record<string, [number, unknown]>;
const out = (demo_access: boolean): Routes => ({
  'GET /session': [401, { error: { code: 'signed_out', message: 'Sign in to continue.', details: { demo_access } } }],
});
const jobs: Routes = { 'GET /jobs': [200, { jobs: [] }], 'GET /jobs/job_1': [200, job] };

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
const open = (path = '/') => render(<MemoryRouter initialEntries={[path]}><AuthGate><App /></AuthGate></MemoryRouter>);
const demoButton = (name: string) => screen.findByRole('button', { name });

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('tour-done', '1');
});

describe('demo sign-in', () => {
  it('offers the demo accounts above the form when on, with one request', async () => {
    const sent = serve(out(true));
    open();
    const first = await demoButton('Priya Sharma, IT admin · Northwind');
    const password = screen.getByLabelText('Password');
    expect(first.compareDocumentPosition(password) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Mei Lin, Product designer · Northwind' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try another company' })).toBeInTheDocument();
    expect(screen.getByText('Demo with invented companies.')).toBeInTheDocument();
    expect(screen.getByText('or use your email')).toBeInTheDocument();
    expect(sent).toEqual(['GET /session']);
  });

  it('shows only the form when off', async () => {
    serve(out(false));
    open();
    expect(await screen.findByLabelText('Password')).toBeInTheDocument();
    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Sign in']);
    expect(screen.queryByText('or use your email')).toBeNull();
  });

  it.each([
    ['Priya Sharma, IT admin · Northwind', 'priya'],
    ['Mei Lin, Product designer · Northwind', 'mei'],
    ['Try another company', 'tom'],
  ])('%s signs in as %s', async (name, account) => {
    const sent = serve({ ...out(true), ...jobs, 'POST /session/demo': [200, account === 'mei' ? mei : priya] });
    open();
    await userEvent.click(await demoButton(name));
    expect(await screen.findByRole('region', { name: 'Your account' })).toBeInTheDocument();
    expect(sent).toContain(`POST /session/demo {"account":"${account}"}`);
    expect(screen.getByRole('button', { name: 'Switch account' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out' })).toBeNull();
  });

  it('says so when the demo cannot be opened', async () => {
    serve(out(true));
    open();
    await userEvent.click(await demoButton('Priya Sharma, IT admin · Northwind'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Missing.');
    expect(screen.getByRole('button', { name: 'Priya Sharma, IT admin · Northwind' })).toBeEnabled();
  });

  it.each([[true, 'Switch account'], [false, 'Sign out']])('after a reload, demo access %s still reads "%s"', async (on, name) => {
    serve(out(on));
    const { unmount } = open();
    await screen.findByLabelText('Password');
    unmount();
    serve({ 'GET /session': [200, priya], ...jobs });
    open('/connect?job=job_1');
    expect(await screen.findByLabelText('Access key')).toBeInTheDocument();
    expect(screen.getByRole('button', { name })).toBeInTheDocument();
    expect(screen.queryAllByText(NOTE)).toHaveLength(on ? 1 : 0);
  });
});

describe('saved accounts', () => {
  const rows = () => within(screen.getByRole('region', { name: 'Saved accounts' })).getAllByRole('button');

  it('are listed when demo access is on, without taking focus or filling in a password', async () => {
    serve(out(true));
    open();
    await screen.findByRole('region', { name: 'Saved accounts' });
    expect(rows()).toHaveLength(2);
    expect(rows()[0]).toHaveAccessibleName('Priya Sharma, IT admin · Northwind');
    expect(rows()[1]).toHaveAccessibleName('Mei Lin, Product designer · Northwind');
    expect(screen.getByLabelText('Work email')).not.toHaveFocus();
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });

  it('are hidden when it is off', async () => {
    serve(out(false));
    open();
    expect(await screen.findByLabelText('Work email')).toHaveFocus();
    expect(screen.queryByText('Saved accounts')).toBeNull();
    expect(screen.queryByText(/Priya|Mei|another company|invented companies\.$/, { selector: 'main *' })).toBeNull();
  });

  it('opens My usage when Mei is picked', async () => {
    const sent = serve({ ...out(true), 'POST /session/demo': [200, mei] });
    open();
    await userEvent.click(await demoButton('Mei Lin, Product designer · Northwind'));
    expect(await screen.findByRole('heading', { level: 1, name: 'My usage' })).toBeInTheDocument();
    expect(sent).toEqual(['GET /session', 'POST /session/demo {"account":"mei"}']);
  });

  it('shows progress on the picked row and locks every sign-in button', async () => {
    serve(out(true));
    open();
    await screen.findByRole('region', { name: 'Saved accounts' });
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => undefined)));
    await userEvent.click(rows()[1]);
    expect(rows()[1]).toHaveTextContent('Signing in…');
    expect(rows()[1]).toHaveAttribute('aria-busy', 'true');
    expect(rows()[0]).toHaveTextContent('IT admin · Northwind');
    for (const b of screen.getAllByRole('button')) expect(b).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('leaves the email form working', async () => {
    const sent = serve({ ...out(true), ...jobs, 'POST /session': [200, priya] });
    open();
    await userEvent.type(await screen.findByLabelText('Work email'), priya.email);
    await userEvent.type(screen.getByLabelText('Password'), 'a-password{Enter}');
    expect(await screen.findByRole('region', { name: 'Your account' })).toHaveTextContent('Priya Sharma');
    expect(sent.filter((r) => r.startsWith('POST'))).toEqual([`POST /session {"email":"${priya.email}","password":"a-password"}`]);
  });
});

describe('an employee', () => {
  it.each(['/', '/savings', '/people/arjun', '/connect?job=job_1', '/jobs/job_1/results', '/nowhere'])(
    'sees only My usage at %s, and no job is requested',
    async (path) => {
      const sent = serve({ 'GET /session': [200, mei], ...jobs });
      open(path);
      expect(await screen.findByRole('heading', { level: 1, name: 'My usage' })).toBeInTheDocument();
      const list = within(screen.getByRole('navigation')).getByRole('list');
      expect(within(list).getAllByRole('link').map((a) => a.textContent)).toEqual(['My usage']);
      for (const name of ['Days active in each app', 'Activity by day', 'My apps']) {
        expect(screen.getByRole('heading', { name })).toBeInTheDocument();
      }
      expect(screen.getByRole('region', { name: 'Summary' })).toHaveTextContent('Apps with access7');
      expect(screen.getByRole('note', { name: 'Sample data' })).toBeInTheDocument();
      expect(sent).toEqual(['GET /session']);
    },
  );

  it('has no search, export, manager notes, Calendly, palette or tour', async () => {
    localStorage.removeItem('tour-done');
    serve({ 'GET /session': [200, mei] });
    open();
    await screen.findByRole('heading', { level: 1, name: 'My usage' });
    await userEvent.keyboard('{Meta>}k{/Meta}{Control>}k{/Control}');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByRole('combobox')).toBeNull();
    expect(screen.queryByRole('button', { name: /Search|Export/ })).toBeNull();
    expect(document.body).not.toHaveTextContent(/Calendly|reassign|manager|Reports to/);
  });

  it('is told when there is no usage to show', async () => {
    serve({ 'GET /session': [200, { ...mei, person_id: null }] });
    open();
    expect(await screen.findByText("We don't have any usage to show for you yet")).toBeInTheDocument();
  });
});
