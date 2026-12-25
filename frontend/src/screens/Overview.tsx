import { motion, useReducedMotion } from 'framer-motion';
import { ArrowRight } from 'lucide-react';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { AppTile } from '../components/AppTile';
import { Badge } from '../components/Badge';
import { buttonClass } from '../components/Button';
import { Donut } from '../components/charts/Donut';
import { LineChart } from '../components/charts/LineChart';
import { jobPath } from '../components/jobs';
import { SourceBadge } from '../components/SampleRun';
import { Tour } from '../components/Tour';
import { overview as copy } from '../copy/dashboard';
import { sampleRun } from '../copy/sample';
import { useCalendly, type Calendly } from '../dashboard/live';
import { Dashboard } from '../dashboard/SampleBanner';
import { APPS, savingsTotal, usd, WEEKLY_ACTIVE, WEEKS, WITH_ACCESS, type Group } from '../sample/portfolio';
import { AppsTable } from './overview/Apps';
import { AppDrawer } from './overview/Drawer';
import { Kpis } from './overview/Kpis';
import { upcomingRenewals } from './overview/Renewals';
import { rowsFor } from './overview/rows';

function attentionItems(calendly: Calendly) {
  const sample = APPS.filter((a) => a.group === 'attention').map((a) => ({
    id: a.id, name: a.name, text: a.note!, state: a.state, tone: a.tone, action: a.fix!, to: `/?app=${a.id}`, live: false, sampleRun: false,
  }));
  const jobs = calendly.status === 'live' || calendly.status === 'none' ? calendly.jobs : [];
  const live = jobs
    .filter((j) => ['HELD_FOR_REVIEW', 'PAUSED_AUTH', 'PAUSED_PERMISSION'].includes(j.state))
    .slice(0, 3)
    .map((j) => ({
      id: j.id, name: j.app_name.replace(/^./, (c) => c.toUpperCase()), text: j.message,
      state: j.state === 'HELD_FOR_REVIEW' ? 'Held for review' : 'Paused', tone: 'warn' as const, action: 'Open', to: jobPath(j), live: true, sampleRun: !!j.sample,
    }));
  return [...live, ...sample];
}

const COLOUR = { healthy: 'moss', attention: 'ochre', setup: 'ink', engineer: 'harbor' } as const;

export default function Overview() {
  const calendly = useCalendly();
  const still = useReducedMotion();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Group | 'all'>('all');
  const open = params.get('app');
  const mode = params.get('view') === 'people' ? 'people' : 'detail';
  const openApp = (app: string, view?: 'people') => setParams(view ? { app, view } : { app });

  const rows = rowsFor(calendly);
  const items = attentionItems(calendly);
  const sending = rows.filter((r) => (r.source === 'live' && !r.sampleRun) || (r.source === 'sample' && r.people !== null)).length;
  const first = WEEKLY_ACTIVE[0];
  const last = WEEKLY_ACTIVE[WEEKLY_ACTIVE.length - 1];
  const n = (v: number) => v.toLocaleString('en-US');

  const savings = savingsTotal();
  const soon = upcomingRenewals();
  const soonest = soon[0] ? `${soon[0].name} (${copy.renewals.in(soon[0].renewsIn!)})` : '';
  const jobs = calendly.status === 'live' || calendly.status === 'none' ? calendly.jobs : [];
  const liveJobs = jobs.filter((j) => j.state === 'READY' && !j.sample).length;
  const sampleJobs = jobs.filter((j) => j.sample).length;
  const realJobs = jobs.length - sampleJobs;
  const summaryCards = [
    {
      to: '/savings',
      title: copy.summary.savingsTitle,
      body: copy.summary.savingsBody(savings.seats, usd(savings.monthly)),
      link: copy.summary.savingsLink,
      badge: copy.live.sample,
      tour: 'savings',
    },
    {
      to: '/renewals',
      title: copy.summary.renewalsTitle,
      body: copy.summary.renewalsBody(soon.length, soonest),
      link: copy.summary.renewalsLink,
      badge: copy.live.sample,
    },
    {
      to: '/integrations',
      title: copy.summary.integrationsTitle,
      body: [
        ...(realJobs > 0 || sampleJobs === 0 ? [copy.summary.integrationsBody(liveJobs, realJobs)] : []),
        ...(sampleJobs > 0 ? [sampleRun.runs(sampleJobs)] : []),
      ].join(' · '),
      link: copy.summary.integrationsLink,
      badge: null,
    },
  ];

  return (
    <Dashboard>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 className="h1">{copy.title}</h1>
          <p className="lede">{copy.lede(rows.length, sending)}</p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link to="/people" className={buttonClass('secondary')}>{copy.lookUp}</Link>
          <Link data-tour="connect" to="/connect" className={buttonClass('primary')}>{copy.connect}</Link>
        </div>
      </div>

      <Kpis calendly={calendly} />

      <section aria-labelledby="attn" className="raised py-2">
        <div className="flex items-baseline justify-between px-6 pb-2 pt-3.5">
          <h2 id="attn" className="h2">{copy.attention}</h2>
          <span className="small num">{copy.items(items.length)}</span>
        </div>
        <ul>
          {items.map((it) => (
            <li key={it.id} className="flex flex-wrap items-center gap-3.5 border-t border-line-2 px-6 py-3.5">
              <AppTile name={it.name} />
              <div className="min-w-0 flex-main">
                <div className="flex items-center gap-2 font-semibold">
                  {it.name} {it.live ? <SourceBadge sample={it.sampleRun} /> : <Badge tone="idle">{copy.live.sample}</Badge>}
                </div>
                <div className="small">{it.text}</div>
              </div>
              <Badge tone={it.tone}>{it.state}</Badge>
              <Link to={it.to} className={buttonClass('secondary', true)}>{it.action}</Link>
            </li>
          ))}
          {items.length === 0 && <li className="small px-6 py-3">{copy.nothing}</li>}
        </ul>
      </section>

      <div className="flex flex-wrap items-stretch gap-6">
        <section aria-labelledby="trend-h" className="panel min-w-0 flex-main px-6 py-5">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id="trend-h" className="h2">{copy.trend.title}</h2>
            <span className="small">{copy.trend.range}</span>
          </div>
          <p className="small mb-2 mt-0.5">{copy.trend.note(last - first, WITH_ACCESS - last)}</p>
          <LineChart
            label={copy.trend.label}
            values={WEEKLY_ACTIVE}
            names={WEEKS}
            reference={{ value: WITH_ACCESS, label: copy.trend.access(n(WITH_ACCESS)) }}
            describe={(i) => copy.trend.point(WEEKS[i], n(WEEKLY_ACTIVE[i]), Math.round((WEEKLY_ACTIVE[i] / WITH_ACCESS) * 100))}
          />
        </section>
        <section aria-labelledby="mix-h" className="panel min-w-0 flex-side px-6 py-5">
          <h2 id="mix-h" className="h2 mb-3.5">{copy.mix.title(rows.length)}</h2>
          <Donut
            label={copy.mix.label}
            centre={copy.mix.center}
            segments={(['healthy', 'attention', 'setup', 'engineer'] as Group[]).map((g) => ({
              id: g, label: copy.groups[g], value: rows.filter((r) => r.group === g).length, colour: COLOUR[g],
            }))}
            onSelect={(g) => setTab(g as Group)}
          />
          <p className="small mt-3">{copy.mix.hint}</p>
        </section>
      </div>

      <section aria-label={copy.summary.label} className="summary-cards">
        {summaryCards.map((card) => (
          <motion.div
            key={card.to}
            data-tour={card.tour}
            whileHover={still ? undefined : { y: -2 }}
            transition={{ duration: 0.15, ease: [0.2, 0.7, 0.2, 1] }}
            className="panel flex flex-col justify-between gap-3 px-5 py-4"
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <h2 className="h2">{card.title}</h2>
                {card.badge && <Badge tone="idle">{card.badge}</Badge>}
              </div>
              <p className="small num mt-1">{card.body}</p>
            </div>
            <Link to={card.to} className="inline-flex items-center gap-1.5 text-sm font-semibold">
              {card.link} <ArrowRight size={14} aria-hidden="true" />
            </Link>
          </motion.div>
        ))}
      </section>

      <AppsTable rows={rows} tab={tab} onTab={setTab} onOpen={openApp} />

      {open && <AppDrawer id={open} mode={mode} calendly={calendly} onClose={() => setParams({})} />}
      {!open && <Tour />}
    </Dashboard>
  );
}
