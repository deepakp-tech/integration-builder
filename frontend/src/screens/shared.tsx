import { Send } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import type { Job } from '../api/types';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { Field } from '../components/Field';
import { errors } from '../copy/common';
import { sampleRun } from '../copy/sample';
import { connect, escalation, keyNote, progress, stops } from '../copy/screens';

/** What this browser learnt about a job: the key's role, and that it was sent to an engineer. */
export const memory = {
  role: (id: string) => sessionStorage.getItem(`role:${id}`) as 'admin' | 'user' | null,
  setRole: (id: string, role: 'admin' | 'user' | null) =>
    role ? sessionStorage.setItem(`role:${id}`, role) : sessionStorage.removeItem(`role:${id}`),
  escalated: (id: string) => sessionStorage.getItem(`escalated:${id}`) === '1',
  setEscalated: (id: string) => sessionStorage.setItem(`escalated:${id}`, '1'),
};

export function appName(job: Job | null): string {
  const name = job?.app_name ?? 'Calendly';
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export function keyNoteFor(job: Job | null, role?: 'admin' | 'user' | null): string | undefined {
  if (!job) return undefined;
  if (job.sample) return sampleRun.keyNote;
  if (job.token_status !== 'connected') return keyNote[job.token_status];
  return keyNote[role ?? memory.role(job.id) ?? 'connected'];
}

export function TechnicalLink({ id, label = stops.technical }: { id: string; label?: string }) {
  return (
    <Link to={`/jobs/${encodeURIComponent(id)}/detail`} className="text-sm font-medium">
      {label}
    </Link>
  );
}

export function EscalationBanner({ onUndo }: { onUndo?: () => void }) {
  return (
    <Banner tone="info" title={escalation.title} icon={<Send size={20} />}>
      {escalation.body}
      {onUndo && (
        <div>
          <Button variant="quiet" className="!pl-0" onClick={onUndo}>{escalation.undo}</Button>
        </div>
      )}
    </Banner>
  );
}

/** A new key for a paused job: the server resumes the test run when it gets one. */
function ResumeForm({ job, error, onResumed }: { job: Job; error?: string; onResumed: () => void }) {
  const [token, setToken] = useState('');
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!token.trim()) return setProblem(connect.empty);
    setBusy(true);
    try {
      await api.submitToken(job.id, token);
      setToken('');
      setProblem(null);
      onResumed();
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : errors.unknown);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form
      className="flex flex-col gap-2.5"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <Field
        label={stops.keyLabel}
        type="password"
        autoComplete="off"
        value={token}
        onChange={(e) => setToken(e.target.value)}
        error={problem ?? error}
      />
      <div>
        <Button type="submit" variant="secondary" small busy={busy}>{stops.testAgain}</Button>
      </div>
    </form>
  );
}

/** The banner for a job that has stopped, with one next step. Null while it is moving, waiting
 *  for an approval, or live. */
export function JobStop({ job, onResumed }: { job: Job; onResumed: () => void }): ReactNode {
  const app = appName(job);
  if (memory.escalated(job.id) && job.state === 'FAILED') return <EscalationBanner />;
  const startAgain = (
    <Link to="/connect" className={buttonClass('secondary', true)}>{stops.startAgain}</Link>
  );
  switch (job.state) {
    case 'NEEDS_SPEC':
      return <Banner tone="info" title={stops.needsSpecTitle}>{stops.needsSpecBody}</Banner>;
    case 'PAUSED_AUTH': {
      const rejected = job.token_status === 'rejected';
      return (
        <section className="panel flex flex-col gap-3 px-6 py-5">
          {!rejected && <Banner tone="warn" title={job.message}>{job.next_step}</Banner>}
          <ResumeForm job={job} onResumed={onResumed} error={rejected ? stops.rejectedKey(app) : undefined} />
        </section>
      );
    }
    case 'PAUSED_PERMISSION': {
      const meetings = /scheduled_events|events_self/.test(job.message);
      return (
        <section className="panel flex flex-col gap-3 px-6 py-5">
          <Banner tone="warn" title={meetings ? stops.meetingsTitle : stops.permissionTitle}>
            {meetings ? stops.meetingsBody(app) : job.next_step}
          </Banner>
          <ResumeForm job={job} onResumed={onResumed} />
        </section>
      );
    }
    case 'HELD_FOR_REVIEW':
      return (
        <Banner
          tone="info"
          title={stops.heldTitle}
          actions={<TechnicalLink id={job.id} label={stops.see} />}
        >
          {stops.heldBody(app)}
        </Banner>
      );
    case 'NEEDS_REVIEW':
      return (
        <Banner tone="info" title={stops.heldTitle} actions={<TechnicalLink id={job.id} label={stops.see} />}>
          {job.message}
        </Banner>
      );
    case 'FAILED':
      return (
        <Banner
          tone="info"
          title={job.message}
          actions={
            job.next_step.startsWith('Start a new build') ? (
              startAgain
            ) : (
              <TechnicalLink id={job.id} label={stops.see} />
            )
          }
        >
          {job.next_step}
        </Banner>
      );
    default:
      return null;
  }
}

export function Dropped({ onReconnect }: { onReconnect: () => void }) {
  return (
    <Banner
      tone="warn"
      title={progress.droppedTitle}
      actions={<Button variant="secondary" small onClick={onReconnect}>{progress.reconnect}</Button>}
    >
      {progress.droppedBody}
    </Banner>
  );
}
