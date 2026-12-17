import { useState } from 'react';

export interface Bar {
  id: string;
  name: string;
  value: number | null; // null: no data, drawn as an empty dashed track
  text: string;
  detail: string;
}

export function BarList({ label, bars, max }: { label: string; bars: Bar[]; max: number }) {
  const [hi, setHi] = useState<string | null>(null);
  return (
    <>
      <ul aria-label={label} className="flex flex-col gap-1">
        {bars.map((b) => (
          <li key={b.id}>
            <button
              type="button"
              aria-label={b.detail}
              onMouseEnter={() => setHi(b.id)}
              onFocus={() => setHi(b.id)}
              className={`seal-target grid w-full cursor-default grid-cols-bars items-center gap-3 rounded-md px-2 py-1.5 text-left ${hi === b.id ? 'bg-sunken' : ''}`}
            >
              <span className="text-sm font-medium">{b.name}</span>
              <svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true" className="h-2.5 w-full">
                {b.value === null ? (
                  <rect width="100" height="10" fill="none" className="stroke-line" strokeDasharray="3 3" />
                ) : (
                  <>
                    <rect width="100" height="10" className="fill-line-2" />
                    <rect width={(b.value / max) * 100} height="10" className="fill-harbor" />
                  </>
                )}
              </svg>
              <span className={`num text-right text-sm ${b.value ? '' : 'text-ink-3'}`}>{b.text}</span>
            </button>
          </li>
        ))}
      </ul>
      <p role="status" className="small num mt-3 min-h-5">{bars.find((b) => b.id === hi)?.detail ?? ''}</p>
    </>
  );
}
