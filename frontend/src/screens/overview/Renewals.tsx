import { useState } from 'react';

import { StateMessage } from '../../components/StateMessage';
import { overview } from '../../copy/dashboard';
import { APPS, type SampleApp } from '../../sample/portfolio';
import { levelOf } from './rows';

const copy = overview.renewals;
const DAY = 86_400_000;

export const renewalDate = (inDays: number) =>
  new Date(Date.now() + inDays * DAY).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

export const renewalHealth = (a: SampleApp) =>
  ({ high: 'good', medium: 'fair', low: 'poor', none: 'poor' } as const)[levelOf(a.people, a.active)];

export const upcomingRenewals = () =>
  APPS.filter((a) => a.renewsIn !== null && a.renewsIn <= 90).sort((a, b) => a.renewsIn! - b.renewsIn!);

const FILL = { good: 'fill-moss', fair: 'fill-ochre', poor: 'fill-brick' };

/** Usage as a shape as well as a colour, for people who can't tell the colours apart. Centred on 0,0. */
function Mark({ health, large }: { health: keyof typeof FILL; large?: boolean }) {
  const shape = { className: FILL[health], transform: large ? 'scale(1.2)' : undefined };
  if (health === 'good') return <circle r="6" {...shape} />;
  if (health === 'fair') return <polygon points="0,-6.5 7,5.5 -7,5.5" {...shape} />;
  return <rect x="-5.5" y="-5.5" width="11" height="11" {...shape} />;
}

export function Renewals({ onOpen }: { onOpen: (id: string) => void }) {
  const [hi, setHi] = useState<string | null>(null);
  const soon = upcomingRenewals();
  const describe = (a: SampleApp) =>
    `${a.name} renews on ${renewalDate(a.renewsIn!)}, ${copy.in(a.renewsIn!)}. ${copy.health[renewalHealth(a)]}: ${a.active} of ${a.people} seats used.`;
  const current = soon.find((a) => a.id === hi);
  return (
    <section aria-labelledby="renew-h" className="panel px-6 py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="renew-h" className="h2">{copy.title}</h2>
        <ul aria-hidden="true" className="flex flex-wrap gap-x-3">
          {(['good', 'fair', 'poor'] as const).map((h) => (
            <li key={h} className="small flex items-center gap-1.5"><svg width="14" height="14" viewBox="-8 -8 16 16"><Mark health={h} /></svg>{copy.health[h]}</li>
          ))}
        </ul>
      </div>
      <p className="small mb-3 mt-0.5">{copy.note}</p>
      {soon.length === 0 ? (
        <StateMessage title={copy.empty} />
      ) : (
        <ul aria-label={copy.label}>
          {soon.map((a) => (
            <li key={a.id}>
              <button
                type="button"
                aria-label={describe(a)}
                onClick={() => onOpen(a.id)}
                onMouseEnter={() => setHi(a.id)}
                onFocus={() => setHi(a.id)}
                className={`seal-target grid w-full grid-cols-timeline-narrow items-center gap-3 rounded-md px-2 py-1 text-left sm:grid-cols-timeline ${hi === a.id ? 'bg-sunken' : ''}`}
              >
                <span className="text-sm font-medium">{a.name}</span>
                <svg width="100%" height="16" aria-hidden="true" className="overflow-visible">
                  <line x1="0" x2="100%" y1="8" y2="8" className="stroke-line-2" strokeWidth="2" />
                  <svg x={`${2 + (a.renewsIn! / 90) * 96}%`} y="8" className="overflow-visible">
                    <Mark health={renewalHealth(a)} large={hi === a.id} />
                  </svg>
                </svg>
                <span className="small num text-right">{copy.in(a.renewsIn!)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p role="status" className="small mt-2 min-h-5">{current ? describe(current) : ''}</p>
    </section>
  );
}
