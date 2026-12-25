import { useState } from 'react';
import { Link } from 'react-router-dom';

import { AppTile } from '../../components/AppTile';
import { Badge } from '../../components/Badge';
import { Button, buttonClass } from '../../components/Button';
import { SourceBadge } from '../../components/SampleRun';
import { overview } from '../../copy/dashboard';
import type { Calendly } from '../../dashboard/live';
import { APPS, unusedSeats } from '../../sample/portfolio';

const TOP = 5;

function CalendlyLine({ calendly, onReview }: { calendly: Calendly; onReview: () => void }) {
  const copy = overview.savings;
  const live = calendly.status === 'live' ? calendly.live : null;
  const text =
    calendly.status === 'loading' ? overview.live.loading
    : calendly.status === 'error' ? overview.live.failed
    : !live ? copy.calendlyConnect
    : live.unused === null ? copy.calendlyUnknown
    : live.unused === 0 ? copy.calendlyNone
    : copy.liveRow(live.unused);
  return (
    <li className="flex flex-wrap items-center gap-3 border-t border-line-2 py-3" data-app="calendly">
      <AppTile name="Calendly" />
      <div className="min-w-0 flex-main">
        <div className="flex items-center gap-2 font-semibold">Calendly {live && <SourceBadge sample={live.job.sample} />}</div>
        <div className="small">{text}</div>
      </div>
      {calendly.status === 'none' && <Link to="/connect" className={buttonClass('secondary', true)}>{overview.connect}</Link>}
      {live && !!live.unused && <Button variant="secondary" small aria-label={copy.reviewName('Calendly')} onClick={onReview}>{copy.review}</Button>}
    </li>
  );
}

export function Savings({ calendly, onReview }: { calendly: Calendly; onReview: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const copy = overview.savings;
  const rows = APPS.filter((a) => unusedSeats(a) > 0).sort((a, b) => unusedSeats(b) * b.price - unusedSeats(a) * a.price);
  return (
    <section data-tour="savings" aria-labelledby="save-h" className="panel px-6 py-5">
      <h2 id="save-h" className="h2">{copy.title}</h2>
      <p className="small mb-2 mt-0.5">{copy.note}</p>
      <ul>
        <CalendlyLine calendly={calendly} onReview={() => onReview('calendly')} />
        {rows.slice(0, all ? rows.length : TOP).map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-3 border-t border-line-2 py-3">
            <AppTile name={a.name} />
            <div className="min-w-0 flex-main">
              <div className="flex items-center gap-2 font-semibold">{a.name} <Badge tone="idle">{overview.live.sample}</Badge></div>
              <div className="small num">{copy.row(unusedSeats(a), `$${(unusedSeats(a) * a.price).toLocaleString('en-US')}`)} <span className="text-ochre-ink">({overview.kpis.estimate})</span></div>
            </div>
            <Button variant="secondary" small aria-label={copy.reviewName(a.name)} onClick={() => onReview(a.id)}>{copy.review}</Button>
          </li>
        ))}
      </ul>
      {rows.length > TOP && (
        <Button variant="quiet" className="!pl-0" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `Show all ${rows.length}`}
        </Button>
      )}
    </section>
  );
}
