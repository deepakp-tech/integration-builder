import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { buttonClass } from '../components/Button';
import { SourceBadge } from '../components/SampleRun';
import { StateMessage } from '../components/StateMessage';
import { overview, person as copy, placeholderPerson } from '../copy/dashboard';
import { useCalendly } from '../dashboard/live';
import { Dashboard } from '../dashboard/SampleBanner';
import { findPerson, PEOPLE } from '../sample/portfolio';
import { initials, Usage } from './person/Usage';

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
  return (
    <Usage
      person={person}
      search={<Search />}
      calendly={
        <p className="small flex items-center gap-2 py-3" data-app="calendly">
          <strong>Calendly:</strong>
          {calendly.status === 'live' ? (
            <><SourceBadge sample={calendly.live.job.sample} />{copy.calendlyLive}</>
          ) : calendly.status === 'none' ? (
            <Link to="/connect">{overview.live.connect}</Link>
          ) : calendly.status === 'error' ? overview.live.failed : overview.live.loading}
        </p>
      }
    />
  );
}
