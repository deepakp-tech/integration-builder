import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App';
import { AuthGate } from '../auth/AuthGate';

const priya = { name: 'Priya Sharma', email: 'priya@northwind.example', title: 'IT admin', tenant_id: 'northwind', tenant_name: 'Northwind' };
const out = [401, { error: { code: 'signed_out', message: 'Sign in to continue.' } }] as [number, unknown];

function serve(routes: Record<string, [number, unknown]>) {
  const sent: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method} ${url.replace('/api', '')}`;
    sent.push(key);
    const [status, body] = routes[key] ?? [404, { error: { code: 'not_found', message: 'Missing.' } }];
    return new Response(JSON.stringify(body), { status });
  }));
  return sent;
}
const open = () => render(<MemoryRouter><AuthGate><App /></AuthGate></MemoryRouter>);

beforeEach(() => localStorage.setItem('tour-done', '1'));

describe('sign-in', () => {
  it('shows only the form, and reads no jobs, until someone signs in', async () => {
    const sent = serve({ 'GET /session': out });
    open();
    expect(await screen.findByRole('heading', { name: 'Sign in to your workspace' })).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).toBeNull();
    expect(sent).toEqual(['GET /session']);
  });

  it('asks for both details before sending anything', async () => {
    const sent = serve({ 'GET /session': out });
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }));
    expect(screen.getByLabelText('Work email')).toHaveAccessibleDescription('Enter your work email.');
    expect(screen.getByLabelText('Password')).toHaveAccessibleDescription('Enter your password.');
    expect(sent).not.toContain('POST /session');
  });

  it('explains wrong details and clears the password', async () => {
    serve({ 'GET /session': out, 'POST /session': [401, { error: { code: 'wrong_details', message: "That email and password don't match." } }] });
    open();
    await userEvent.type(await screen.findByLabelText('Work email'), priya.email);
    await userEvent.type(screen.getByLabelText('Password'), 'nope{Enter}');
    expect(await screen.findByRole('alert')).toHaveTextContent("That email and password don't match.");
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });

  it('opens the app with the signed-in person and customer', async () => {
    serve({ 'GET /session': out, 'POST /session': [200, priya], 'GET /jobs': [200, { jobs: [] }] });
    open();
    await userEvent.type(await screen.findByLabelText('Work email'), priya.email);
    await userEvent.type(screen.getByLabelText('Password'), 'a-password{Enter}');
    const account = await screen.findByRole('region', { name: 'Your account' });
    expect(account).toHaveTextContent('Priya Sharma');
    expect(account).toHaveTextContent('Northwind · IT admin');
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });
});
