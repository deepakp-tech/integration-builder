import { cleanup, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';

import type { Account } from '../api/types';
import { App } from '../App';
import { AccountContext } from '../auth/account';
import { APPS } from '../sample/portfolio';

const mei: Account = { name: 'Mei Lin', email: 'mei@example.com', title: 'Product designer', tenant_id: 'northwind', tenant_name: 'Northwind', role: 'employee', person_id: 'mei' };
const open = (path: string, account: Account | null = null) =>
  render(<AccountContext.Provider value={account}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></AccountContext.Provider>);
const usd = (n: number) => `$${n.toLocaleString('en-US')}`;

beforeEach(() => {
  localStorage.setItem('tour-done', '1');
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ jobs: [] }), { status: 200 })));
});

it('puts savings first in the dashboard summary', () => {
  open('/');
  const summary = screen.getByRole('region', { name: 'Summary' });
  expect(summary.firstElementChild).toHaveTextContent(/^Potential monthly savings/);
  expect(summary.firstElementChild).toHaveTextContent('estimate');
});

it('shows the same monthly total on the dashboard and the Savings page, and 12 times it for a year', () => {
  // worked out here on its own, so a mistake in the shared calculation shows up too
  let monthly = 0;
  let seats = 0;
  for (const app of APPS) {
    if (app.people === null || app.active === null) continue;
    seats += app.people - app.active;
    monthly += (app.people - app.active) * app.price;
  }
  expect(monthly).toBeGreaterThan(0);

  open('/');
  const summary = within(screen.getByRole('region', { name: 'Summary' }));
  expect(summary.getByText(usd(monthly))).toBeInTheDocument();
  cleanup();

  open('/savings');
  const total = screen.getByRole('region', { name: 'Potential savings' });
  expect(total).toHaveTextContent(`Potential monthly savings${usd(monthly)} estimate`);
  expect(total).toHaveTextContent(`Potential yearly savings${usd(monthly * 12)} estimate`);
  expect(total).toHaveTextContent(`Unused licences${seats}`);
  expect(total).toHaveTextContent('An estimate at sample prices. Calendly not included.');
});

it('is out of reach for an employee', () => {
  open('/savings', mei);
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('My usage');
  expect(screen.queryByRole('region', { name: 'Potential savings' })).toBeNull();
  expect(screen.queryByText('Savings opportunities')).toBeNull();
  expect(screen.queryByRole('link', { name: 'Savings' })).toBeNull();
});
