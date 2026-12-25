import { X } from 'lucide-react';
import { Link } from 'react-router-dom';

import { AppTile } from '../../components/AppTile';
import { Badge } from '../../components/Badge';
import { buttonClass } from '../../components/Button';
import { Donut } from '../../components/charts/Donut';
import { LineChart } from '../../components/charts/LineChart';
import { Overlay } from '../../components/Overlay';
import { SourceBadge } from '../../components/SampleRun';
import { StateMessage } from '../../components/StateMessage';
import { overview } from '../../copy/dashboard';
import { sampleRun } from '../../copy/sample';
import type { Calendly } from '../../dashboard/live';
import { APPS, appTrend, licences, topUsers, unusedPeople, WEEKS } from '../../sample/portfolio';
import { renewalDate } from './Renewals';

const copy = overview.drawer;

function Head({ name, badge, onClose }: { name: string; badge: 'live' | 'sample' | 'sample-run' | null; onClose: () => void }) {
  return (
    <div className="flex items-center gap-3">
      <AppTile name={name} />
      <h2 className="h2 flex-1">{name}</h2>
      {badge === 'sample' && <Badge tone="idle">{overview.live.sample}</Badge>}
      {(badge === 'live' || badge === 'sample-run') && <SourceBadge sample={badge === 'sample-run'} />}
      <button type="button" className={buttonClass('quiet')} aria-label={copy.close} onClick={onClose}>
        <X size={18} aria-hidden="true" />
      </button>
    </div>
  );
}

const Fact = ({ label, value }: { label: string; value: string | number }) => (
  <div>
    <dt className="small">{label}</dt>
    <dd className="num font-semibold">{value}</dd>
  </div>
);

function CalendlyBody({ calendly, people }: { calendly: Calendly; people: boolean }) {
  if (calendly.status !== 'live') {
    const title =
      calendly.status === 'loading' ? overview.live.loading : calendly.status === 'error' ? overview.live.failed : overview.live.connect;
    return <StateMessage title={title} actions={<Link to="/connect" className={buttonClass('primary', true)}>{overview.connect}</Link>} />;
  }
  const { members, active, results, job } = calendly.live;
  if (people) return <StateMessage title={job.sample ? sampleRun.people : overview.savings.livePeople} />;
  const full = results.run_metadata.coverage === 'full';
  return (
    <>
      <dl className="grid grid-cols-2 gap-4">
        <Fact label={overview.live.members} value={members ?? overview.live.notKnown} />
        <Fact label={`${overview.live.active}${results.usage.is_proxy ? ' (estimate)' : ''}`} value={active ?? overview.live.notKnown} />
        <Fact label={overview.live.coverage} value={full ? overview.live.full : overview.live.partial} />
        <Fact label={copy.renewal} value={copy.noRenewal} />
        <Fact label={copy.status} value={overview.live.state} />
      </dl>
      <StateMessage title={copy.noData}>{job.sample ? sampleRun.noTrend : overview.live.noTrend}</StateMessage>
      <Link to={`/jobs/${encodeURIComponent(job.id)}/results`} className="text-sm font-medium">{job.sample ? sampleRun.open : 'Open the live results'}</Link>
    </>
  );
}

/** One app's detail, or (mode "people") the people behind a savings row. */
export function AppDrawer({ id, mode, calendly, onClose }: { id: string; mode: 'detail' | 'people'; calendly: Calendly; onClose: () => void }) {
  if (id === 'calendly') {
    return (
      <Overlay label="Calendly" variant="drawer" onClose={onClose}>
        <Head name="Calendly" badge={calendly.status !== 'live' ? null : calendly.live.job.sample ? 'sample-run' : 'live'} onClose={onClose} />
        <CalendlyBody calendly={calendly} people={mode === 'people'} />
      </Overlay>
    );
  }
  const app = APPS.find((a) => a.id === id);
  if (!app) return null;
  const label = mode === 'people' ? overview.savings.peopleTitle(app.name) : app.name;
  const date = app.renewsIn === null ? copy.noRenewal : renewalDate(app.renewsIn);
  return (
    <Overlay label={label} variant="drawer" onClose={onClose}>
      <Head name={label} badge="sample" onClose={onClose} />
      {mode === 'people' ? (
        <ul>
          {unusedPeople(app).map((p) => (
            <li key={p.id} className="border-t border-line-2 py-2">
              <Link to={`/people/${p.id}`} className="text-sm font-semibold">{p.name}</Link>
              <div className="small">{p.team}, {p.email}</div>
            </li>
          ))}
        </ul>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-4">
            <Fact label={copy.status} value={app.state} />
            <Fact label={copy.renewal} value={date} />
          </dl>
          {app.people === null ? (
            <StateMessage title={copy.noData}>{copy.noDataNote}</StateMessage>
          ) : (
            <>
              <section>
                <h3 className="mb-2 text-sm font-semibold">{copy.trend}</h3>
                <LineChart label={copy.trendLabel(app.name)} values={appTrend(app)} names={WEEKS} describe={(i) => `Week of ${WEEKS[i]}: ${appTrend(app)[i]} active`} />
              </section>
              <section>
                <h3 className="mb-2 text-sm font-semibold">{copy.licences}</h3>
                <Donut
                  label={copy.licencesLabel(app.name)}
                  centre="seats"
                  segments={licences(app).map((l, i) => ({ id: l.label, label: l.label, value: l.value, colour: (['harbor', 'moss', 'ochre'] as const)[i] }))}
                />
              </section>
              <section>
                <h3 className="mb-1 text-sm font-semibold">{copy.top}</h3>
                <ul>
                  {topUsers(app).map(({ person, days }) => (
                    <li key={person.id} className="flex justify-between gap-3 border-t border-line-2 py-2 text-sm">
                      <Link to={`/people/${person.id}`}>{person.name}</Link>
                      <span className="num text-ink-3">{copy.days(days)}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </>
          )}
        </>
      )}
    </Overlay>
  );
}
