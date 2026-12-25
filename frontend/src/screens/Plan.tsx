import { CalendarDays, ChevronRight, Lock, ShieldCheck, Users } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { useDelayedSend, useJob, useLoad } from '../api/hooks';
import type { JobStep } from '../api/types';
import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { FlowHeader } from '../components/FlowHeader';
import { SealedApproval } from '../components/SealedApproval';
import { SkeletonRows } from '../components/Skeleton';
import { useToast } from '../components/Toasts';
import { errors } from '../copy/common';
import { toast } from '../copy/dashboard';
import { plan as copy, progress } from '../copy/screens';
import { appName, Dropped, EscalationBanner, JobStop, keyNoteFor, memory, TechnicalLink } from './shared';

/** The AI's own plan passed the check. A backup plan also follows an AI step, so rule that out first. */
function writtenByAi(steps: JobStep[]): boolean {
  const done = (name: string) => steps.some((s) => s.name === name && s.status === 'done');
  return !steps.some((s) => s.name === 'backup' || s.name === 'reusing') && done('profiling') && done('verifying');
}

export default function Plan() {
  const { id = '' } = useParams();
  const { job, error: jobError, refresh } = useJob(id);
  // the plan exists once the job reaches approval; reload it if the job moves
  const plan = useLoad(() => api.getPlan(id), job ? `${id}:${job.state}` : null);
  const [tech, setTech] = useState(false);
  const notify = useToast();
  const [approving, setApproving] = useState(false);
  const [approved, setApproved] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const escalate = useDelayedSend(async () => {
    await api.decidePlan(id, 'reject', plan.data!.content_hash, 'send_to_engineer');
    memory.setEscalated(id);
    refresh();
  });

  const app = appName(job);
  const data = plan.data;
  const waiting = job?.state === 'AWAITING_PLAN_APPROVAL';
  const sealed = approved || (!!job && !waiting && job.state !== 'FAILED' && !!data);
  const sent = escalate.phase !== 'idle' || memory.escalated(id);

  const approve = async () => {
    setApproving(true);
    setProblem(null);
    try {
      await api.decidePlan(id, 'approve', data!.content_hash);
      setApproved(true);
      notify(toast.planSealed);
      refresh();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : errors.unknown);
      plan.reload();
    } finally {
      setApproving(false);
    }
  };

  const progressPath = `/jobs/${encodeURIComponent(id)}/progress`;
  return (
    <div className="flex flex-col gap-6">
      <FlowHeader stage="plan" title={copy.title} app={app} keyNote={keyNoteFor(job)} sample={job?.sample} />
      {jobError && (jobError.status === 404 ? <Banner tone="risk" title={jobError.message} /> : <Dropped onReconnect={refresh} />)}
      {!data && job && <JobStop job={job} onResumed={refresh} />}
      {!data && job && plan.error && ['NEW', 'INGESTING', 'PROFILING', 'VERIFYING'].includes(job.state) && (
        <Banner tone="info" title={job.message} actions={<Link to={progressPath} className={buttonClass('secondary', true)}>{progress.activity}</Link>}>
          {job.next_step}
        </Banner>
      )}
      {plan.error && plan.error.status !== 409 && <Banner tone="risk" title={plan.error.message} />}
      {!data && !plan.error && !jobError && <SkeletonRows label={copy.loading} rows={4} />}

      {data && (
        <section className="raised max-w-plan p-7" aria-labelledby="plan-h">
          <h2 id="plan-h" className="h2">{copy.heading(app)}</h2>
          <p className="lede mt-1">{copy.lede}</p>
          {job && writtenByAi(job.steps) && <p className="small mt-1">{copy.byAi(app)}</p>}
          {data.notice && <div className="mt-4"><Banner tone="info" title={data.notice} /></div>}
          <ul className="my-5 border-t border-line-2">
            {data.entities.map((e) => (
              <li key={e.name} className="flex gap-3.5 border-b border-line-2 py-3.5">
                <span aria-hidden="true" className="mt-0.5 flex-none text-harbor">
                  {/people/i.test(e.reads) ? <Users size={20} /> : <CalendarDays size={20} />}
                </span>
                <div>
                  <div className="font-semibold">{e.label}</div>
                  <div className="small">{/invit/i.test(e.name) ? copy.invitationReads : e.reads}</div>
                </div>
              </li>
            ))}
          </ul>
          {data.limits.map((l) => <p key={l} className="small mb-2">{l}</p>)}
          <Banner tone="ok" title={copy.promise(app)} icon={<Lock size={20} />}>{copy.promiseRest}</Banner>

          <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
            <Button variant="quiet" className="!pl-0" aria-expanded={tech} aria-controls="adv" onClick={() => setTech(!tech)}>
              <ChevronRight size={14} aria-hidden="true" className={`transition-transform duration-1 motion-reduce:transition-none ${tech ? 'rotate-90' : ''}`} />
              {copy.tech}
            </Button>
            <TechnicalLink id={id} />
          </div>
          {tech && (
            <div id="adv" className="enter mt-2 overflow-x-auto rounded-md border border-line-2">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">{copy.columns.method}</th>
                    <th scope="col">{copy.columns.path}</th>
                    <th scope="col">{copy.columns.check}</th>
                  </tr>
                </thead>
                <tbody className="mono">
                  {data.entities.map((e) => (
                    <tr key={e.name}>
                      <td>{e.technical.method}</td>
                      <td>{e.technical.path}</td>
                      <td><Badge tone="ok">{copy.verified}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div aria-live="polite" className="mt-5 flex flex-col gap-3 border-t border-line-2 pt-5">
            {(problem || escalate.error) && <Banner tone="risk" title={problem ?? escalate.error!} />}
            {sent ? (
              <EscalationBanner onUndo={escalate.canUndo ? escalate.undo : undefined} />
            ) : sealed ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="seal banner bn-ok" role="status">
                  <ShieldCheck size={20} aria-hidden="true" className="flex-none" />
                  <div>
                    <div className="font-semibold">{copy.approvedTitle}</div>
                    <div className="text-sm">{copy.approvedBody}</div>
                  </div>
                </div>
                <Link to={progressPath} className={buttonClass('primary')}>{copy.watch}</Link>
              </div>
            ) : waiting ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <Button variant="quiet" className="!pl-0" onClick={escalate.start}>{copy.escalate}</Button>
                <SealedApproval label={copy.approve} busyLabel={copy.approving} sealedLabel={copy.approvedTitle} sealed={false} busy={approving} onApprove={approve} />
              </div>
            ) : (
              job && <JobStop job={job} onResumed={refresh} />
            )}
          </div>
        </section>
      )}
    </div>
  );
}
