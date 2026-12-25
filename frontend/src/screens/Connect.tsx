import { AlertTriangle, Ban, CheckCircle2, Eye, Loader2, ShieldCheck, XCircle } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { useJob } from '../api/hooks';
import type { ConnectionTest, Job, JobState } from '../api/types';
import { useDemo } from '../auth/demo';
import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { ConnectionLine } from '../components/ConnectionLine';
import { Field } from '../components/Field';
import { FlowHeader } from '../components/FlowHeader';
import { useToast } from '../components/Toasts';
import { demoKeyNote } from '../copy/auth';
import { errors } from '../copy/common';
import { toast } from '../copy/dashboard';
import { sampleRun } from '../copy/sample';
import { connect as copy } from '../copy/screens';
import { appName, Dropped, JobStop, keyNoteFor, memory } from './shared';

const BUILDING: JobState[] = ['NEW', 'INGESTING', 'PROFILING', 'VERIFYING'];
const ENDED: JobState[] = ['FAILED', 'NEEDS_SPEC', 'NEEDS_REVIEW'];

/** "Calendly", or a docs link: developer.calendly.com/... names the app "Calendly". */
export function parseApp(text: string): { app: string; docs: string | null } {
  const value = text.trim();
  if (!/^https?:\/\//i.test(value)) return { app: value, docs: null };
  try {
    const parts = new URL(value).hostname.split('.');
    const name = parts.length > 1 ? parts[parts.length - 2] : parts[0];
    return { app: name.charAt(0).toUpperCase() + name.slice(1), docs: value };
  } catch {
    return { app: value, docs: null };
  }
}

const message = (e: unknown) => (e instanceof ApiError ? e.message : errors.unknown);

function WhichApp({ onCreated }: { onCreated: (job: Job) => void }) {
  const [text, setText] = useState('Calendly');
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const start = async () => {
    if (!text.trim()) return setProblem(copy.whichEmpty);
    setBusy(true);
    setProblem(null);
    const { app, docs } = parseApp(text);
    try {
      onCreated(await api.createJob(app, docs));
    } catch (e) {
      setProblem(message(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <Field label={copy.which} hint={copy.whichHint} value={text} error={problem} onChange={(e) => setText(e.target.value)} />
      <div>
        <Button type="submit" busy={busy}>{busy ? copy.starting : copy.start}</Button>
      </div>
    </form>
  );
}

/** Shown instead of the form when the server runs as a demo. */
function Choices({ onCreated, onReal }: { onCreated: (job: Job) => void; onReal: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const start = async () => {
    setBusy(true);
    setProblem(null);
    try {
      onCreated(await api.createSampleJob());
    } catch (e) {
      setProblem(message(e));
      setBusy(false);
    }
  };
  return (
    <>
      <h2 className="h2">{sampleRun.choices}</h2>
      <div className="mt-4">
        <Button busy={busy} aria-describedby="sample-about" onClick={start}>{busy ? copy.starting : sampleRun.tryTitle}</Button>
        <p id="sample-about" className="mt-2 text-sm">{sampleRun.tryBody}</p>
        {problem && <p className="err" role="alert">{problem}</p>}
      </div>
      <div className="mt-6 border-t border-line-2 pt-5">
        <Button variant="secondary" aria-describedby="real-about" onClick={onReal}>{sampleRun.realTitle}</Button>
        <div id="real-about" className="mt-2">
          <p className="small">{sampleRun.realBody}</p>
          <p className="mt-1 text-sm font-semibold text-ink-2">{demoKeyNote}</p>
        </div>
      </div>
    </>
  );
}

function Continue({ job, hint, unlocked }: { job: Job; hint: string; unlocked: boolean }) {
  return (
    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line-2 pt-5">
      <span className="small">{hint}</span>
      {unlocked ? (
        <Link to={`/jobs/${encodeURIComponent(job.id)}/plan`} className={buttonClass('primary')}>{copy.next}</Link>
      ) : (
        <button type="button" disabled className={buttonClass('primary')}>{copy.next}</button>
      )}
    </div>
  );
}

/** A sample job has no key to add: the connection test runs by itself, once. A test that already
 *  passed is read from the job, so a reload doesn't use up another try. */
function SampleSteps({ job, onTested }: { job: Job; onTested: () => void }) {
  const [problem, setProblem] = useState<string | null>(null);
  const passed = job.steps.some((s) => s.name === 'connection_test' && s.status === 'done');
  const started = useRef(false);
  const test = useCallback(async () => {
    try {
      const res = await api.testConnection(job.id);
      if (!res.ok) setProblem(res.message);
      onTested();
    } catch (e) {
      setProblem(message(e));
    }
  }, [job.id, onTested]);
  useEffect(() => {
    if (passed || started.current) return;
    started.current = true;
    void test();
  }, [passed, test]);
  const ready = !BUILDING.includes(job.state);
  return (
    <>
      <h2 className="h2">{sampleRun.connected}</h2>
      <div aria-live="polite" className="mt-4">
        {passed ? (
          <Banner tone="ok" title={sampleRun.tested} icon={<CheckCircle2 size={20} />}>{sampleRun.testedBody}</Banner>
        ) : problem ? (
          <Banner
            tone="risk"
            title={problem}
            actions={<Button variant="secondary" small onClick={() => { setProblem(null); void test(); }}>{sampleRun.testAgain}</Button>}
          />
        ) : (
          <p className="flex items-center gap-2 text-sm">
            <Loader2 size={16} aria-hidden="true" className="animate-spin motion-reduce:animate-none" />
            {sampleRun.testing}
          </p>
        )}
      </div>
      <Continue job={job} unlocked={passed && ready} hint={ready ? copy.hintReady : copy.hintWait} />
    </>
  );
}

function KeySteps({ job, onTested }: { job: Job; onTested: () => void }) {
  const app = appName(job);
  const calendly = job.app_name.toLowerCase() === 'calendly';
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [result, setResult] = useState<ConnectionTest | null>(null);
  const [accepted, setAccepted] = useState(false);
  const notify = useToast();
  const demo = useDemo();

  const reset = () => {
    setToken('');
    setResult(null);
    setAccepted(false);
  };
  const test = async () => {
    if (!token.trim()) return setProblem(copy.empty);
    setBusy(true);
    setProblem(null);
    setResult(null);
    setAccepted(false);
    try {
      await api.submitToken(job.id, token);
      const res = await api.testConnection(job.id);
      memory.setRole(job.id, res.token_role);
      setResult(res);
      if (res.token_role) notify(toast.verified(res.token_role));
      onTested();
    } catch (e) {
      setProblem(message(e));
    } finally {
      setBusy(false);
    }
  };

  const rejected = result?.technical?.status === 401;
  // A role we couldn't read (or another app) doesn't block: the test run checks the key again.
  const passed =
    !!result && !rejected && (result.token_role === 'admin' || accepted || result.token_role === null);
  const ready = !BUILDING.includes(job.state);
  const unlocked = passed && ready;
  const hint = !passed ? copy.hintTest : ready ? copy.hintReady : copy.hintWait;

  return (
    <>
      <h2 className="h2">{copy.keyTitle(app)}</h2>
      <p className="lede mt-1">{copy.keyLede}</p>
      <ol className="mt-5 flex list-decimal flex-col gap-2.5 pl-5">
        {calendly ? (
          <>
            <li>In Calendly, open <strong>Integrations</strong>, then <strong>API and webhooks</strong>.</li>
            <li>
              Create a personal access key with these read permissions:
              <div className="mt-2 flex flex-wrap gap-2">
                {copy.permissions.map((p) => <Badge key={p} tone="idle">{p}</Badge>)}
              </div>
            </li>
          </>
        ) : (
          <li>{copy.genericStep(app)}</li>
        )}
        <li>{copy.paste}</li>
      </ol>

      <form
        className="mt-5"
        onSubmit={(e) => {
          e.preventDefault();
          void test();
        }}
      >
        {demo && <p className="mb-3 text-sm font-semibold text-ink-2">{demoKeyNote}</p>}
        <div className="flex flex-wrap items-end gap-2.5">
          <div className="flex-side">
            <Field
              label={copy.keyLabel}
              type="password"
              autoComplete="off"
              value={token}
              aria-invalid={problem || rejected ? true : undefined}
              onChange={(e) => {
                setToken(e.target.value);
                setResult(null);
                setProblem(null);
              }}
            />
          </div>
          <Button type="submit" variant="secondary" busy={busy} disabled={busy}>
            {busy && <Loader2 size={16} aria-hidden="true" className="animate-spin motion-reduce:animate-none" />}
            {busy ? copy.testing : copy.test}
          </Button>
        </div>
        {problem && <p className="err" role="alert">{problem}</p>}
        <p className="small mt-1.5">{copy.keyHelp}</p>
      </form>

      <div aria-live="polite" className="mt-4 empty:mt-0">
        {result?.token_role === 'admin' && (
          <Banner tone="ok" title={copy.adminTitle} icon={<CheckCircle2 size={20} />}>{copy.adminBody}</Banner>
        )}
        {result?.token_role === 'user' && (
          <Banner
            tone="warn"
            title={copy.userTitle}
            icon={<AlertTriangle size={20} />}
            actions={
              <>
                <Button variant="secondary" small onClick={reset}>{copy.useOther}</Button>
                <Button variant="quiet" onClick={() => setAccepted(true)}>{copy.accept}</Button>
              </>
            }
          >
            {copy.userBody}
          </Banner>
        )}
        {rejected && (
          <Banner tone="risk" title={copy.rejectedTitle(app)} icon={<XCircle size={20} />}>{copy.rejectedBody}</Banner>
        )}
        {result && !rejected && result.token_role === null && (
          <Banner tone="info" title={result.message}>{result.next_step}</Banner>
        )}
      </div>

      <Continue job={job} hint={hint} unlocked={unlocked} />
    </>
  );
}

const SAFE_ICONS = [
  <Eye key="eye" size={20} className="text-moss" />,
  <Ban key="ban" size={20} className="text-brick" />,
  <ShieldCheck key="shield" size={20} className="text-harbor" />,
];

export default function Connect() {
  const [params, setParams] = useSearchParams();
  const id = params.get('job');
  const demo = useDemo();
  const choosing = demo && !params.has('real');
  const { job, error, refresh } = useJob(id);
  const app = appName(job);
  const ended = job !== null && ENDED.includes(job.state);
  return (
    <div className="flex flex-col gap-6">
      <FlowHeader stage="connect" title={copy.title(app)} app={app} keyNote={job?.token_status === 'connected' ? keyNoteFor(job) : undefined} sample={job?.sample} />
      {error && (error.status === 404 ? <Banner tone="risk" title={error.message} /> : <Dropped onReconnect={refresh} />)}
      <div className="flex flex-wrap items-start gap-6">
        <section className="raised min-w-0 flex-main p-7" aria-label={copy.title(app)}>
          {(!id || error?.status === 404) &&
            (choosing ? (
              <Choices onCreated={(j) => setParams({ job: j.id })} onReal={() => setParams({ real: '1' })} />
            ) : (
              <WhichApp onCreated={(j) => setParams({ job: j.id })} />
            ))}
          {job && BUILDING.includes(job.state) && (
            <div className="mb-6 border-b border-line-2 pb-5">
              <div className="mb-3"><ConnectionLine nodes={['live', '', '']} wires={['live', '']} /></div>
              <div role="status" className="font-semibold">{copy.reading(app)}</div>
              <p className="small mt-0.5">{job.sample ? sampleRun.readingNote : copy.readingNote}</p>
            </div>
          )}
          {job && (ended ? <JobStop job={job} onResumed={refresh} /> : job.sample ? <SampleSteps key={job.id} job={job} onTested={refresh} /> : <KeySteps key={job.id} job={job} onTested={refresh} />)}
        </section>
        <aside className="flex min-w-0 flex-side flex-col gap-3.5 pt-1" aria-labelledby="safe-h">
          <h2 id="safe-h" className="h2">{copy.safeTitle}</h2>
          {copy.safe.map((s, i) => (
            <div key={s.title} className="flex gap-3">
              <span aria-hidden="true" className="mt-0.5 flex-none">{SAFE_ICONS[i]}</span>
              <div>
                <div className="font-semibold">{s.title}</div>
                <div className="small">{s.body}</div>
              </div>
            </div>
          ))}
        </aside>
      </div>
    </div>
  );
}
