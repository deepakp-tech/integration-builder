import { useId, useState } from 'react';

interface Props {
  label: string;
  values: number[];
  names: string[];
  describe: (i: number) => string;
  reference?: { value: number; label: string };
}

const W = 640;
const H = 220;
const [left, right, top, bottom] = [44, 628, 12, 192];

/** Weekly values with a detail on hover or focus, and the same numbers as a hidden table. */
export function LineChart({ label, values, names, describe, reference }: Props) {
  const [hi, setHi] = useState<number | null>(null);
  const fill = useId();
  const all = reference ? [...values, reference.value] : values;
  const min = Math.floor(Math.min(...all) * 0.9);
  const max = Math.ceil(Math.max(...all) * 1.02) || 1;
  const x = (i: number) => left + (i * (right - left)) / Math.max(1, values.length - 1);
  const y = (v: number) => bottom - ((v - min) / (max - min || 1)) * (bottom - top);
  const line = values.map((v, i) => `${i ? 'L' : 'M'}${x(i)} ${y(v)}`).join(' ');
  const ticks = [0, 1, 2, 3].map((t) => Math.round(min + ((max - min) * t) / 3));
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="group" aria-label={label} className="block overflow-visible">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={left} x2={right} y1={y(t)} y2={y(t)} className="stroke-line-2" />
            <text x={left - 8} y={y(t) + 4} textAnchor="end" className="fill-ink-3 text-xs">{t.toLocaleString('en-US')}</text>
          </g>
        ))}
        {reference && (
          <g>
            <line x1={left} x2={right} y1={y(reference.value)} y2={y(reference.value)} className="stroke-ink-3" strokeDasharray="4 4" />
            <text x={right} y={y(reference.value) - 6} textAnchor="end" className="fill-ink-2 text-xs">{reference.label}</text>
          </g>
        )}
        <defs>
          <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
            <stop stopColor="var(--harbor)" stopOpacity="0.3" />
            <stop offset="1" stopColor="var(--harbor)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {values.length > 1 && <path d={`${line} L${right} ${bottom} L${left} ${bottom} Z`} fill={`url(#${fill})`} />}
        <path d={line} fill="none" className="stroke-harbor" strokeWidth="2" strokeLinejoin="round" />
        {values.map((v, i) => (
          <circle
            key={i}
            cx={x(i)}
            cy={y(v)}
            r={i === hi ? 6 : 4}
            tabIndex={0}
            role="img"
            aria-label={describe(i)}
            className="fill-harbor stroke-paper outline-none focus:stroke-harbor-soft"
            strokeWidth="2"
            onMouseEnter={() => setHi(i)}
            onMouseLeave={() => setHi(null)}
            onFocus={() => setHi(i)}
            onBlur={() => setHi(null)}
          />
        ))}
        {[0, Math.floor(values.length / 3), Math.floor((2 * values.length) / 3), values.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 8} textAnchor="middle" className="fill-ink-3 text-xs">{names[i]}</text>
        ))}
      </svg>
      <p role="status" className="small num min-h-5">{hi === null ? '' : describe(hi)}</p>
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>
          {values.map((v, i) => (
            <tr key={i}><th scope="row">{names[i]}</th><td>{v}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
