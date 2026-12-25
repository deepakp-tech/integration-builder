import { Link } from 'react-router-dom';

import { flow, stages, type Stage } from '../copy/flow';
import { sampleRun } from '../copy/sample';
import { ConnectionLine } from './ConnectionLine';
import { ConnectionScene } from './ConnectionScene';
import { SampleNote } from './SampleRun';

interface Props {
  stage: Stage;
  title: string;
  app: string;
  /** What is really known about the key; replaces the stage's default first caption. */
  keyNote?: string;
  /** The job is paused or held: nothing is moving, so don't draw it as moving. */
  stopped?: boolean;
  /** A sample job: say so on every step, and never call it live. */
  sample?: boolean;
}

export function FlowHeader({ stage, title, app, keyNote, stopped, sample }: Props) {
  const s = stages[stage];
  const name = sample && stage === 'live' ? sampleRun.badge : s.name;
  const still = <T extends string>(state: T) => (stopped && state === 'live' ? 'warn' : state);
  const columns = [
    { head: app, note: keyNote ?? s.notes[0], align: 'text-left' },
    { head: flow.middle, note: s.notes[1], align: 'text-center' },
    { head: flow.end, note: stopped ? flow.stopped : s.notes[2], align: 'text-right' },
  ];
  return (
    <header className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-2">
          <Link to="/" className="text-sm font-medium no-underline">{flow.back}</Link>
          <h1 className="h1">{title}</h1>
          {sample && <SampleNote />}
        </div>
        <p className="small num">{flow.step(s.num, name)}</p>
      </div>
      <div className="panel px-6 py-5">
        {stage === 'connect' && <div className="mb-4 hidden sm:block"><ConnectionScene app={app} /></div>}
        <ConnectionLine
          nodes={[still(s.nodes[0]), still(s.nodes[1]), still(s.nodes[2])]}
          wires={[still(s.wires[0]), still(s.wires[1])]}
          large
        />
        <ol aria-label={flow.path} className="mt-3 grid grid-cols-3 gap-4">
          {columns.map((c) => (
            <li key={c.head} className={c.align}>
              <div className="text-sm font-semibold">{c.head}</div>
              <div className="small">{c.note}</div>
            </li>
          ))}
        </ol>
      </div>
    </header>
  );
}
