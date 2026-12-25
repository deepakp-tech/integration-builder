import { overview as copy } from '../../copy/dashboard';
import type { Calendly } from '../../dashboard/live';
import { APPS, type Department, type Group, type SampleApp } from '../../sample/portfolio';

export type Level = 'high' | 'medium' | 'low' | 'none';

export interface Row {
  id: string;
  name: string;
  kind: string;
  source: 'sample' | 'live' | 'connect' | 'loading' | 'error';
  group: Group;
  state: string;
  tone: 'ok' | 'warn' | 'info' | 'idle';
  people: number | null;
  active: number | null;
  estimated: boolean;
  /** Calendly from a sample run: its numbers are invented. */
  sampleRun?: boolean;
  updated: string;
  level: Level;
  teams: Department[];
  app?: SampleApp;
}

export const levelOf = (people: number | null, active: number | null): Level =>
  !people || active === null ? 'none' : active / people >= 0.8 ? 'high' : active / people >= 0.6 ? 'medium' : 'low';

/** The Calendly row is built only from the live job; without one it carries no numbers. */
export function calendlyRow(c: Calendly): Row {
  const base: Row = {
    id: 'calendly', name: 'Calendly', kind: 'Built with AI', source: 'connect', group: 'setup', state: copy.groups.setup,
    tone: 'idle', people: null, active: null, estimated: false, updated: 'Never', level: 'none', teams: [],
  };
  if (c.status === 'loading') return { ...base, source: 'loading', state: copy.live.loading, updated: '' };
  if (c.status === 'error') return { ...base, source: 'error', state: copy.live.failed, updated: '' };
  if (c.status === 'none') return base;
  const { job, results, members, active } = c.live;
  const partial = results.run_metadata.coverage === 'partial';
  return {
    ...base,
    source: 'live',
    sampleRun: !!job.sample,
    group: partial ? 'attention' : 'healthy',
    state: partial ? 'Partial view' : copy.live.state,
    tone: partial ? 'info' : 'ok',
    people: members,
    active,
    estimated: !!results.usage.is_proxy,
    updated: new Date(job.updated_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }),
    level: levelOf(members, active),
  };
}

export function rowsFor(c: Calendly): Row[] {
  const sample: Row[] = APPS.map((app) => ({
    id: app.id, name: app.name, kind: app.kind, source: 'sample', group: app.group, state: app.state, tone: app.tone,
    people: app.people, active: app.active, estimated: app.estimated, updated: app.updated,
    level: levelOf(app.people, app.active), teams: app.teams, app,
  }));
  return [...sample.slice(0, 4), calendlyRow(c), ...sample.slice(4)];
}
