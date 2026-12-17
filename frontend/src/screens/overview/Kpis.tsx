import { useReducedMotion } from 'framer-motion';
import { useEffect, useState } from 'react';

import { Badge } from '../../components/Badge';
import { overview } from '../../copy/dashboard';
import type { Calendly } from '../../dashboard/live';
import { APPS, unusedSeats, WEEKLY_ACTIVE } from '../../sample/portfolio';

const DURATION = 700;

function useCountUp(target: number) {
  const still = useReducedMotion() || typeof requestAnimationFrame === 'undefined';
  const [value, setValue] = useState(0);
  useEffect(() => {
    if (still) return;
    let frame = 0;
    let start: number | undefined;
    const tick = (now: number) => {
      start ??= now;
      const t = Math.min(1, (now - start) / DURATION);
      setValue(Math.round(target * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    // Frames can be paused (hidden tab); a half-counted figure must not stay on screen.
    const settle = setTimeout(() => setValue(target), DURATION + 100);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(settle);
    };
  }, [target, still]);
  return still ? target : value;
}

function Figure({ label, value, note, money, estimate }: { label: string; value: number; note: string; money?: boolean; estimate?: boolean }) {
  const shown = useCountUp(value);
  const format = (n: number) => `${money ? '$' : ''}${n.toLocaleString('en-US')}`;
  return (
    <div className="border-l border-line-2 px-5 py-4 first:border-l-0">
      <div className="small">{label}</div>
      <div className="num text-2xl font-bold">
        <span aria-hidden="true">{format(shown)}</span>
        <span className="sr-only">{format(value)}</span> {estimate && <Badge tone="warn">{overview.kpis.estimate}</Badge>}
      </div>
      <div className="small">{note}</div>
    </div>
  );
}

export function Kpis({ calendly }: { calendly: Calendly }) {
  const copy = overview.kpis;
  const live = calendly.status === 'live';
  const connected = APPS.filter((a) => a.people !== null).length + (live ? 1 : 0);
  return (
    <section data-tour="kpis" aria-label={copy.label} className="panel grid grid-cols-4">
      <Figure label={copy.connected} value={connected} note={copy.connectedNote(live)} />
      <Figure label={copy.active} value={WEEKLY_ACTIVE[WEEKLY_ACTIVE.length - 1]} note={copy.activeNote} />
      <Figure label={copy.unused} value={APPS.reduce((n, a) => n + unusedSeats(a), 0)} note={copy.unusedNote} />
      <Figure label={copy.savings} value={APPS.reduce((n, a) => n + unusedSeats(a) * a.price, 0)} note={copy.savingsNote} money estimate />
    </section>
  );
}
