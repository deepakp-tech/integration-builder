import { ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { api, ApiError } from '../api/client';
import { useDelayedSend, useJob, useLoad } from '../api/hooks';
import type { Job, Results as ResultsData } from '../api/types';
import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { Button, buttonClass } from '../components/Button';
import { DataTable } from '../components/DataTable';
import { Field } from '../components/Field';
import { FlowHeader } from '../components/FlowHeader';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useToast } from '../components/Toasts';
import { errors } from '../copy/common';
import { toast } from '../copy/dashboard';
import { sampleRun } from '../copy/sample';
import { plan as planCopy, results as copy } from '../copy/screens';
import { isMismatch, parseExpected } from './results-logic';
import { appName, Dropped, EscalationBanner, JobStop, keyNoteFor, memory, TechnicalLink } from './shared';

const PREVIEW_LIMIT = 10;
const text = (v: unknown) => (v === undefined || v === null || v === '' ? copy.notProvided : String(v));
const sentence = (v: unknown) => text(v).replace(/^./, (c) => c.toUpperCase());

function Summary({ data, app }: { data: ResultsData; app: string }) {
  const known = (n: number | null) => (n === null ? <span className="text-lg text-ink-3">{copy.unknown}</span> : n);
  const full = data.run_metadata.coverage === 'full';
  const cell = 'border-t border-line-2 px-5 py-4 first:border-t-0 md:border-l md:border-t-0 md:first:border-l-0';
  const figure = 'num text-2xl font-bold';
  return (
    <section aria-label={copy.summary} className="panel grid md:grid-cols-4">
      <div className={cell}><div className="small">{copy.members}</div><div className={figure}>{known(data.people.members)}</div></div>
      <div className={cell}><div className="small">{copy.invitations}</div><div className={figure}>{known(data.people.pending_invitations)}</div></div>
      <div className={cell}>
        <div className="small">{copy.active}</div>
        <div className={figure}>
          {known(data.usage.people)} {data.usage.is_proxy && <Badge tone="warn">{copy.estimated}</Badge>}
        </div>
        {data.usage.is_proxy && <div className="small">{copy.proxy(app)}</div>}
      </div>
      <div className={cell}>
        <div className="small">{copy.coverage}</div>
        <div className={`mt-1 text-lg font-bold ${full ? 'text-moss-ink' : 'text-ochre-ink'}`}>{full ? copy.full : copy.partial}</div>
        <div className="small">{data.run_metadata.token_role === 'admin' ? copy.adminKey : copy.userKey}</div>
      </div>
    </section>
  );
}

function rowsOf(data: ResultsData) {
  return data.preview.flatMap((p) => p.rows.map((row, i) => ({ ...row, entity: p.entity, key: `${p.entity}-${i}` })));
}

function People({ data }: { data: ResultsData }) {
  const rows = rowsOf(data).slice(0, PREVIEW_LIMIT);
  const { members, pending_invitations: invited } = data.people;
  const total = members === null || invited === null ? null : members + invited;
  return (
    <section className="panel px-6 pb-2 pt-5" aria-labelledby="ppl-h">
      <h2 id="ppl-h" className="h2 mb-1.5">{copy.preview(rows.length, total)}</h2>
      <div className="overflow-x-auto">
        <DataTable
          caption={copy.preview(rows.length, total)}
          rows={rows}
          rowKey={(r) => r.key}
          empty={<div className="pb-4"><StateMessage title={copy.previewEmpty} /></div>}
          columns={[
            { key: 'name', header: copy.columns.name, render: (r) => <span className="font-medium">{text(r.mapped.display_name)}</span> },
            { key: 'email', header: copy.columns.email, render: (r) => <span className="text-ink-3">{text(r.mapped.email)}</span> },
            { key: 'role', header: copy.columns.role, render: (r) => sentence(r.mapped.role) },
            {
              key: 'status',
              header: copy.columns.status,
              render: (r) => <Badge tone={r.mapped.status === 'active' ? 'ok' : r.mapped.status === 'invited' ? 'info' : 'idle'}>{sentence(r.mapped.status)}</Badge>,
            },
          ]}
        />
      </div>
    </section>
  );
}

/** One entry per distinct translation of a role or status, with the record it came from. */
function translations(data: ResultsData) {
  const seen = new Map<string, { raw: unknown; mapped: unknown; reason?: string; source?: string; record: Record<string, unknown> }>();
  for (const row of rowsOf(data)) {
    for (const target of ['role', 'status']) {
      if (!(target in row.mapped)) continue;
      const mapping = data.mappings.find((m) => m.model === 'User' && m.step === row.entity && m.target === target);
      const source = mapping?.source?.replace(/^\$\./, '');
      const raw = source ? row.raw[source] : undefined;
      const key = `${target}|${row.entity}|${String(raw)}`;
      if (!seen.has(key)) {
        seen.set(key, { raw, mapped: row.mapped[target], reason: row.reasons[target], source, record: row.raw });
      }
    }
  }
  return [...seen.entries()];
}

function Translations({ data, app }: { data: ResultsData; app: string }) {
  const list = translations(data);
  const [picked, setPicked] = useState(0);
  const current = list[picked]?.[1];
  if (!current) return null;
  return (
    <section className="panel px-6 py-5" aria-labelledby="map-h">
      <h2 id="map-h" className="h2">{copy.translated(app)}</h2>
      <p className="small mb-3.5 mt-0.5">{copy.translatedNote}</p>
      <div className="flex flex-wrap gap-4">
        <ul className="flex min-w-0 flex-side flex-col gap-1.5">
          {list.map(([key, m], i) => (
            <li key={key}>
              <button
                type="button"
                aria-pressed={i === picked}
                onClick={() => setPicked(i)}
                className={`seal-target w-full rounded-md border px-3 py-2.5 text-left ${i === picked ? 'border-harbor bg-harbor-soft' : 'border-line-2 bg-paper'}`}
              >
                <span className="flex items-center gap-2 text-sm">
                  <span className="mono text-ink-2">{m.raw === undefined ? copy.notSent : JSON.stringify(m.raw)}</span>
                  <span aria-hidden="true" className="text-ink-3">→</span>
                  <span className="font-semibold">{sentence(m.mapped)}</span>
                </span>
                {m.reason && <span className="small mt-0.5 block">{m.reason}</span>}
              </button>
            </li>
          ))}
        </ul>
        <div className="min-w-0 flex-half rounded-lg bg-night px-4 py-3.5 font-mono text-xs leading-7 text-night-text">
          <div className="mb-1.5 font-sans text-sm">{copy.sent(app)}</div>
          {Object.entries(current.record).map(([k, v]) => (
            <div key={k} data-source={k === current.source || undefined} className={`break-all rounded-sm px-1.5 ${k === current.source ? 'bg-night-2 text-paper' : ''}`}>
              {k}: {JSON.stringify(v)}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function Bar({ label, value, share, className }: { label: string; value: string | number; share: number; className: string }) {
  return (
    <div>
      <div className="flex justify-between text-sm"><span>{label}</span><strong className="num">{value}</strong></div>
      <svg viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true" className="mt-1 h-2 w-full">
        <rect width="100" height="8" className="fill-line-2" />
        <rect width={share} height="8" className={className} />
      </svg>
    </div>
  );
}

function Approve({ data, job, onDone }: { data: ResultsData; job: Job; onDone: () => void }) {
  const app = appName(job);
  const found = data.people.members;
  const [input, setInput] = useState('');
  const [ack, setAck] = useState(false);
  const notify = useToast();
  const [refused, setRefused] = useState(false);
  const [busy, setBusy] = useState(false);
  const [approved, setApproved] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const escalate = useDelayedSend(async () => {
    await api.decideResults(job.id, 'reject', data.content_hash, null, null);
    memory.setEscalated(job.id);
    onDone();
  });

  const expected = parseExpected(input);
  const mismatch = expected !== null && (refused || isMismatch(found, expected));
  const blocked = expected === null || (mismatch && !ack);
  const sealed = approved || job.state === 'READY';
  const sent = escalate.phase !== 'idle' || memory.escalated(job.id);

  const high = expected?.kind === 'exact' ? expected.value : expected?.kind === 'range' ? expected.max : null;
  const scale = Math.max(found ?? 0, high ?? 0, 1);
  const expectedLabel =
    !expected || expected.kind === 'unsure' ? copy.notSureValue : expected.kind === 'exact' ? expected.value : `${expected.min}-${expected.max}`;
  const note =
    !expected ? '' : expected.kind === 'unsure' ? copy.skip : found === null ? copy.noCount : !mismatch ? copy.close
    : copy.apart(Math.abs(found - (expected.kind === 'exact' ? expected.value : found < expected.min ? expected.min : expected.max)));

  const approve = async () => {
    setBusy(true);
    setProblem(null);
    try {
      await api.decideResults(job.id, 'approve', data.content_hash, expected, mismatch ? copy.ackSent(found) : null);
      setApproved(true);
      notify(toast.resultsSealed);
      onDone();
    } catch (e) {
      if (e instanceof ApiError && e.code === 'count_mismatch') setRefused(true);
      setProblem(e instanceof ApiError ? e.message : errors.unknown);
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside className="raised min-w-0 flex-side px-6 py-5" aria-labelledby="ok-h">
      <h2 id="ok-h" className="h2">{copy.question}</h2>
      {!sealed && !sent && (
        <>
          <p className="small mb-3.5 mt-1">{copy.ask(app)}</p>
          <Field
            label={copy.expected}
            hint={job.sample ? sampleRun.members : undefined}
            inputMode="numeric"
            value={input}
            error={expected === null ? copy.expectedInvalid : null}
            onChange={(e) => {
              setInput(e.target.value);
              setAck(false);
              setRefused(false);
            }}
          />
          <Button variant="quiet" className="!pl-0" onClick={() => { setInput(''); setAck(false); setRefused(false); }}>{copy.notSure}</Button>
          <div className="mb-1 mt-3 flex flex-col gap-2.5">
            <Bar label={copy.weFound} value={found ?? copy.unknown} share={((found ?? 0) / scale) * 100} className="fill-harbor" />
            <Bar label={copy.youExpected} value={expectedLabel} share={((high ?? 0) / scale) * 100} className="fill-ink-3" />
          </div>
          <p className="small mt-1.5">{note}</p>
          {mismatch && (
            <div className="banner bn-warn enter mt-3 flex-col !gap-2" role="status">
              <div>
                <div className="font-semibold">{copy.mismatchTitle}</div>
                <div className="text-sm">{copy.mismatchBody(app)}</div>
              </div>
              <label className="flex cursor-pointer items-start gap-2.5 text-sm">
                <input type="checkbox" className="mt-0.5 h-4 w-4 accent-ochre" checked={ack} onChange={() => setAck(!ack)} />
                {copy.ack(found)}
              </label>
            </div>
          )}
        </>
      )}
      <div aria-live="polite" className="mt-4 flex flex-col gap-2 border-t border-line-2 pt-4">
        {(problem || escalate.error) && <Banner tone="risk" title={problem ?? escalate.error!} />}
        {sent ? (
          <EscalationBanner onUndo={escalate.canUndo ? escalate.undo : undefined} />
        ) : sealed ? (
          <div className="seal banner bn-ok" role="status">
            <ShieldCheck size={20} aria-hidden="true" className="mt-0.5 flex-none" />
            <div>
              <div className="font-semibold">{copy.approvedTitle}</div>
              <div className="text-sm">{job.sample ? sampleRun.approvedBody : copy.approvedBody(app)}</div>
              <Link to="/" className={`${buttonClass('secondary', true)} mt-2.5`}>{copy.back}</Link>
            </div>
          </div>
        ) : (
          <>
            <Button busy={busy} disabled={blocked} className="w-full" onClick={approve}>{busy ? copy.approving : copy.approve}</Button>
            <p className="small text-center">{blocked ? copy.confirmFirst : job.sample ? sampleRun.approveHint : copy.approveHint(app)}</p>
            <div className="text-center"><Button variant="quiet" onClick={escalate.start}>{copy.escalate}</Button></div>
          </>
        )}
      </div>
    </aside>
  );
}

export default function Results() {
  const { id = '' } = useParams();
  const { job, error: jobError, refresh } = useJob(id);
  const results = useLoad(() => api.getResults(id), job ? `${id}:${job.state}` : null);
  // keep the last results on screen while the job moves on after a decision
  const [kept, setKept] = useState<ResultsData | null>(null);
  if (results.data && results.data !== kept) setKept(results.data);
  const data = results.data ?? (kept && memory.escalated(id) ? kept : null);
  const app = appName(job);

  const people = data?.people;
  const total = people && people.members !== null && people.pending_invitations !== null ? people.members + people.pending_invitations : null;
  return (
    <div className="flex flex-col gap-6">
      <FlowHeader
        stage={job?.state === 'READY' ? 'live' : 'review'}
        title={data ? copy.title(total) : copy.heading}
        app={app}
        keyNote={keyNoteFor(job, data?.run_metadata.token_role)}
        sample={job?.sample}
      />
      {jobError && (jobError.status === 404 ? <Banner tone="risk" title={jobError.message} /> : <Dropped onReconnect={refresh} />)}
      {!data && job && <JobStop job={job} onResumed={refresh} />}
      {!data && job && results.error?.status === 409 && !['FAILED', 'HELD_FOR_REVIEW', 'NEEDS_REVIEW', 'NEEDS_SPEC', 'PAUSED_AUTH', 'PAUSED_PERMISSION'].includes(job.state) && (
        <Banner tone="info" title={results.error.message} actions={<Link to={`/jobs/${encodeURIComponent(id)}/progress`} className={buttonClass('secondary', true)}>{planCopy.watch}</Link>}>
          {job.next_step}
        </Banner>
      )}
      {results.error && results.error.status !== 409 && <Banner tone="risk" title={results.error.message} />}
      {!data && !results.error && !jobError && <SkeletonRows label={copy.loading} rows={4} />}

      {data && job && (
        <>
          <Summary data={data} app={app} />
          {data.run_metadata.coverage === 'partial' && (
            <Banner tone="info" title={copy.partialTitle} actions={<Link to="/connect" className={buttonClass('secondary', true)}>{copy.fixAccess}</Link>}>
              {copy.partialBody}
            </Banner>
          )}
          <div className="flex flex-wrap items-start gap-6">
            <div className="flex min-w-0 flex-main flex-col gap-6">
              <People data={data} />
              <Translations data={data} app={app} />
              <TechnicalLink id={id} />
            </div>
            <Approve data={data} job={job} onDone={refresh} />
          </div>
        </>
      )}
    </div>
  );
}
