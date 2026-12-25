import { errors } from '../copy/common';
import type {
  Account, Approval, ConnectionTest, ExpectedCount, Job, JobDetail, Plan, Results, SafetyDemo, TokenStatus,
} from './types';

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/** Called when the server says the session is over (not for a failed sign-in). */
const listeners = new Set<() => void>();
export const onSignedOut = (fn: () => void) => {
  listeners.add(fn);
  return () => void listeners.delete(fn);
};

async function request<T>(method: 'GET' | 'POST', path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'network', errors.network);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const e = data?.error;
    if (e?.code === 'signed_out' && path !== '/session') listeners.forEach((fn) => fn());
    throw new ApiError(response.status, e?.code ?? 'internal', e?.message ?? errors.unknown, e?.details);
  }
  if (data === null) throw new ApiError(response.status, 'internal', errors.unknown);
  return data as T;
}

const job = (id: string) => `/jobs/${encodeURIComponent(id)}`;

export const api = {
  session: () => request<Account>('GET', '/session'),
  signIn: (email: string, password: string) => request<Account>('POST', '/session', { email, password }),
  demoSignIn: (account: string) => request<Account>('POST', '/session/demo', { account }),
  signOut: () => request<unknown>('POST', '/session/end', {}),
  createJob: (app_name: string, docs_url: string | null = null) =>
    request<Job>('POST', '/jobs', { app_name, docs_url }),
  createSampleJob: () => request<Job>('POST', '/jobs', { app_name: 'Calendly', sample: true }),
  listJobs: () => request<{ jobs: Job[] }>('GET', '/jobs').then((r) => r.jobs),
  getJob: (id: string) => request<Job>('GET', job(id)),
  submitToken: (id: string, token: string) =>
    request<{ token_status: TokenStatus }>('POST', `${job(id)}/token`, { token }),
  testConnection: (id: string) => request<ConnectionTest>('POST', `${job(id)}/connection-test`, {}),
  getPlan: (id: string) => request<Plan>('GET', `${job(id)}/plan`),
  decidePlan: (id: string, decision: 'approve' | 'reject', content_hash: string, reason?: string) =>
    request<Approval>('POST', `${job(id)}/approvals/plan`, { decision, content_hash, reason }),
  getResults: (id: string) => request<Results>('GET', `${job(id)}/results`),
  decideResults: (
    id: string,
    decision: 'approve' | 'reject',
    content_hash: string,
    expected_count: ExpectedCount | null,
    acknowledgment: string | null,
  ) =>
    request<Approval>('POST', `${job(id)}/approvals/results`, {
      decision, content_hash, expected_count, acknowledgment,
    }),
  safetyDemo: (id: string) => request<SafetyDemo>('POST', `${job(id)}/safety-demo`, {}),
  getDetail: (id: string) => request<JobDetail>('GET', `${job(id)}/detail`),
  traceUrl: (id: string) => `/api${job(id)}/trace`,
};
