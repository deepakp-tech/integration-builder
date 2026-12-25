import { useEffect, useRef, useState } from 'react';

import { tour as copy } from '../copy/dashboard';
import { Button } from './Button';

const KEY = 'tour-done';

const seen = () => {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false; // storage blocked: show it; Skip still closes it for this visit
  }
};
const remember = () => {
  try {
    localStorage.setItem(KEY, '1');
  } catch {
    // nothing to do: it will show again next time
  }
};

/** Four tips, each outlining the part of the page it is about. */
export function Tour() {
  const [step, setStep] = useState<number | null>(() => (seen() ? null : 0));
  const next = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (step === null) return;
    const target = document.querySelector(`[data-tour="${copy.steps[step].target}"]`);
    target?.classList.add('tour-target');
    target?.scrollIntoView?.({ block: 'nearest' });
    next.current?.querySelector<HTMLButtonElement>('[data-next]')?.focus({ preventScroll: true });
    return () => target?.classList.remove('tour-target');
  }, [step]);
  if (step === null) return null;
  const finish = () => {
    remember();
    setStep(null);
  };
  const s = copy.steps[step];
  const last = step === copy.steps.length - 1;
  return (
    <div
      ref={next}
      role="dialog"
      aria-label={copy.label}
      onKeyDown={(e) => e.key === 'Escape' && finish()}
      className="tour-card enter fixed bottom-6 left-64 z-10 w-tip rounded-lg bg-paper p-4 shadow-lift"
    >
      <p className="small num">{copy.count(step + 1, copy.steps.length)}</p>
      <p className="font-semibold">{s.title}</p>
      <p className="small">{s.body}</p>
      <div className="mt-3 flex justify-between gap-2">
        <Button variant="quiet" className="!pl-0" onClick={finish}>{copy.skip}</Button>
        <Button small data-next onClick={() => (last ? finish() : setStep(step + 1))}>{last ? copy.done : copy.next}</Button>
      </div>
    </div>
  );
}
