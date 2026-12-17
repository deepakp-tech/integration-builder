import { useState } from 'react';

import { person as copy } from '../../copy/dashboard';

const shade = (n: number) => (n === 0 ? 'fill-sunken stroke-line-2' : 'fill-harbor');
const strength = (n: number) => (n === 0 ? 1 : n <= 2 ? 0.3 : n <= 4 ? 0.6 : 1);

/** Apps used per day, oldest first. */
export function ActivityCalendar({ label, days, dates }: { label: string; days: number[]; dates: string[] }) {
  const [hi, setHi] = useState<number | null>(null);
  const rows = Math.ceil(days.length / 7);
  return (
    <>
      <svg viewBox={`0 0 280 ${rows * 40}`} role="group" aria-label={label} className="block w-full max-w-calendar">
        {days.map((n, i) => (
          <rect
            key={i}
            x={(i % 7) * 40 + 2}
            y={Math.floor(i / 7) * 40 + 2}
            width="36"
            height="36"
            rx="4"
            tabIndex={0}
            role="img"
            aria-label={`${dates[i]}: ${copy.calendar.apps(n)}`}
            className={`${shade(n)} outline-none focus:stroke-ink`}
            fillOpacity={strength(n)}
            onMouseEnter={() => setHi(i)}
            onFocus={() => setHi(i)}
          />
        ))}
      </svg>
      <p role="status" className="small num min-h-5">{hi === null ? '' : `${dates[hi]}: ${copy.calendar.apps(days[hi])}`}</p>
      <div aria-hidden="true" className="mt-2 flex items-center gap-1.5 text-xs text-ink-3">
        <span>{copy.calendar.none}</span>
        {[0, 2, 4, 5].map((n) => (
          <svg key={n} width="14" height="14"><rect width="14" height="14" rx="3" className={shade(n)} fillOpacity={strength(n)} /></svg>
        ))}
        <span>{copy.calendar.many}</span>
      </div>
    </>
  );
}
