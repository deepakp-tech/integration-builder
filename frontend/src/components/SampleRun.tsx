import { overview } from '../copy/dashboard';
import { sampleRun } from '../copy/sample';
import { Badge } from './Badge';

/** Shown on every step of a sample job. */
export function SampleNote() {
  return (
    <p role="note" aria-label={sampleRun.label} className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-sm">
      <Badge tone="info">{sampleRun.badge}</Badge>
      {sampleRun.line}
    </p>
  );
}

/** Where a connection's numbers come from: a real account, or the invented one. */
export function SourceBadge({ sample }: { sample?: boolean }) {
  return sample ? <Badge tone="info">{sampleRun.badge}</Badge> : <Badge tone="ok">{overview.live.badge}</Badge>;
}
