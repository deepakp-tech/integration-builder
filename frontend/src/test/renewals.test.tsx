import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Account } from '../api/types';
import { App } from '../App';
import { AccountContext } from '../auth/account';
import { APPS, yearlyValue, type SampleApp } from '../sample/portfolio';
import { renewalHealth } from '../screens/overview/Renewals';
import { RenewalValue } from '../screens/overview/RenewalValue';

const mei: Account = { name: 'Mei Lin', email: 'mei@example.com', title: 'Product designer', tenant_id: 'northwind', tenant_name: 'Northwind', role: 'employee', person_id: 'mei' };
const open = (path: string, account: Account | null = null) =>
  render(<AccountContext.Provider value={account}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></AccountContext.Provider>);
const usd = (n: number) => `$${n.toLocaleString('en-US')}`;
const LABEL = 'Yearly value renewing in the next 90 days';

const app = (id: string) => APPS.find((a) => a.id === id)!;
const zoom = app('zoom');
const noSeats: SampleApp = { ...zoom, id: 'a', people: null, active: null };
const noPrice: SampleApp = { ...zoom, id: 'b', price: 0 };

beforeEach(() => {
  localStorage.setItem('tour-done', '1');
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ jobs: [] }), { status: 200 })));
});

describe('renewal value', () => {
  it('is seats times price times 12 for each app, and adds up to the total', () => {
    open('/renewals');
    const table = screen.getByRole('table', { name: 'Upcoming renewals' });
    expect(within(table).getByRole('columnheader', { name: 'Yearly value (estimate)' })).toBeInTheDocument();
    const soon = APPS.filter((a) => a.renewsIn !== null && a.renewsIn <= 90);
    expect(within(table).getAllByRole('row')).toHaveLength(soon.length + 1);
    let total = 0;
    for (const a of soon) {
      const value = a.people! * a.price * 12;
      total += value;
      expect(within(table).getByRole('row', { name: new RegExp(`${a.name} `) })).toHaveTextContent(usd(value));
    }
    const summary = screen.getByRole('region', { name: LABEL });
    expect(summary).toHaveTextContent(`${usd(total)} estimate`);
    expect(summary).toHaveTextContent(`${soon.length} apps: seats times sample price times 12. Calendly not included.`);
    expect(document.body).not.toHaveTextContent(/at risk/i);
  });

  it('stays unknown, never zero, without seats or a price', () => {
    expect(yearlyValue(noSeats)).toBeNull();
    expect(yearlyValue(noPrice)).toBeNull();
    const view = render(<RenewalValue apps={[zoom, noSeats, noPrice]} />);
    expect(screen.getByRole('region', { name: LABEL })).toHaveTextContent(usd(yearlyValue(zoom)!));
    expect(screen.getByText("2 more not counted, because the seats or price aren't known.")).toBeInTheDocument();
    view.rerender(<RenewalValue apps={[noSeats]} />);
    expect(screen.getByText('Not known')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: LABEL })).not.toHaveTextContent('$');
  });

  it('is out of reach for an employee', () => {
    open('/renewals', mei);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('My usage');
    expect(screen.queryByRole('region', { name: LABEL })).toBeNull();
    expect(screen.queryByText('Upcoming renewals')).toBeNull();
    expect(screen.queryByRole('link', { name: 'Renewals' })).toBeNull();
  });
});

describe('usage level', () => {
  const SHAPE = { good: 'circle', fair: 'polygon', poor: 'rect' } as const;
  const shapeIn = (el: Element) => [...el.querySelectorAll('circle, polygon, rect')].map((s) => s.tagName);

  it('has its own shape, the same on the timeline and in the legend', () => {
    open('/renewals');
    const seen = new Set<string>();
    for (const button of within(screen.getByRole('list', { name: 'Timeline of renewals' })).getAllByRole('button')) {
      const health = renewalHealth(APPS.find((a) => button.textContent!.startsWith(a.name))!);
      expect(shapeIn(button)).toEqual([SHAPE[health]]);
      seen.add(health);
    }
    expect([...seen].sort()).toEqual(['fair', 'good', 'poor']);

    const section = screen.getByRole('region', { name: 'Renewals in the next 90 days' });
    const legend = [...section.querySelectorAll('ul[aria-hidden] li')];
    expect(legend.map((li) => [li.textContent, ...shapeIn(li)])).toEqual([
      ['Well used', 'circle'], ['Partly used', 'polygon'], ['Little used', 'rect'],
    ]);
    expect(section).toHaveTextContent('Colour and shape show how much of each licence is used.');
  });
});
