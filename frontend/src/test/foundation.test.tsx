import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import { api, ApiError } from '../api/client';
import type { Job } from '../api/types';
import { App } from '../App';
import { Button } from '../components/Button';
import { Field } from '../components/Field';
import { FlowHeader } from '../components/FlowHeader';
import { SealedApproval } from '../components/SealedApproval';
import { Sidebar } from '../components/Sidebar';

const job = (id: string, state: Job['state']): Job => ({
  id, state, app_name: 'Calendly', docs_url: null, message: '', next_step: '',
  token_status: 'connected', steps: [], usage: null, reads: [], faults: null,
  created_at: '', updated_at: '',
});

const respond = (status: number, body: unknown) =>
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));

describe('API client', () => {
  it('raises the documented error shape', async () => {
    respond(409, { error: { code: 'not_ready', message: "The plan isn't ready yet.", details: {} } });
    await expect(api.getPlan('job_1')).rejects.toMatchObject(
      new ApiError(409, 'not_ready', "The plan isn't ready yet."),
    );
  });

  it('gives a plain message when the server cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    await expect(api.listJobs()).rejects.toMatchObject({ code: 'network' });
  });
});

describe('components', () => {
  it('a busy button ignores clicks', async () => {
    const onClick = vi.fn();
    render(<Button busy onClick={onClick}>Checking…</Button>);
    await userEvent.click(screen.getByRole('button'));
    expect(onClick).not.toHaveBeenCalled();
    expect(screen.getByRole('button')).toHaveAttribute('aria-busy', 'true');
  });

  it('a field ties its error to the input', () => {
    render(<Field label="Access key" error="Enter your key." />);
    const input = screen.getByLabelText('Access key');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Enter your key.');
  });

  it('the seal replaces the button once approved', () => {
    const props = { label: 'Approve', busyLabel: 'Approving…', sealedLabel: 'Approved', onApprove: vi.fn() };
    const view = render(<SealedApproval {...props} sealed={false} />);
    expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled();
    view.rerender(<SealedApproval {...props} sealed />);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByRole('status')).toHaveTextContent('Approved');
  });

  it('the flow header shows what is known about the key', () => {
    render(<MemoryRouter><FlowHeader stage="plan" title="Connect Calendly" app="Calendly" keyNote="Key connected, partial access" /></MemoryRouter>);
    expect(screen.getByText('Step 3 of 5: Approve the plan')).toBeInTheDocument();
    expect(screen.getByText('Key connected, partial access')).toBeInTheDocument();
  });

  it('the sidebar links the newest job and counts the ones needing attention', () => {
    render(
      <MemoryRouter>
        <Sidebar jobs={[job('job_2', 'AWAITING_PLAN_APPROVAL'), job('job_1', 'HELD_FOR_REVIEW')]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link', { name: 'Calendly setup' })).toHaveAttribute('href', '/jobs/job_2/plan');
    expect(screen.getByRole('link', { name: /Dashboard/ })).toHaveTextContent('1 needs attention');
  });
});

describe('app shell', () => {
  it('renders a designed state for an unknown page, even when the job list fails', async () => {
    respond(500, {});
    render(<MemoryRouter initialEntries={['/nowhere']}><App /></MemoryRouter>);
    expect(screen.getByText("We couldn't find that page")).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
  });
});
