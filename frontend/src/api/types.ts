/** Shapes from docs/api.md. `null` means unknown and is never shown as zero. */
export type JobState =
  | 'NEW' | 'INGESTING' | 'NEEDS_SPEC' | 'PROFILING' | 'VERIFYING' | 'AWAITING_PLAN_APPROVAL'
  | 'TESTING' | 'AWAITING_RESULTS_APPROVAL' | 'READY' | 'FAILED' | 'PAUSED_AUTH'
  | 'PAUSED_PERMISSION' | 'HELD_FOR_REVIEW' | 'NEEDS_REVIEW';

export type TokenStatus = 'missing' | 'connected' | 'rejected';
export type EntityResult = 'verified' | 'unverified' | 'forbidden' | 'failed';

export interface Technical {
  method: string;
  path: string;
  status: number;
}

export interface JobStep {
  seq: number;
  name: string;
  label: string | null;
  status: 'started' | 'done' | 'failed';
}

export interface EntityRead {
  entity: string;
  label: string;
  pages: number;
  records: number | null;
}

export interface Fault {
  name: string;
  label: string;
  expected: string;
  result: 'passed' | 'failed' | 'not_tried';
  message: string;
  technical: { path: string; page: number; status: number };
}

export interface Usage {
  metrics: number | null;
  people: number | null;
  total: number | null;
  is_proxy: boolean | null;
  period_start: string | null;
  period_end: string | null;
}

export interface Job {
  id: string;
  app_name: string;
  /** Calendly's answers are invented. The server always sends this. */
  sample?: boolean;
  docs_url: string | null;
  state: JobState;
  message: string;
  next_step: string;
  token_status: TokenStatus;
  steps: JobStep[];
  usage: Usage | null;
  reads: EntityRead[];
  faults: Fault[] | null;
  created_at: string;
  updated_at: string;
}

export interface ConnectionTest {
  ok: boolean;
  token_role: 'admin' | 'user' | null;
  message: string;
  next_step: string;
  technical: Technical | null;
}

export interface Plan {
  content_hash: string;
  notice: string | null;
  summary: string;
  entities: { name: string; label: string; reads: string; technical: { method: string; path: string } }[];
  capabilities: { has_last_active: boolean; usage_is_proxy: boolean; coverage: 'full' | 'partial' };
  limits: string[];
  code_url: string;
}

export interface Approval {
  approval_id: string | null;
  kind: 'plan' | 'results';
  content_hash: string;
  job_state: JobState;
  count_check?: 'match' | 'mismatch_acknowledged' | 'not_checked';
}

export type ExpectedCount =
  | { kind: 'exact'; value: number }
  | { kind: 'range'; min: number; max: number }
  | { kind: 'unsure' };

export interface Mapping {
  model: string;
  step: string;
  target: string;
  source: string | null;
  transform: string;
  reason: string | null;
}

export interface Results {
  content_hash: string;
  run_metadata: {
    app_id: string;
    connector_version: string;
    token_role: 'admin' | 'user';
    coverage: 'full' | 'partial';
    entity_results: Record<string, EntityResult>;
  };
  counts: Record<string, number | null>;
  people: { members: number | null; pending_invitations: number | null };
  usage: Usage;
  preview: {
    entity: string;
    rows: {
      raw: Record<string, unknown>;
      mapped: Record<string, unknown>;
      reasons: Record<string, string>;
    }[];
  }[];
  mappings: Mapping[];
  checks: { name: string; passed: boolean; message: string }[];
  faults: Fault[];
}

export interface SafetyDemo {
  at: string;
  allowed: false;
  sent: false;
  reason: string;
  technical: { method: string; host: string; path: string; rule: string };
}

export interface HoldReason {
  check: string;
  entity: string;
  message: string;
}

export interface JobDetail {
  /** Why a data check held the job; null otherwise. */
  hold?: HoldReason[] | null;
  /** Set when the connector was not built by the model, e.g. "engineer-corrected". */
  source?: string | null;
  job: Job;
  steps: { seq: number; name: string; status: string; started_at: string; ended_at: string | null }[];
  requests: { at: string; allowed: boolean; tag: string; reason: string; technical: Technical }[];
  config: Record<string, unknown> | null;
  code: string | null;
  content_hash: string | null;
  approvals: { kind: string; content_hash: string; approved_at: string }[];
  model_usage: { input_tokens: number; output_tokens: number; cost_usd: number };
}

export interface Account {
  name: string;
  email: string;
  title: string;
  tenant_id: string;
  tenant_name: string;
  /** Missing counts as admin on the page; the server decides what is allowed. */
  role?: 'admin' | 'employee';
  /** The sample person an employee account belongs to. */
  person_id?: string | null;
  /** Whether the server runs as a public demo. */
  demo_access?: boolean;
}
