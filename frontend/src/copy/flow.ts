export type Stage = 'connect' | 'plan' | 'test' | 'review' | 'live';
type Node = '' | 'ok' | 'warn' | 'risk' | 'live';

export const flow = {
  back: 'All applications',
  path: 'Connection path',
  middle: 'Safety layer',
  end: 'Your inventory',
  stopped: 'Stopped, nothing published',
  step: (n: number, name: string) => `Step ${n} of 5: ${name}`,
};

/** Node and wire colours and the three captions per stage, from FlowHeader.dc.html. The first
 *  caption is about the key and is passed in from the real connection state. "Updating every
 *  6 hours" is left out: the backend has no schedule. */
export const stages: Record<
  Stage,
  { num: number; name: string; nodes: [Node, Node, Node]; wires: [Node, Node]; notes: [string, string, string] }
> = {
  connect: { num: 2, name: 'Connect your account', nodes: ['live', '', ''], wires: ['', ''], notes: ['Add a read-only key', 'Will block every change', 'Nothing shared yet'] },
  plan: { num: 3, name: 'Approve the plan', nodes: ['ok', 'live', ''], wires: ['ok', ''], notes: ['Key connected', 'Checking the plan', 'Nothing shared yet'] },
  test: { num: 4, name: 'Safe test', nodes: ['ok', 'ok', 'live'], wires: ['ok', 'live'], notes: ['Key connected', 'Only reads allowed', 'Test data arriving'] },
  review: { num: 5, name: 'Approve the results', nodes: ['ok', 'ok', 'live'], wires: ['ok', 'ok'], notes: ['Key connected', 'All checks passed', 'Waiting for your approval'] },
  live: { num: 5, name: 'Live', nodes: ['ok', 'ok', 'ok'], wires: ['ok', 'ok'], notes: ['Key connected', 'Only reads allowed', 'Approved and saved'] },
};
