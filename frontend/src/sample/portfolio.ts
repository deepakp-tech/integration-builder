/** SYNTHETIC data for the dashboards: invented people, example.com emails, made-up prices.
 *  Nothing here is about Calendly's numbers: Calendly comes from a live job or shows nothing.
 *  The connect flow must never import this file. */

import { sized } from './workspace';

export type Group = 'healthy' | 'attention' | 'setup' | 'engineer';
export type Department = 'Design' | 'Sales' | 'Engineering' | 'Finance' | 'Marketing' | 'Support';
export const DEPARTMENTS: Department[] = ['Design', 'Sales', 'Engineering', 'Finance', 'Marketing', 'Support'];

export interface SampleApp {
  id: string;
  name: string;
  kind: string;
  group: Group;
  state: string;
  tone: 'ok' | 'warn' | 'info' | 'idle';
  updated: string;
  people: number | null; // null: not connected, so unknown (never 0)
  active: number | null;
  estimated: boolean;
  price: number; // per seat per month, synthetic
  renewsIn: number | null; // days from today
  teams: Department[];
  note?: string; // why it needs attention
  fix?: string;
}

const B = 'Built-in connection';
const A = 'Built with AI';

function on(id: string, name: string, people: number, active: number, price: number, renewsIn: number | null, teams: Department[], extra: Partial<SampleApp> = {}): SampleApp {
  return { id, name, kind: B, group: 'healthy', state: 'Healthy', tone: 'ok', updated: '2 hours ago', people: sized(people), active: sized(active), estimated: false, price, renewsIn, teams, ...extra };
}
function off(id: string, name: string, teams: Department[], engineer = false): SampleApp {
  return { id, name, kind: 'Not connected', group: engineer ? 'engineer' : 'setup', state: engineer ? 'With an engineer' : 'Needs setup', tone: 'idle', updated: engineer ? 'Sent 2 days ago' : 'Never', people: null, active: null, estimated: false, price: 0, renewsIn: null, teams };
}

export const APPS: SampleApp[] = [
  on('slack', 'Slack', 412, 368, 8, 34, DEPARTMENTS),
  on('google', 'Google Workspace', 506, 471, 12, 71, DEPARTMENTS, { updated: '1 hour ago' }),
  on('figma', 'Figma', 88, 61, 15, 19, ['Design', 'Marketing'], { kind: A, group: 'attention', state: 'Partial view', tone: 'info', updated: 'Today, 09:10', note: "You're seeing only part of your organization. An admin key would show everyone.", fix: 'Fix access' }),
  on('miro', 'Miro', 143, 97, 10, 52, ['Design', 'Engineering'], { kind: A, estimated: true, updated: 'Yesterday' }),
  on('zoom', 'Zoom', 298, 231, 13, 12, ['Sales', 'Support'], { group: 'attention', state: 'Paused for review', tone: 'warn', updated: 'Today, 06:00', note: "Today's user count dropped sharply, so we've paused updates until you confirm it's correct.", fix: 'Review count' }),
  on('github', 'GitHub', 164, 151, 19, 88, ['Engineering']),
  on('jira', 'Jira', 190, 142, 8, 140, ['Engineering', 'Support']),
  on('salesforce', 'Salesforce', 120, 71, 75, 45, ['Sales']),
  on('hubspot', 'HubSpot', 64, 49, 45, 120, ['Marketing', 'Sales']),
  on('dropbox', 'Dropbox', 210, 104, 12, 63, ['Finance', 'Marketing']),
  on('zendesk', 'Zendesk', 58, 55, 49, 200, ['Support']),
  on('loom', 'Loom', 92, 40, 8, 27, ['Sales', 'Design']),
  on('docusign', 'DocuSign', 46, 31, 25, 160, ['Finance', 'Sales']),
  on('okta', 'Okta', 620, 588, 6, 230, DEPARTMENTS),
  on('netsuite', 'NetSuite', 24, 19, 99, 82, ['Finance']),
  on('intercom', 'Intercom', 37, 22, 39, 110, ['Support', 'Marketing']),
  off('notion', 'Notion', ['Design', 'Engineering'], true),
  off('webex', 'Webex', ['Support'], true),
  off('asana', 'Asana', ['Marketing']),
  off('airtable', 'Airtable', ['Marketing', 'Finance']),
  off('monday', 'monday.com', ['Sales']),
  off('canva', 'Canva', ['Marketing', 'Design']),
  off('linear', 'Linear', ['Engineering']),
];

export const WEEKS = ['Sep 29', 'Oct 6', 'Oct 13', 'Oct 20', 'Oct 27', 'Nov 3', 'Nov 10', 'Nov 17', 'Nov 24', 'Dec 1', 'Dec 8', 'Dec 15'];
export const WEEKLY_ACTIVE = [1012, 1030, 1041, 1038, 1065, 1079, 1092, 1088, 1110, 1124, 1131, 1146].map(sized);
export const WITH_ACCESS = sized(1284);

/** A gently rising 12-week series ending at the app's current active count. */
export const appTrend = (app: SampleApp) =>
  app.active === null ? [] : WEEKLY_ACTIVE.map((v) => Math.round((app.active! * v) / WEEKLY_ACTIVE[11]));

export function licences(app: SampleApp) {
  if (app.people === null) return [];
  const admins = Math.max(1, Math.round(app.people * 0.05));
  const unused = app.people - app.active!;
  return [
    { label: 'Admin, in use', value: admins },
    { label: 'Standard, in use', value: Math.max(0, app.active! - admins) },
    { label: 'Unused 30+ days', value: unused },
  ];
}

export const unusedSeats = (app: SampleApp) => (app.people === null ? 0 : app.people - app.active!);

/** Unused seats and what they cost a month, over all sample apps. The one place this is worked out:
 *  the dashboard and the Savings page both show it. Calendly is not in `APPS`, so never counted. */
export const savingsTotal = () => ({
  seats: APPS.reduce((n, a) => n + unusedSeats(a), 0),
  monthly: APPS.reduce((n, a) => n + unusedSeats(a) * a.price, 0),
});
/** What a year of an app costs at its sample price; null when its seats or price aren't known. */
export const yearlyValue = (app: SampleApp) => (app.people === null || !app.price ? null : app.people * app.price * 12);
/** Whole dollars, as every money figure here is shown. */
export const usd = (n: number) => `$${n.toLocaleString('en-US')}`;

// --- people -----------------------------------------------------------------------------

export interface Person {
  id: string;
  name: string;
  email: string;
  title: string;
  team: Department;
  manager: string;
  joined?: string;
}

const FIRST = ['Ada', 'Bo', 'Cleo', 'Dev', 'Esme', 'Finn', 'Gia', 'Hal', 'Ines', 'Jo', 'Kai', 'Lux', 'Mika', 'Nia', 'Oren', 'Pia', 'Quin', 'Rhea', 'Sol', 'Tavi', 'Uma', 'Vik', 'Wren', 'Xan', 'Yara', 'Zed'];
const LAST = ['Ashgrove', 'Brightwater', 'Coppice', 'Dunmore', 'Everly', 'Fairbank', 'Glenholm', 'Hartwell', 'Ivyson', 'Juniper', 'Kestrel', 'Larkspur', 'Marlowe', 'Nettleby', 'Orchard', 'Pennywhistle', 'Quillfeather', 'Rookwood', 'Silverlake', 'Thistledown', 'Umberfield', 'Vale', 'Windermere', 'Yarrow'];
const TITLES: Record<Department, string> = { Design: 'Product designer', Sales: 'Account executive', Engineering: 'Software engineer', Finance: 'Analyst', Marketing: 'Marketing manager', Support: 'Support specialist' };

const named: Person[] = [
  { id: 'mei', name: 'Mei Lin', email: 'mei@example.com', title: 'Product designer', team: 'Design', manager: 'Daniel Okafor' },
  { id: 'arjun', name: 'Arjun Rao', email: 'arjun@example.com', title: 'Sales lead', team: 'Sales', manager: 'Daniel Okafor' },
  { id: 'ravi', name: 'Ravi Menon', email: 'ravi@example.com', title: 'Account executive', team: 'Sales', manager: 'Arjun Rao', joined: '9 December' },
];

function generated(i: number): Person {
  const first = FIRST[i % FIRST.length];
  const last = LAST[Math.floor(i / FIRST.length) % LAST.length];
  const team = DEPARTMENTS[(i * 7) % DEPARTMENTS.length];
  return { id: `p${i}`, name: `${first} ${last}`, email: `${first}.${last}${i >= 624 ? i : ''}@example.com`.toLowerCase(), title: TITLES[team], team, manager: 'Daniel Okafor' };
}

export const PEOPLE: Person[] = [...named, ...Array.from({ length: WITH_ACCESS - named.length }, (_, i) => generated(i))];
export const findPerson = (id: string) => PEOPLE.find((p) => p.id === id);
/** People with no use anywhere, so the flag can be seen. */
const inactive = (i: number) => i > 2 && i % 101 === 5;

export interface Use {
  app: SampleApp;
  access: string;
  days: number | null; // null: no data, never "unused"
  last: string;
  how: string;
}

const lastUsed = (days: number, seed: number) =>
  days === 0 ? `${31 + (seed % 40)} days ago` : days > 20 ? 'Today' : days > 10 ? 'Yesterday' : `${2 + (seed % 9)} days ago`;

const HOW = (app: SampleApp) => (app.people === null ? 'App not connected yet' : app.estimated ? 'Estimated from meetings' : app.kind);

/** The people holding seats in an app, and which of them haven't used it. Counts match the app. */
const seatsCache = new Map<string, { all: number[]; unused: Set<number> }>();
function seats(app: SampleApp) {
  let s = seatsCache.get(app.id);
  if (!s) {
    const offset = 3 + ((APPS.indexOf(app) * 137) % (PEOPLE.length - 3));
    const all = Array.from({ length: app.people ?? 0 }, (_, k) => 3 + ((offset - 3 + k) % (PEOPLE.length - 3)));
    const idleFirst = [...all.filter(inactive), ...all.filter((i) => !inactive(i))];
    s = { all, unused: new Set(idleFirst.slice(0, unusedSeats(app))) };
    seatsCache.set(app.id, s);
  }
  return s;
}

const daysFor = (i: number, app: SampleApp) => (seats(app).unused.has(i) ? 0 : 1 + ((i * 13 + APPS.indexOf(app) * 5) % 30));

export function unusedPeople(app: SampleApp): Person[] {
  return [...seats(app).unused].map((i) => PEOPLE[i]);
}

export function topUsers(app: SampleApp, n = 5) {
  return seats(app)
    .all.map((i) => ({ person: PEOPLE[i], days: daysFor(i, app) }))
    .sort((a, b) => b.days - a.days)
    .slice(0, n);
}

const NAMED_USE: Record<string, [string, string, number | null, string][]> = {
  mei: [['google', 'User', 30, 'Today'], ['slack', 'Member', 28, 'Today'], ['figma', 'Editor', 22, 'Yesterday'], ['zoom', 'Licensed user', 14, '2 days ago'], ['miro', 'Member', 0, '41 days ago'], ['notion', 'Member', null, 'Unknown'], ['asana', 'Member', null, 'Unknown']],
  arjun: [['google', 'User', 30, 'Today'], ['slack', 'Member', 30, 'Today'], ['zoom', 'Licensed user', 22, 'Today'], ['miro', 'Member', 12, '3 days ago'], ['figma', 'Viewer', 0, '63 days ago'], ['notion', 'Member', null, 'Unknown']],
  ravi: [['google', 'User', 6, 'Today'], ['slack', 'Member', 5, 'Today']],
};

/** A person's sample apps. Calendly is added by the screen from live data only. */
export function usesOf(id: string): Use[] {
  const byId = (a: string) => APPS.find((x) => x.id === a)!;
  if (NAMED_USE[id]) return NAMED_USE[id].map(([a, access, days, last]) => ({ app: byId(a), access, days, last, how: HOW(byId(a)) }));
  const i = PEOPLE.findIndex((p) => p.id === id);
  return APPS.filter((app) => app.people !== null && seats(app).all.includes(i)).map((app) => {
    const days = daysFor(i, app);
    return { app, access: 'Member', days, last: lastUsed(days, i), how: HOW(app) };
  });
}

/** Days since an app was last used, from its "Last used" text. */
const daysAgo = (last: string) => (last === 'Today' ? 0 : last === 'Yesterday' ? 1 : parseInt(last, 10));

/** Which of the last 30 days (0 is the oldest) an app was used on: exactly `days` of them, ending on
 *  the day it was last used, weekdays before weekends. Someone who just joined has only a week. */
export function activeDays(use: Use, joinedRecently = false): number[] {
  if (!use.days) return [];
  const latest = 29 - daysAgo(use.last);
  const earliest = joinedRecently ? 23 : 0;
  const order = (day: number) => (day % 7 >= 5 ? 30 : 0) + ((day * 7 + use.app.name.length) % 30);
  const others = Array.from({ length: latest - earliest }, (_, k) => earliest + k).sort((a, b) => order(a) - order(b));
  return [latest, ...others.slice(0, use.days - 1)];
}

/** Apps used on each of the last 30 days (oldest first), counted from each app's active days. */
export function calendarOf(uses: Use[], joinedRecently = false): number[] {
  const counts = Array<number>(30).fill(0);
  for (const use of uses) for (const day of activeDays(use, joinedRecently)) counts[day] += 1;
  return counts;
}
