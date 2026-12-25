import { useReducedMotion } from 'framer-motion';
import { useEffect, useState } from 'react';

import { Badge } from '../../components/Badge';
import { overview } from '../../copy/dashboard';
import { sampleRun } from '../../copy/sample';
import type { Calendly } from '../../dashboard/live';
import { APPS, savingsTotal, WEEKLY_ACTIVE } from '../../sample/portfolio';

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

function Figure({ label, value, note, money, estimate, hero }: { label: string; value: number; note: string; money?: boolean; estimate?: boolean; hero?: boolean }) {
  const shown = useCountUp(value);
  const format = (n: number) => `${money ? '$' : ''}${n.toLocaleString('en-US')}`;
  return (
    <div className={hero ? 'kpi-hero bg-brand px-6 py-5 text-paper' : 'px-6 py-5'}>
      <div className={hero ? 'text-sm font-semibold' : 'small'}>{label}</div>
      <div className={`num font-bold ${hero ? 'text-hero' : 'text-figure'}`}>
        <span aria-hidden="true">{format(shown)}</span>
        <span className="sr-only">{format(value)}</span> {estimate && <Badge tone="warn">{overview.kpis.estimate}</Badge>}
      </div>
      <div className={hero ? 'text-sm' : 'small'}>{note}</div>
    </div>
  );
}

export function Kpis({ calendly }: { calendly: Calendly }) {
  const copy = overview.kpis;
  const sample = calendly.status === 'live' && !!calendly.live.job.sample;
  const live = calendly.status === 'live' && !sample;
  const savings = savingsTotal();
  const connected = APPS.filter((a) => a.people !== null).length + (live ? 1 : 0);
  return (
    <section data-tour="kpis" aria-label={copy.label} className="panel kpis">
      <Figure label={copy.savings} value={savings.monthly} note={copy.savingsNote} money estimate hero />
      <Figure label={copy.connected} value={connected} note={sample ? sampleRun.notCounted : copy.connectedNote(live)} />
      <Figure label={copy.active} value={WEEKLY_ACTIVE[WEEKLY_ACTIVE.length - 1]} note={copy.activeNote} />
      <Figure label={copy.unused} value={savings.seats} note={copy.unusedNote} />
    </section>
  );
}
