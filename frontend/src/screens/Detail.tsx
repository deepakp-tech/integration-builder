import { useEffect, type ReactNode } from 'react';
import { useLocation, useParams } from 'react-router-dom';

import { api } from '../api/client';
import { useJob, useLoad } from '../api/hooks';
import { Badge } from '../components/Badge';
import { Banner } from '../components/Banner';
import { buttonClass } from '../components/Button';
import { DataTable } from '../components/DataTable';
import { SampleNote } from '../components/SampleRun';
import { SkeletonRows } from '../components/Skeleton';
import { detail as copy } from '../copy/screens';
import { appName } from './shared';

const HAS_TRACE = ['FAILED', 'NEEDS_SPEC', 'NEEDS_REVIEW'];

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="panel px-6 py-5" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`} className="h2 mb-3">{title}</h2>
      {children}
    </section>
  );
}

const none = <p className="small">{copy.none}</p>;
const code = 'mono max-h-96 overflow-auto rounded-lg bg-night px-4 py-3.5 text-night-text';

export default function Detail() {
  const { id = '' } = useParams();
  const { hash } = useLocation();
  const { job, error } = useJob(id);
  const loaded = useLoad(() => api.getDetail(id), job ? `${id}:${job.updated_at}:${job.steps.length}` : null);
  const results = useLoad(() => api.getResults(id), job && ['AWAITING_RESULTS_APPROVAL', 'READY'].includes(job.state) ? id : null);
  const data = loaded.data;

  useEffect(() => {
    if (data && hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [data, hash]);

  if (error?.status === 404) return <Banner tone="risk" title={error.message} />;
  if (!data) {
    const problem = loaded.error ?? error;
    return problem ? <Banner tone="risk" title={problem.message} /> : <SkeletonRows label={copy.loading} rows={5} />;
  }
  const hold = data.hold ?? null;
  const traced = HAS_TRACE.includes(data.job.state) || !!hold;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="h1">{copy.title}</h1>
          <p className="small mt-1">{appName(data.job)}, <span className="mono">{data.job.id}</span>, <span className="mono">{data.job.state}</span></p>
          {data.job.sample && <div className="mt-2"><SampleNote /></div>}
        </div>
        {traced && <a href={api.traceUrl(id)} download className={buttonClass('secondary', true)}>{copy.trace}</a>}
      </div>

      {hold && (
        <Section id="hold" title={copy.hold}>
          <ul className="flex flex-col gap-2">
            {hold.map((h, i) => (
              <li key={i}><span className="mono">{h.check}</span>, <span className="mono">{h.entity}</span>: {h.message}</li>
            ))}
          </ul>
        </Section>
      )}
      <Section id="profile" title={copy.profile}>
        {data.source && (
          <p className="mb-3 text-sm">{copy.source}: <span className="mono">{data.source}</span></p>
        )}
        {data.config ? <pre className={code}>{JSON.stringify(data.config, null, 2)}</pre> : none}
      </Section>
      <Section id="code" title={copy.code}>
        {data.code ? <pre className={code}>{data.code}</pre> : none}
        {data.content_hash && <p className="mono mt-2 break-all text-ink-3">{data.content_hash}</p>}
      </Section>
      <Section id="steps" title={copy.steps}>
        <div className="overflow-x-auto">
          <DataTable
            caption={copy.steps}
            rows={data.steps}
            rowKey={(s) => String(s.seq)}
            empty={none}
            columns={[
              { key: 'seq', header: '#', render: (s) => s.seq },
              { key: 'name', header: 'Step', render: (s) => <span className="mono">{s.name}</span> },
              { key: 'status', header: 'Status', render: (s) => s.status },
              { key: 'start', header: 'Started', render: (s) => <span className="mono">{s.started_at}</span> },
              { key: 'end', header: 'Ended', render: (s) => <span className="mono">{s.ended_at ?? ''}</span> },
            ]}
          />
        </div>
      </Section>
      <Section id="requests" title={copy.requests}>
        <div className="overflow-x-auto">
          <DataTable
            caption={copy.requests}
            rows={data.requests.map((r, i) => ({ ...r, i }))}
            rowKey={(r) => String(r.i)}
            empty={none}
            columns={[
              { key: 'method', header: 'Method', render: (r) => <span className="mono">{r.technical.method}</span> },
              { key: 'path', header: 'Path', render: (r) => <span className="mono break-all">{r.technical.path}</span> },
              { key: 'status', header: 'Status', render: (r) => <span className="mono">{r.technical.status}</span> },
              { key: 'tag', header: 'Tag', render: (r) => <span className="mono">{r.tag}</span> },
            ]}
          />
        </div>
      </Section>
      <Section id="checks" title={copy.checks}>
        {results.data ? (
          <ul className="flex flex-col gap-2">
            {results.data.checks.map((c) => (
              <li key={c.name} className="flex flex-wrap items-center gap-2">
                <Badge tone={c.passed ? 'ok' : 'risk'}>{c.passed ? copy.passed : copy.failed}</Badge>
                <span className="mono">{c.name}</span>
                <span className="small">{c.message}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="small">{copy.checksNone}</p>
        )}
      </Section>
      <Section id="usage" title={copy.usage}>
        <dl className="num grid grid-cols-3 gap-4">
          <div><dt className="small">{copy.input}</dt><dd>{data.model_usage.input_tokens}</dd></div>
          <div><dt className="small">{copy.output}</dt><dd>{data.model_usage.output_tokens}</dd></div>
          <div><dt className="small">{copy.cost}</dt><dd>{data.model_usage.cost_usd.toFixed(4)}</dd></div>
        </dl>
      </Section>
    </div>
  );
}
