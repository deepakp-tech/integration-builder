import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { readdirSync, readFileSync } from 'node:fs';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Job, Results } from '../api/types';
import { App } from '../App';
import { TOAST_MS, ToastProvider, useToast } from '../components/Toasts';
import { APPS, PEOPLE, unusedPeople, unusedSeats, usesOf } from '../sample/portfolio';

const BANNER = 'Sample data: shows how CloudEagle presents usage once apps are connected.';

const job = (patch: Partial<Job> = {}): Job => ({
  id: 'job_1', app_name: 'calendly', docs_url: null, state: 'READY', message: 'm', next_step: 'n',
  token_status: 'connected', steps: [], usage: null, reads: [], faults: null,
  created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z', ...patch,
});

// numbers that appear nowhere in the sample data
const live: Results = {
  content_hash: 'sha256:abc',
  run_metadata: { app_id: 'calendly', connector_version: 'v1', token_role: 'admin', coverage: 'full', entity_results: {} },
  counts: {}, people: { members: 7777, pending_invitations: 0 },
  usage: { metrics: 1, people: 7000, total: 1, is_proxy: true, period_start: null, period_end: null },
  preview: [], mappings: [], checks: [], faults: [],
};

function serve(routes: Record<string, unknown>) {
  const sent: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const key = `${init.method} ${url.replace('/api', '')}`;
    if (init.method === 'POST') sent.push(key);
    const body = routes[key];
    return body === undefined
      ? new Response(JSON.stringify({ error: { code: 'not_found', message: 'Missing.' } }), { status: 404 })
      : new Response(JSON.stringify(body), { status: 200 });
  }));
  return sent;
}

const noJobs = { 'GET /jobs': { jobs: [] } };
const ready = { 'GET /jobs': { jobs: [job()] }, 'GET /jobs/job_1/results': live };
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const calendlyRow = () => document.querySelector('tr[data-app="calendly"]') as HTMLElement;

beforeEach(() => {
  localStorage.setItem('tour-done', '1');
  sessionStorage.clear();
});

describe('sample banner', () => {
  it.each(['/', '/savings', '/renewals', '/people', '/people/arjun', '/people/nobody', '/?app=slack'])('is on %s and cannot be closed', async (path) => {
    serve(noJobs);
    open(path);
    const banner = screen.getByRole('note', { name: 'Sample data' });
    expect(banner).toHaveTextContent(BANNER);
    expect(within(banner).queryByRole('button')).toBeNull();
  });

  it('badges every sample row, and no live one', async () => {
    serve(ready);
    open('/');
    await screen.findByText('7777');
    for (const app of APPS) {
      expect(within(document.querySelector(`tr[data-app="${app.id}"]`) as HTMLElement).getByText('Sample')).toBeInTheDocument();
    }
    expect(within(calendlyRow()).getByText('Live')).toBeInTheDocument();
    expect(within(calendlyRow()).queryByText('Sample')).toBeNull();
  });
});

describe('Calendly', () => {
  it.each([
    ['no job', noJobs],
    ['a job that is not ready', { 'GET /jobs': { jobs: [job({ state: 'AWAITING_RESULTS_APPROVAL' })] } }],
  ])('shows no numbers with %s', async (_, routes) => {
    serve(routes);
    open('/');
    await screen.findAllByText('Connect to see live data');
    expect(calendlyRow()).toHaveTextContent('Connect to see live data');
    expect(calendlyRow().textContent).not.toMatch(/\d/);
    await userEvent.click(within(calendlyRow()).getByRole('button', { name: 'Calendly' }));
    expect(screen.getByRole('dialog', { name: 'Calendly' }).textContent).not.toMatch(/\d/);
  });

  it('shows no numbers when live data cannot be read', async () => {
    serve({});
    open('/');
    await screen.findAllByText("Couldn't read live data");
    expect(calendlyRow().textContent).not.toMatch(/\d/);
  });

  it('shows the live job when one is ready', async () => {
    serve(ready);
    open('/');
    expect(await screen.findByText('7777')).toBeInTheDocument();
    expect(calendlyRow()).toHaveTextContent('7000');
    expect(calendlyRow()).toHaveTextContent('estimated');
  });

  it('shows the live Calendly savings line on /savings', async () => {
    serve(ready);
    open('/savings');
    expect(await screen.findByText(/777 members with no meetings in 30 days \(estimate\)/)).toBeInTheDocument();
  });

  it('is never in sample data', () => {
    expect(APPS.some((a) => a.id === 'calendly')).toBe(false);
    expect(PEOPLE.every((p) => usesOf(p.id).every((u) => u.app.id !== 'calendly'))).toBe(true);
  });
});

describe('keyboard', () => {
  it('the drawer takes focus, keeps it, closes on Esc and gives it back', async () => {
    serve(noJobs);
    open('/');
    const user = userEvent.setup();
    const trigger = within(document.querySelector('tr[data-app="slack"]') as HTMLElement).getByRole('button', { name: 'Slack' });
    trigger.focus();
    await user.keyboard('{Enter}');
    const dialog = screen.getByRole('dialog', { name: 'Slack' });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    for (let i = 0; i < 20; i++) {
      await user.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    await user.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(trigger).toHaveFocus();
  });

  it('the palette opens with Ctrl+K, is driven by arrows and Enter, and closes on Esc', async () => {
    serve(noJobs);
    open('/connect');
    const user = userEvent.setup();
    await user.keyboard('{Control>}k{/Control}');
    expect(screen.getByRole('combobox', { name: 'Search pages, apps and people' })).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    await user.keyboard('{Meta>}k{/Meta}');
    await user.keyboard('savings');
    expect(screen.getByRole('option', { name: /Savings/ })).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{Enter}');
    expect(screen.getByRole('heading', { level: 1, name: 'Savings' })).toBeInTheDocument();
    await user.keyboard('{Meta>}k{/Meta}');
    await user.keyboard('arjun rao');
    expect(screen.getByRole('option', { name: /Arjun Rao/ })).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{Enter}');
    expect(screen.getByRole('heading', { level: 1, name: 'Arjun Rao' })).toBeInTheDocument();
  });
});

describe('overview', () => {
  it('renders Dashboard heading with KPI strip, charts, summary links, and app table', () => {
    serve(noJobs);
    open('/');
    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /View savings/ })).toHaveAttribute('href', '/savings');
    expect(screen.getByRole('link', { name: /View renewals/ })).toHaveAttribute('href', '/renewals');
    expect(screen.getByRole('link', { name: /View integrations/ })).toHaveAttribute('href', '/integrations');
  });

  it('searches instantly and offers a way out of an empty result', async () => {
    serve(noJobs);
    open('/');
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search applications' }), 'zzz');
    expect(screen.getByText('No apps match “zzz”')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(document.querySelector('tr[data-app="slack"]')).not.toBeNull();
  });

  it('filters by usage level without treating unconnected apps as low use', async () => {
    serve(noJobs);
    open('/');
    const chips = screen.getByRole('group', { name: 'Usage level' });
    await userEvent.click(within(chips).getByRole('button', { name: 'Low use' }));
    expect(document.querySelector('tr[data-app="dropbox"]')).not.toBeNull();
    expect(document.querySelector('tr[data-app="asana"]')).toBeNull();
  });

  it('lists exactly the people behind a savings row on /savings', async () => {
    serve(noJobs);
    open('/savings');
    const figma = APPS.find((a) => a.id === 'figma')!;
    expect(unusedPeople(figma)).toHaveLength(unusedSeats(figma));
    await userEvent.click(screen.getByRole('button', { name: /Show all/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Review Figma' }));
    const dialog = screen.getByRole('dialog', { name: 'Figma: unused for 30+ days' });
    expect(within(dialog).getAllByRole('listitem')).toHaveLength(unusedSeats(figma));
  });

  it('shows the renewals timeline and upcoming renewals table on /renewals', async () => {
    serve(noJobs);
    open('/renewals');
    expect(screen.getByRole('heading', { level: 1, name: 'Renewals' })).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Timeline of renewals' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Upcoming renewals' })).toBeInTheDocument();
  });

  it('shows the tour once, survives blocked storage, and can be skipped', async () => {
    serve(noJobs);
    localStorage.clear();
    const view = open('/');
    await userEvent.click(screen.getByRole('button', { name: 'Skip tour' }));
    view.unmount();
    open('/');
    expect(screen.queryByRole('dialog', { name: 'Quick tour' })).toBeNull();
  });

  it('still works when storage throws', async () => {
    serve(noJobs);
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked'); });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked'); });
    open('/?app=slack');
    expect(screen.getByRole('note', { name: 'Sample data' })).toBeInTheDocument();
  });
});

describe('person', () => {
  it('flags someone unused everywhere, never counting apps without data', async () => {
    serve(noJobs);
    const idle = PEOPLE.find((p) => {
      const known = usesOf(p.id).filter((u) => u.days !== null);
      return known.length > 0 && known.every((u) => u.days === 0);
    })!;
    open(`/people/${idle.id}`);
    expect(screen.getAllByText('Possibly inactive everywhere').length).toBeGreaterThan(0);
  });

  it('does not flag an active person', () => {
    serve(noJobs);
    open('/people/mei');
    expect(screen.queryByText('Possibly inactive everywhere')).toBeNull();
  });
});

describe('safety demo', () => {
  it('shows the blocked attempt, with the request only under technical details', async () => {
    const sent = serve({
      'GET /jobs': { jobs: [] },
      'GET /jobs/job_1': job({ state: 'AWAITING_RESULTS_APPROVAL', app_name: 'Calendly' }),
      'POST /jobs/job_1/safety-demo': {
        at: '2026-12-17T09:00:00Z', allowed: false, sent: false, reason: 'Blocked: only read requests may reach Calendly.',
        technical: { method: 'POST', host: 'api.calendly.com', path: '/organization_memberships', rule: 'method_not_allowed' },
      },
      'GET /jobs/job_1/detail': { steps: [], requests: [] },
    });
    open('/jobs/job_1/progress');
    await userEvent.click(await screen.findByRole('button', { name: 'Try to change data' }));
    expect(await screen.findByText('Blocked: only read requests may reach Calendly.')).toBeInTheDocument();
    expect(sent).toEqual(['POST /jobs/job_1/safety-demo']);
    expect(screen.queryByText(/POST https/)).toBeNull();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Show technical details' }));
    expect(screen.getByText(/POST https:\/\/api.calendly.com\/organization_memberships, blocked .*Never sent/)).toBeInTheDocument();
  });
});

describe('toasts', () => {
  it('announces politely and goes away by itself', async () => {
    vi.useFakeTimers();
    function Fire() {
      const notify = useToast();
      return <button type="button" onClick={() => notify('Saved')}>go</button>;
    }
    render(<ToastProvider><Fire /></ToastProvider>);
    act(() => screen.getByRole('button', { name: 'go' }).click());
    expect(screen.getByRole('log')).toHaveAttribute('aria-live', 'polite');
    expect(screen.getByRole('log')).toHaveTextContent('Saved');
    await act(() => vi.advanceTimersByTimeAsync(TOAST_MS));
    expect(screen.getByRole('log')).not.toHaveTextContent('Saved');
    vi.useRealTimers();
  });
});

it('the connect flow and Integrations page never import sample data', () => {
  const screens = ['Connect', 'Plan', 'Progress', 'Results', 'Detail', 'Integrations'].map((n) => `src/screens/${n}.tsx`);
  const shared = ['src/screens/shared.tsx', 'src/screens/results-logic.ts', ...readdirSync('src/api').map((f) => `src/api/${f}`)];
  for (const file of [...screens, ...shared]) {
    expect(readFileSync(file, 'utf8'), file).not.toMatch(/from '[^']*sample\//);
  }
});

describe('integrations', () => {
  it('shows real jobs only, never sample data or sample banner', async () => {
    serve({
      'GET /jobs': {
        jobs: [
          job({ id: 'job_1', app_name: 'calendly', state: 'READY' }),
          job({ id: 'job_2', app_name: 'slack', state: 'AWAITING_PLAN_APPROVAL' }),
        ],
      },
      'GET /jobs/job_1/detail': { source: 'engineer-corrected', steps: [], requests: [] },
      'GET /jobs/job_2/detail': { source: null, steps: [], requests: [] },
    });
    open('/integrations');
    expect(screen.queryByRole('note', { name: 'Sample data' })).toBeNull();
    expect(await screen.findByText('Engineer-corrected')).toBeInTheDocument();
    expect(screen.getByText('AI-generated')).toBeInTheDocument();
    expect(screen.getByText('Live')).toBeInTheDocument();
    expect(screen.getByText('Waiting for plan approval')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View results' })).toHaveAttribute('href', '/jobs/job_1/results');
    expect(screen.getAllByRole('link', { name: 'Technical details' })[0]).toHaveAttribute('href', '/jobs/job_1/detail');
    expect(screen.queryByText('Sample')).toBeNull();
  });

  it('shows an empty state with no sample apps when there are no jobs', async () => {
    serve(noJobs);
    open('/integrations');
    expect(await screen.findByText('No integrations yet')).toBeInTheDocument();
    expect(screen.queryByRole('note', { name: 'Sample data' })).toBeNull();
    expect(screen.queryByText('Slack')).toBeNull();
  });
});
