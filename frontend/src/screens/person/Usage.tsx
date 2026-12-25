import { Clock } from 'lucide-react';
import type { ReactNode } from 'react';

import { Badge } from '../../components/Badge';
import { Banner } from '../../components/Banner';
import { Button } from '../../components/Button';
import { ActivityCalendar } from '../../components/charts/ActivityCalendar';
import { BarList } from '../../components/charts/BarList';
import { DataTable } from '../../components/DataTable';
import { StateMessage } from '../../components/StateMessage';
import { myUsage, overview, person as copy } from '../../copy/dashboard';
import { Dashboard } from '../../dashboard/SampleBanner';
import { calendarOf, usesOf, type Person, type Use } from '../../sample/portfolio';

const TODAY = Date.now();
const last30 = () =>
  Array.from({ length: 30 }, (_, i) => new Date(TODAY - (29 - i) * 86_400_000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }));
export const initials = (name: string) => name.split(' ').map((w) => w[0]).join('');

function statusOf(u: Use) {
  if (u.days === null) return { tone: 'idle' as const, text: copy.status.none };
  if (u.days === 0) return { tone: 'warn' as const, text: copy.status.unused };
  return u.days >= 10 ? { tone: 'ok' as const, text: copy.status.regular } : { tone: 'info' as const, text: copy.status.occasional };
}

function exportCsv(name: string, uses: Use[]) {
  const rows = [['Application', 'Access', 'Last used', 'Source'], ...uses.map((u) => [u.app.name, u.access, u.last, `Sample data: ${u.how}`])];
  const csv = rows.map((r) => r.map((c) => `"${c.replace(/"/g, '""')}"`).join(',')).join('\n');
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
  link.download = `review-${name.toLowerCase().replace(/\s+/g, '-')}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

interface Props {
  person: Person;
  /** The person is looking at their own page: no notes meant for a manager, and no export. */
  own?: boolean;
  search?: ReactNode;
  calendly?: ReactNode;
}

/** One person's sample usage. Makes no requests, so it is safe for an employee's page. */
export function Usage({ person, own = false, search, calendly }: Props) {
  const uses = usesOf(person.id);
  const first = person.name.split(' ')[0];
  const known = uses.filter((u) => u.days !== null);
  const unused = known.filter((u) => u.days === 0);
  const nowhere = known.length > 0 && unused.length === known.length;
  const days = calendarOf(uses, !!person.joined);
  const dates = last30();
  const bars = uses.map((u) => ({
    id: u.app.id,
    name: u.app.name,
    value: u.days,
    text: u.days === null ? copy.status.none : `${u.days} of 30 days`,
    detail: u.days === null ? copy.detail.unknown(u.app.name) : copy.detail.known(u.app.name, u.days, u.last, u.how),
  }));
  const stats = [
    { label: copy.summary.access, value: uses.length },
    { label: copy.summary.used, value: known.length - unused.length },
    { label: copy.summary.unused, value: unused.length, warn: unused.length > 0 },
    { label: copy.summary.unknown, value: uses.length - known.length, note: copy.summary.unknownNote },
  ];
  const meta = own
    ? myUsage.meta(person.name, person.title, person.team, person.email)
    : copy.meta(person.title, person.team, person.manager, person.email);
  const tableTitle = own ? myUsage.apps : copy.table.title(first);
  return (
    <Dashboard>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-center gap-4">
          <span aria-hidden="true" className="inline-flex h-14 w-14 flex-none items-center justify-center rounded-full bg-night text-lg font-bold text-paper">{initials(person.name)}</span>
          <div>
            <h1 className="h1">{own ? myUsage.title : person.name}</h1>
            <p className="small mt-1">{meta}</p>
            <div className="mt-1.5 flex gap-2">
              <Badge tone="idle">{overview.live.sample}</Badge>
              {!own && nowhere && <Badge tone="risk">{copy.inactive}</Badge>}
            </div>
          </div>
        </div>
        {search}
      </div>

      <section aria-label={copy.summary.label} className="panel grid md:grid-cols-4">
        {stats.map((s) => (
          <div key={s.label} className="border-t border-line-2 px-5 py-4 first:border-t-0 md:border-l md:border-t-0 md:first:border-l-0">
            <div className="small">{s.label}</div>
            <div className={`num text-2xl font-bold ${s.warn ? 'text-ochre-ink' : ''}`}>{s.value}</div>
            {s.note && <div className="small">{s.note}</div>}
          </div>
        ))}
      </section>

      {!own && nowhere && <Banner tone="risk" title={copy.inactive}>{copy.inactiveNote}</Banner>}
      {!own && unused.length > 0 && (
        <Banner
          tone="warn"
          title={unused.map((u) => `${u.app.name}: not used in ${u.last.replace(' ago', '')}`).join('; ')}
          icon={<Clock size={20} />}
          actions={<Button variant="secondary" small onClick={() => exportCsv(person.name, unused)}>{copy.export}</Button>}
        >
          {copy.unusedNote(first)}
        </Banner>
      )}
      {!own && person.joined && <Banner tone="info" title={copy.joinedTitle(first, person.joined)}>{copy.joinedNote}</Banner>}

      <div className="flex flex-wrap items-stretch gap-6">
        <section aria-labelledby="days-h" className="panel min-w-0 flex-main px-6 py-5">
          <h2 id="days-h" className="h2">{copy.bars.title}</h2>
          <p className="small mb-3.5 mt-0.5">{copy.bars.note}</p>
          {bars.length ? <BarList label={copy.bars.label} bars={bars} max={30} /> : <StateMessage title={copy.status.none} />}
        </section>
        <section aria-labelledby="cal-h" className="panel min-w-0 flex-side px-6 py-5">
          <h2 id="cal-h" className="h2">{copy.calendar.title}</h2>
          <p className="small mb-3.5 mt-0.5">{copy.calendar.note}</p>
          <ActivityCalendar label={copy.calendar.label(person.name)} days={days} dates={dates} />
        </section>
      </div>

      <section aria-labelledby="tbl-h" className="panel px-6 pb-2 pt-5">
        <h2 id="tbl-h" className="h2 mb-1.5">{tableTitle}</h2>
        <div className="overflow-x-auto">
          <DataTable
            caption={tableTitle}
            rows={uses}
            rowKey={(u) => u.app.id}
            empty={<div className="pb-4"><StateMessage title={copy.status.none} /></div>}
            columns={[
              { key: 'app', header: copy.table.app, render: (u) => <span className="flex items-center gap-2 font-semibold">{u.app.name} <Badge tone="idle">{overview.live.sample}</Badge></span> },
              { key: 'access', header: copy.table.access, render: (u) => u.access },
              { key: 'last', header: copy.table.last, render: (u) => <span className="num">{u.last}</span> },
              { key: 'status', header: copy.table.status, render: (u) => <Badge tone={statusOf(u).tone}>{statusOf(u).text}</Badge> },
              { key: 'how', header: copy.table.how, render: (u) => <span className="small">{u.how}</span> },
            ]}
          />
        </div>
        {calendly}
      </section>
      <p className="small">{copy.footnote}</p>
    </Dashboard>
  );
}
