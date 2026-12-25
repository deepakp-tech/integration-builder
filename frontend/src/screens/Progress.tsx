import { Ban, Check, CheckCircle2, Loader2, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { useJob, useLoad } from '../api/hooks';
import type { Fault, Job, SafetyDemo } from '../api/types';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { FlowHeader } from '../components/FlowHeader';
import { SkeletonRows } from '../components/Skeleton';
import { useToast } from '../components/Toasts';
import { safety, toast } from '../copy/dashboard';
import { errors } from '../copy/common';
import { sampleRun } from '../copy/sample';
import { progress as copy } from '../copy/screens';
import { appName, Dropped, JobStop, keyNoteFor, TechnicalLink } from './shared';

const DONE = ['AWAITING_RESULTS_APPROVAL', 'READY'];
const STOPPED = ['FAILED', 'NEEDS_SPEC', 'NEEDS_REVIEW', 'HELD_FOR_REVIEW', 'PAUSED_AUTH', 'PAUSED_PERMISSION'];
const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour12: false });

function DoneBanner({ job }: { job: Job }) {
  const results = useLoad(() => api.getResults(job.id), job.id);
  const people = results.data?.people;
  const total =
    people && people.members !== null && people.pending_invitations !== null
      ? people.members + people.pending_invitations
      : null;
  const allPassed = !!job.faults?.length && job.faults.every((f) => f.result === 'passed');
  return (
    <Banner
      tone="ok"
      title={allPassed ? copy.passedTitle : copy.finishedTitle}
      icon={<CheckCircle2 size={20} />}
      actions={<Link to={`/jobs/${encodeURIComponent(job.id)}/results`} className={buttonClass('primary', true)}>{copy.review}</Link>}
    >
      {total === null ? copy.finishedBody : copy.found(total)}
    </Banner>
  );
}

function StressTests({ faults, tech }: { faults: Fault[] | null; tech: boolean }) {
  const rows = faults
    ? faults.map((f) => ({ name: f.name, result: f.result as keyof typeof copy.faultState, fault: f }))
    : Object.keys(copy.faults).map((name) => ({ name, result: 'waiting' as const, fault: undefined }));
  const dot = {
    passed: 'border-moss bg-moss',
    failed: 'border-brick bg-brick',
    not_tried: 'border-ink-3 bg-line',
    waiting: 'border-line bg-paper',
  };
  return (
    <section className="panel px-6 py-5" aria-labelledby="st-h">
      <h2 id="st-h" className="h2">{copy.stress}</h2>
      <p className="small mb-3 mt-0.5">{copy.stressNote}</p>
      <ul className="grid grid-cols-2 gap-x-3 gap-y-1.5">
        {rows.map((r) => (
          <li key={r.name} className="py-1.5 text-sm">
            <span className="flex items-center gap-2">
              <span aria-hidden="true" className={`h-2.5 w-2.5 flex-none rounded-full border-2 ${dot[r.result]}`} />
              {copy.faults[r.name] ?? r.fault?.label}
              {r.result === 'failed' || r.result === 'not_tried' ? (
                <span className="small">({copy.faultState[r.result]})</span>
              ) : (
                <span className="sr-only">{copy.faultState[r.result]}</span>
              )}
            </span>
            {tech && r.fault && (
              <span className="mono mt-1 block break-all text-ink-3">
                {r.fault.technical.path}, page {r.fault.technical.page}, {r.fault.technical.status}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Progress() {
  const { id = '' } = useParams();
  const { job, error, refresh } = useJob(id);
  const [tech, setTech] = useState(false);
  // times and requests come from the detail; read it again whenever a step changes
  const signature = job ? job.steps.map((s) => `${s.seq}${s.status}`).join() : null;
  const detail = useLoad(() => api.getDetail(id), tech && signature !== null ? `${id}:${signature}` : null);
  const app = appName(job);
  const done = !!job && DONE.includes(job.state);
  const [attempts, setAttempts] = useState<SafetyDemo[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const notify = useToast();
  const held = job?.state === 'HELD_FOR_REVIEW';
  useEffect(() => {
    if (!held || sessionStorage.getItem(`held-toast:${id}`)) return;
    sessionStorage.setItem(`held-toast:${id}`, '1');
    notify(toast.held);
  }, [held, id, notify]);
  const hasPlan = !!job && !['NEW', 'INGESTING', 'PROFILING', 'VERIFYING', 'NEEDS_SPEC', 'NEEDS_REVIEW'].includes(job.state);
  const tryWrite = async () => {
    setProblem(null);
    try {
      const entry = await api.safetyDemo(id);
      setAttempts((a) => [entry, ...a]);
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : errors.unknown);
    }
  };
  const times = new Map(detail.data?.steps.map((s) => [s.seq, s.started_at]));

  if (error?.status === 404) return <Banner tone="risk" title={error.message} />;
  return (
    <div className="flex flex-col gap-6">
      <FlowHeader stage={done ? (job.state === 'READY' ? 'live' : 'review') : 'test'} title={job?.sample ? sampleRun.progressTitle : copy.title} app={app} keyNote={keyNoteFor(job)} stopped={!!job && STOPPED.includes(job.state)} sample={job?.sample} />
      {error && <Dropped onReconnect={refresh} />}
      {!job && !error && <SkeletonRows label={copy.activity} rows={4} />}
      {job && done && <DoneBanner job={job} />}
      {job?.state === 'AWAITING_PLAN_APPROVAL' && (
        <Banner tone="info" title={copy.planReady} actions={<Link to={`/jobs/${encodeURIComponent(id)}/plan`} className={buttonClass('primary', true)}>{copy.reviewPlan}</Link>} />
      )}
      {job && <JobStop job={job} onResumed={refresh} />}

      {job && (
        <div className="flex flex-wrap items-start gap-6">
          <section className="panel min-w-0 flex-main px-6 py-5" aria-labelledby="act-h">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 id="act-h" className="h2">{copy.activity}</h2>
                <p className="small mt-0.5">{copy.activityNote}</p>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-2 text-sm">
                <input type="checkbox" className="h-4 w-4 accent-harbor" checked={tech} onChange={() => setTech(!tech)} />
                {copy.tech}
              </label>
            </div>
            {hasPlan && (
              <div className="mb-3 flex flex-wrap items-center gap-3">
                <Button variant="secondary" small onClick={tryWrite}>{safety.button}</Button>
                <span className="small">{safety.note}</span>
              </div>
            )}
            {problem && <p className="err" role="alert">{problem}</p>}
            <ol aria-live="polite">
              {attempts.map((a, i) => (
                <li key={attempts.length - i} className="enter flex items-start gap-3 border-t border-line-2 bg-brick-soft px-2.5 py-3 text-brick-ink">
                  <Ban size={18} role="img" aria-label={copy.blocked} className="mt-0.5 flex-none text-brick" />
                  <div className="min-w-0 flex-1 text-sm font-semibold">
                    {a.reason}
                    {tech && (
                      <div className="mono mt-1 break-all font-normal">
                        {a.technical.method} https://{a.technical.host}{a.technical.path}, {copy.blocked.toLowerCase()} ({a.technical.rule}). {safety.never}.
                      </div>
                    )}
                  </div>
                  <time className="small num flex-none">{time(a.at)}</time>
                </li>
              ))}
            </ol>
            {job.steps.length === 0 && <p className="small">{copy.waiting}</p>}
            <ol aria-live="polite">
              {[...job.steps].reverse().map((s) => (
                <li key={s.seq} className="flex items-start gap-3 border-t border-line-2 px-2.5 py-3">
                  {s.status === 'done' ? (
                    <Check size={18} role="img" aria-label={copy.done} className="mt-0.5 flex-none text-moss" />
                  ) : s.status === 'failed' ? (
                    <X size={18} role="img" aria-label={copy.failed} className="mt-0.5 flex-none text-brick" />
                  ) : (
                    <Loader2 size={18} role="img" aria-label={copy.running} className="mt-0.5 flex-none animate-spin text-harbor motion-reduce:animate-none" />
                  )}
                  <div className="min-w-0 flex-1 text-sm">{s.label}</div>
                  {times.has(s.seq) && <time className="small num flex-none">{time(times.get(s.seq)!)}</time>}
                </li>
              ))}
            </ol>
            {tech && (
              <div className="mt-4">
                <h3 className="mb-1 text-sm font-semibold">{copy.requests}</h3>
                {!detail.data?.requests.length && <p className="small">{copy.noRequests}</p>}
                <ol>
                  {detail.data?.requests.map((r, i) => (
                    <li key={i} className={`flex items-start gap-3 border-t border-line-2 px-2.5 py-2 ${r.allowed ? '' : 'bg-brick-soft text-brick-ink'}`}>
                      {r.allowed ? (
                        <Check size={16} role="img" aria-label={copy.allowed} className="mt-0.5 flex-none text-moss" />
                      ) : (
                        <Ban size={16} role="img" aria-label={copy.blocked} className="mt-0.5 flex-none text-brick" />
                      )}
                      <span className="mono min-w-0 flex-1 break-all">
                        {r.technical.method} {r.technical.path}, {r.technical.status}
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
            <div className="mt-3"><TechnicalLink id={id} /></div>
          </section>

          <div className="flex min-w-0 flex-side flex-col gap-6">
            <section className="panel px-6 py-5" aria-labelledby="read-h">
              <h2 id="read-h" className="h2 mb-3.5">{copy.read}</h2>
              {job.reads.length === 0 && <p className="small mb-3">{copy.readEmpty}</p>}
              {job.reads.map((r) => (
                <div key={r.entity} className="mb-3.5">
                  <div className="flex justify-between gap-2 text-sm">
                    <span className="font-medium">{r.label}</span>
                    <span className="num text-ink-3">{copy.readValue(r.records)}</span>
                  </div>
                  <div className={`mt-1.5 h-1.5 rounded-full ${r.records === null ? 'bg-line-2' : done ? 'bg-moss' : 'bg-harbor'}`} />
                </div>
              ))}
              <p className="small">{copy.readNote}</p>
            </section>
            <StressTests faults={job.faults} tech={tech} />
          </div>
        </div>
      )}
    </div>
  );
}
