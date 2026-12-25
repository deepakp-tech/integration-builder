import { useState } from 'react';
import { Link } from 'react-router-dom';

import { AppTile } from '../../components/AppTile';
import { Badge } from '../../components/Badge';
import { Button, buttonClass } from '../../components/Button';
import { ConnectionLine, type LineState } from '../../components/ConnectionLine';
import { SourceBadge } from '../../components/SampleRun';
import { Skeleton } from '../../components/Skeleton';
import { StateMessage } from '../../components/StateMessage';
import { overview } from '../../copy/dashboard';
import { DEPARTMENTS, type Department, type Group } from '../../sample/portfolio';
import type { Level, Row } from './rows';

const copy = overview.apps;
const GROUPS: Group[] = ['healthy', 'attention', 'setup', 'engineer'];
const LEVELS: Level[] = ['high', 'medium', 'low', 'none'];

function line(row: Row): { nodes: [LineState, LineState, LineState]; wires: [LineState, LineState] } {
  if (row.people === null && row.source !== 'live') return { nodes: ['', '', ''], wires: ['', ''] };
  const end: LineState = row.group === 'attention' ? 'warn' : 'ok';
  return { nodes: ['ok', 'ok', end], wires: ['ok', end] };
}

function Chips<T extends string>({ label, options, value, onPick, name }: { label: string; options: T[]; value: T | null; onPick: (v: T | null) => void; name: (v: T) => string }) {
  return (
    <div role="group" aria-label={label} className="tabs items-center">
      <span className="small mr-1">{label}</span>
      {options.map((o) => (
        <button key={o} type="button" aria-pressed={value === o} onClick={() => onPick(value === o ? null : o)} className={`seal-target h-7 rounded-full border px-3 text-xs font-semibold ${value === o ? 'border-ink bg-ink text-paper' : 'border-line bg-paper text-ink-2'}`}>
          {name(o)}
        </button>
      ))}
    </div>
  );
}

function Usage({ row }: { row: Row }) {
  if (row.source === 'loading') return <Skeleton className="h-3.5 w-24" />;
  if (row.source === 'connect') return <Link to="/connect" className="text-sm">{overview.live.connect}</Link>;
  if (row.source === 'error') return <span className="small">{overview.live.failed}</span>;
  if (row.people === null || row.active === null) {
    return <span className="small">{row.source === 'live' ? overview.live.notKnown : copy.noData}</span>;
  }
  return (
    <>
      <div className="flex items-center justify-end gap-2.5">
        <span className="num">{row.active}</span>
        <svg width="64" height="6" aria-hidden="true">
          <rect width="64" height="6" rx="3" className="fill-line-2" />
          <rect width={(row.active / Math.max(1, row.people)) * 64} height="6" rx="3" className="fill-harbor" />
        </svg>
      </div>
      {row.estimated && <div className="small">{copy.estimated}</div>}
    </>
  );
}

interface Props {
  rows: Row[];
  tab: Group | 'all';
  onTab: (t: Group | 'all') => void;
  onOpen: (id: string) => void;
}

export function AppsTable({ rows, tab, onTab, onOpen }: Props) {
  const [q, setQ] = useState('');
  const [team, setTeam] = useState<Department | null>(null);
  const [level, setLevel] = useState<Level | null>(null);
  const inTab = rows.filter((r) => tab === 'all' || r.group === tab);
  const shown = inTab.filter(
    (r) =>
      r.name.toLowerCase().includes(q.trim().toLowerCase()) &&
      (!team || r.teams.includes(team)) &&
      (!level || r.level === level),
  );
  const clear = () => {
    setQ('');
    setTeam(null);
    setLevel(null);
  };
  const tabs: (Group | 'all')[] = ['all', ...GROUPS];
  return (
    <section data-tour="apps" id="apps" aria-labelledby="apps-h" className="panel px-6 pb-2 pt-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="apps-h" className="h2">{copy.title}</h2>
        <div className="flex flex-wrap items-center gap-3">
          <div role="tablist" aria-label={copy.tabs} className="tabs rounded-md bg-sunken p-1">
            {tabs.map((t) => (
              <button key={t} type="button" role="tab" className="tab" aria-selected={tab === t} onClick={() => onTab(t)}>
                {t === 'all' ? copy.all : overview.groups[t]}{' '}
                <span className="num opacity-75">{t === 'all' ? rows.length : rows.filter((r) => r.group === t).length}</span>
              </button>
            ))}
          </div>
          <input className="input !h-10 !w-52" type="search" aria-label={copy.searchLabel} placeholder={copy.search} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>
      <div className="mb-3 flex flex-wrap gap-x-6 gap-y-2">
        <Chips label={copy.department} options={DEPARTMENTS} value={team} onPick={setTeam} name={(d) => d} />
        <Chips label={copy.usage} options={LEVELS} value={level} onPick={setLevel} name={(l) => copy.levels[l]} />
      </div>
      {shown.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="table">
            <caption className="sr-only">{copy.title}</caption>
            <thead>
              <tr>
                <th scope="col">{copy.columns.app}</th>
                <th scope="col">{copy.columns.connection}</th>
                <th scope="col" className="!text-right">{copy.columns.people}</th>
                <th scope="col" className="!text-right">{copy.columns.active}</th>
                <th scope="col">{copy.columns.updated}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} data-app={r.id} className="cursor-pointer" onClick={() => onOpen(r.id)}>
                  <td>
                    <div className="flex items-center gap-3">
                      <AppTile name={r.name} />
                      <div>
                        <button type="button" className="seal-target rounded-sm text-left font-semibold" onClick={(e) => { e.stopPropagation(); onOpen(r.id); }}>{r.name}</button>
                        <div className="small flex items-center gap-2">
                          {r.kind}
                          {r.source === 'sample' && <Badge tone="idle">{overview.live.sample}</Badge>}
                          {r.source === 'live' && <SourceBadge sample={r.sampleRun} />}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div className="flex items-center gap-3">
                      <div className="w-16"><ConnectionLine {...line(r)} /></div>
                      <Badge tone={r.tone}>{r.state}</Badge>
                    </div>
                  </td>
                  <td className="num text-right">{r.people ?? (r.source === 'sample' ? 'Not yet' : '')}</td>
                  <td className="min-w-36 text-right" onClick={(e) => r.source === 'connect' && e.stopPropagation()}><Usage row={r} /></td>
                  <td className="small">{r.updated}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div role="status" className="py-6">
          <StateMessage title={copy.empty(q.trim())} actions={<><Button variant="secondary" small onClick={clear}>{copy.clear}</Button><Link to="/connect" className={buttonClass('primary', true)}>{overview.connect}</Link></>}>
            {copy.emptyNote}
          </StateMessage>
        </div>
      )}
      <p className="small my-3">{shown.length ? copy.showing(shown.length, inTab.length) : ''}</p>
    </section>
  );
}
