import { useId } from 'react';

interface BlockProps { x: number; y: number; w: number; h: number; top: string; left: string; right: string }

/** One isometric block. (x, y) is the centre of its top face. */
function Block({ x, y, w, h, top, left, right }: BlockProps) {
  const d = w / 2;
  return (
    <g>
      <ellipse cx={x} cy={y + h + d * 0.62} rx={w * 1.05} ry={d * 0.55} className="fill-ink" opacity="0.1" />
      <path d={`M${x - w} ${y}L${x} ${y + d}V${y + d + h}L${x - w} ${y + h}Z`} className={left} />
      <path d={`M${x + w} ${y}L${x} ${y + d}V${y + d + h}L${x + w} ${y + h}Z`} className={right} />
      <path d={`M${x} ${y - d}L${x + w} ${y}L${x} ${y + d}L${x - w} ${y}Z`} className={top} />
      <path d={`M${x - w} ${y}L${x} ${y + d}L${x + w} ${y}`} fill="none" className="stroke-paper" strokeOpacity="0.55" strokeWidth="1.2" />
    </g>
  );
}

const SHIELD = 'M500 14c12 9 23 11 34 12v26c0 23-15 36-34 44-19-8-34-21-34-44V26c11-1 22-3 34-12z';

function Pipe({ from, to }: { from: number; to: number }) {
  return (
    <g className="stroke-brand-2" strokeLinecap="round">
      <path d={`M${from} 92H${to}`} strokeWidth="7" opacity="0.28" />
      <path d={`M${from} 92H${to}`} strokeWidth="2.5" strokeDasharray="2 9" />
    </g>
  );
}

/** Decorative: app, safety check, inventory. The labels under it say the same thing in words. */
export function ConnectionScene({ app }: { app: string }) {
  const id = useId();
  return (
    <svg viewBox="0 0 1000 170" className="block w-full" aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="var(--accent)" />
          <stop offset="1" stopColor="var(--brand-2)" />
        </linearGradient>
      </defs>
      <Pipe from={150} to={415} />
      <Pipe from={590} to={850} />
      <Block x={80} y={66} w={52} h={44} top="fill-harbor-soft" left="fill-brand-2" right="fill-brand-1" />
      <text x="80" y="76" textAnchor="middle" className="fill-brand-1 text-3xl font-bold" transform="matrix(1 0 0 0.8 0 14)">{app.charAt(0).toUpperCase()}</text>
      <Block x={500} y={104} w={72} h={16} top="fill-harbor-soft" left="fill-line" right="fill-control" />
      <path d={SHIELD} transform="translate(5 4)" className="fill-brand-1" />
      <path d={SHIELD} fill={`url(#${id})`} />
      <path d="M486 54l10 10 19-21" fill="none" className="stroke-paper" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      <Block x={920} y={112} w={54} h={12} top="fill-harbor-soft" left="fill-brand-3" right="fill-brand-1" />
      <Block x={920} y={86} w={54} h={12} top="fill-paper" left="fill-brand-2" right="fill-brand-1" />
      <Block x={920} y={60} w={54} h={12} top="fill-accent" left="fill-brand-2" right="fill-brand-1" />
    </svg>
  );
}
