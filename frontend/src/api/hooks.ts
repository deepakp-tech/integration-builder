import { useCallback, useEffect, useRef, useState } from 'react';

import { errors } from '../copy/common';
import { api, ApiError } from './client';
import type { Job, JobState } from './types';

export const POLL_MS = 1500;
const RETRY_MS = 5000;

/** States that wait for a person, or are over: polling stops there. */
const STOP: JobState[] = [
  'AWAITING_PLAN_APPROVAL', 'AWAITING_RESULTS_APPROVAL', 'READY', 'FAILED', 'NEEDS_SPEC',
  'NEEDS_REVIEW', 'PAUSED_AUTH', 'PAUSED_PERMISSION', 'HELD_FOR_REVIEW',
];

const asApiError = (e: unknown) => (e instanceof ApiError ? e : new ApiError(0, 'internal', errors.unknown));

/** Polls one job. `refresh` reads again now, and resumes polling after an action. */
export function useJob(id: string | null) {
  const [state, setState] = useState<{ id: string; job: Job | null; error: ApiError | null } | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!id) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = async () => {
      try {
        const job = await api.getJob(id);
        if (!live) return;
        setState({ id, job, error: null });
        if (!STOP.includes(job.state)) timer = setTimeout(read, POLL_MS);
      } catch (e) {
        if (!live) return;
        const error = asApiError(e);
        setState((s) => ({ id, job: s?.id === id ? s.job : null, error }));
        if (error.status !== 404) timer = setTimeout(read, RETRY_MS);
      }
    };
    void read();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id, tick]);
  const refresh = useCallback(() => setTick((t) => t + 1), []);
  const mine = state && state.id === id ? state : null;
  return { job: mine?.job ?? null, error: mine?.error ?? null, refresh };
}

/** Loads once per `key`; `null` loads nothing. */
export function useLoad<T>(load: () => Promise<T>, key: string | null) {
  const [state, setState] = useState<{ key: string; data: T | null; error: ApiError | null } | null>(null);
  const [tick, setTick] = useState(0);
  const latest = useRef(load);
  useEffect(() => {
    latest.current = load;
  });
  useEffect(() => {
    if (key === null) return;
    let live = true;
    latest.current().then(
      (data) => live && setState({ key, data, error: null }),
      (e) => live && setState({ key, data: null, error: asApiError(e) }),
    );
    return () => {
      live = false;
    };
  }, [key, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  // while reloading the same thing (keys are "<subject>:<version>"), keep showing the last answer
  const subject = (k: string) => k.split(':')[0];
  const mine = state && key !== null && subject(state.key) === subject(key) ? state : null;
  return { data: mine?.data ?? null, error: mine?.error ?? null, reload };
}

export const UNDO_MS = 6000;

/** Sends after a short delay so it can be undone first. Leaving the screen sends at once:
 *  the person asked for it and didn't take it back. */
export function useDelayedSend(send: () => Promise<unknown>) {
  const [phase, setPhase] = useState<'idle' | 'waiting' | 'sent'>('idle');
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const latest = useRef(send);
  useEffect(() => {
    latest.current = send;
  });
  const flush = useCallback(() => {
    if (timer.current === undefined) return;
    clearTimeout(timer.current);
    timer.current = undefined;
    latest.current().then(
      () => setPhase('sent'),
      (e) => {
        setError(asApiError(e).message);
        setPhase('idle');
      },
    );
  }, []);
  useEffect(() => flush, [flush]);
  const start = () => {
    setError(null);
    setPhase('waiting');
    timer.current = setTimeout(flush, UNDO_MS);
  };
  const undo = () => {
    clearTimeout(timer.current);
    timer.current = undefined;
    setPhase('idle');
  };
  return { phase, error, start, undo, canUndo: phase === 'waiting' };
}
