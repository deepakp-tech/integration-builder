import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { findPerson } from '../sample/portfolio';
import { Usage } from '../screens/person/Usage';

const sum = (ns: number[]) => ns.reduce((a, b) => a + b, 0);

describe('the calendar and the days per app', () => {
  afterEach(() => vi.resetModules());

  it.each(['northwind', 'alder-health'])('add up to the same total for everyone at %s', async (tenant) => {
    vi.resetModules();
    (await import('../sample/workspace')).setWorkspace(tenant);
    const { activeDays, calendarOf, PEOPLE, usesOf } = await import('../sample/portfolio');
    expect(PEOPLE.length).toBeGreaterThan(400);
    const wrong = PEOPLE.filter((p) => {
      const uses = usesOf(p.id);
      const joined = !!p.joined;
      const eachApp = uses.every((u) => {
        const days = activeDays(u, joined);
        return new Set(days).size === (u.days ?? 0) && days.every((d) => d >= (joined ? 23 : 0) && d <= 29);
      });
      return !eachApp || sum(calendarOf(uses, joined)) !== sum(uses.map((u) => u.days ?? 0));
    });
    expect(wrong.map((p) => p.id)).toEqual([]);
  });

  it('agree on the day an app was last used', async () => {
    const { activeDays, PEOPLE, usesOf } = await import('../sample/portfolio');
    const text = (ago: number) => (ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : `${ago} days ago`);
    const wrong = PEOPLE.flatMap((p) => usesOf(p.id).filter((u) => u.days && text(29 - Math.max(...activeDays(u, !!p.joined))) !== u.last));
    expect(wrong).toEqual([]);
  });

  it.each([['mei', true], ['arjun', false], ['ravi', false]])('match on the page of %s', (id, own) => {
    render(<MemoryRouter><Usage person={findPerson(id)!} own={own} /></MemoryRouter>);
    const days = screen.getAllByRole('img', { name: /: \d+ apps? used$/ }).map((d) => Number(/(\d+) apps? used$/.exec(d.getAttribute('aria-label')!)![1]));
    const bars = screen.getAllByText(/^\d+ of 30 days$/).map((b) => parseInt(b.textContent!, 10));
    expect(days).toHaveLength(30);
    expect(sum(days)).toBe(sum(bars));
    // an app used on all 30 days leaves no empty day
    if (bars.includes(30)) expect(Math.min(...days)).toBeGreaterThan(0);
  });

  it('says "1 app used", not "1 apps used"', () => {
    render(<MemoryRouter><Usage person={findPerson('mei')!} /></MemoryRouter>);
    expect(screen.getAllByRole('img', { name: /: 1 app used$/ }).length).toBeGreaterThan(0);
    expect(screen.queryByRole('img', { name: /: 1 apps used$/ })).toBeNull();
  });
});
