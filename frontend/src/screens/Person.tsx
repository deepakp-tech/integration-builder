import { Clock } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { ActivityCalendar } from '../components/charts/ActivityCalendar';
import { BarList } from '../components/charts/BarList';
import { DataTable } from '../components/DataTable';
import { StateMessage } from '../components/StateMessage';
import { overview, person as copy, placeholderPerson } from '../copy/dashboard';
import { useCalendly } from '../dashboard/live';
import { Dashboard } from '../dashboard/SampleBanner';
import { calendarOf, findPerson, PEOPLE, usesOf, type Use } from '../sample/portfolio';

const TODAY = Date.now();
const last30 = () =>
  Array.from({ length: 30 }, (_, i) => new Date(TODAY - (29 - i) * 86_400_000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }));
const initials = (name: string) => name.split(' ').map((w) => w[0]).join('');

function Search() {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const q = query.trim().toLowerCase();
  const matches = PEOPLE.filter((p) => !q || p.name.toLowerCase().includes(q) || p.email.includes(q)).slice(0, 6);
  const pick = (id: string | undefined) => {
    if (!id) return;
    setQuery('');
    setOpen(false);
    navigate(`/people/${id}`);
  };
  return (
    <div className="relative w-tip max-w-full">
      <label htmlFor="find" className="label">{copy.find}</label>
      <input
        id="find"
        className="input"
        type="search"
        role="combobox"
        aria-expanded={open}
        aria-controls="people-list"
        aria-activedescendant={open && matches[active] ? `person-${matches[active].id}` : undefined}
        autoComplete="off"
        placeholder={copy.placeholder}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            const step = e.key === 'ArrowDown' ? 1 : -1;
            setActive((a) => (a + step + matches.length) % Math.max(1, matches.length));
          }
          if (e.key === 'Enter') pick(matches[active]?.id);
          if (e.key === 'Escape') setOpen(false);
        }}
      />
      {open && (
        <ul id="people-list" role="listbox" aria-label={copy.find} className="raised enter absolute left-0 right-0 top-full z-10 mt-1 p-1.5">
          {matches.map((p, i) => (
            <li
              key={p.id}
              id={`person-${p.id}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(p.id)}
              className={`flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 ${i === active ? 'bg-harbor-soft' : ''}`}
            >
              <span aria-hidden="true" className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-harbor-soft text-xs font-bold text-harbor-2">{initials(p.name)}</span>
              <span>
                <span className="block text-sm font-semibold">{p.name}</span>
                <span className="small">{p.title}, {p.team}</span>
              </span>
            </li>
          ))}
          {matches.length === 0 && <li className="small p-2.5">{copy.noMatch(query)}</li>}
        </ul>
      )}
    </div>
  );
}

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

export default function Person() {
  const { id = 'mei' } = useParams();
  const calendly = useCalendly();
  const person = findPerson(id);
  if (!person) {
    return (
      <Dashboard>
        <StateMessage title={placeholderPerson} actions={<Link to="/people" className={buttonClass('secondary', true)}>{copy.find}</Link>} />
      </Dashboard>
    );
  }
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
  return (
    <Dashboard>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-center gap-4">
          <span aria-hidden="true" className="inline-flex h-14 w-14 items-center justify-center rounded-full bg-night text-lg font-bold text-paper">{initials(person.name)}</span>
          <div>
            <h1 className="h1">{person.name}</h1>
            <p className="small mt-1">{copy.meta(person.title, person.team, person.manager, person.email)}</p>
            <div className="mt-1.5 flex gap-2">
              <Badge tone="idle">{overview.live.sample}</Badge>
              {nowhere && <Badge tone="risk">{copy.inactive}</Badge>}
            </div>
          </div>
        </div>
        <Search />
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

      {nowhere && <Banner tone="risk" title={copy.inactive}>{copy.inactiveNote}</Banner>}
      {unused.length > 0 && (
        <Banner
          tone="warn"
          title={unused.map((u) => `${u.app.name}: not used in ${u.last.replace(' ago', '')}`).join('; ')}
          icon={<Clock size={20} />}
          actions={<Button variant="secondary" small onClick={() => exportCsv(person.name, unused)}>{copy.export}</Button>}
        >
          {copy.unusedNote(first)}
        </Banner>
      )}
      {person.joined && <Banner tone="info" title={copy.joinedTitle(first, person.joined)}>{copy.joinedNote}</Banner>}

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
        <h2 id="tbl-h" className="h2 mb-1.5">{copy.table.title(first)}</h2>
        <div className="overflow-x-auto">
          <DataTable
            caption={copy.table.title(first)}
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
        <p className="small flex items-center gap-2 py-3" data-app="calendly">
          <strong>Calendly:</strong>
          {calendly.status === 'live' ? (
            <><Badge tone="ok">{overview.live.badge}</Badge>{copy.calendlyLive}</>
          ) : calendly.status === 'none' ? (
            <Link to="/connect">{overview.live.connect}</Link>
          ) : calendly.status === 'error' ? overview.live.failed : overview.live.loading}
        </p>
      </section>
      <p className="small">{copy.footnote}</p>
    </Dashboard>
  );
}
