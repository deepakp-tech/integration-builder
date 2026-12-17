import { useState } from 'react';

export interface Segment {
  id: string;
  label: string;
  value: number;
  colour: 'moss' | 'ochre' | 'ink' | 'harbor';
}

const STROKE = { moss: 'stroke-moss', ochre: 'stroke-ochre', ink: 'stroke-ink-3', harbor: 'stroke-harbor' };
const FILL = { moss: 'bg-moss', ochre: 'bg-ochre', ink: 'bg-ink-3', harbor: 'bg-harbor' };
const R = 58;
const C = 2 * Math.PI * R;

interface Props {
  label: string;
  segments: Segment[];
  centre: string;
  onSelect?: (id: string) => void;
}

export function Donut({ label, segments, centre, onSelect }: Props) {
  const [hi, setHi] = useState<string | null>(null);
  const total = segments.reduce((n, s) => n + s.value, 0);
  const current = segments.find((s) => s.id === hi);
  const starts = segments.map((_, i) => segments.slice(0, i).reduce((n, s) => n + s.value, 0));
  return (
    <div className="flex flex-wrap items-center gap-5">
      <div className="relative h-36 w-36 flex-none">
        <svg viewBox="0 0 150 150" role="img" aria-label={`${label}: ${segments.map((s) => `${s.value} ${s.label}`).join(', ')}`} className="h-full w-full -rotate-90">
          {total > 0 && segments.map((s, i) => (
            <circle
              key={s.id}
              cx="75"
              cy="75"
              r={R}
              fill="none"
              className={STROKE[s.colour]}
              strokeWidth={hi === s.id ? 22 : 18}
              strokeDasharray={`${Math.max((s.value / total) * C - 3, 0)} ${C}`}
              strokeDashoffset={-(starts[i] / total) * C}
              onMouseEnter={() => setHi(s.id)}
              onMouseLeave={() => setHi(null)}
            />
          ))}
        </svg>
        <div aria-hidden="true" className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <div className="num text-2xl font-bold leading-none">{current ? current.value : total}</div>
          <div className="small max-w-20">{current ? current.label : centre}</div>
        </div>
      </div>
      <ul className="flex flex-side flex-col gap-1">
        {segments.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              className={`seal-target flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left ${hi === s.id ? 'bg-sunken' : ''}`}
              onMouseEnter={() => setHi(s.id)}
              onMouseLeave={() => setHi(null)}
              onFocus={() => setHi(s.id)}
              onBlur={() => setHi(null)}
              onClick={() => onSelect?.(s.id)}
            >
              <span aria-hidden="true" className={`h-2.5 w-2.5 flex-none rounded-sm ${FILL[s.colour]}`} />
              <span className="flex-1 text-sm">{s.label}</span>
              <span className="num font-semibold">{s.value}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
