export type LineState = '' | 'ok' | 'warn' | 'risk' | 'live';

interface Props {
  nodes: [LineState, LineState, LineState];
  wires: [LineState, LineState];
  large?: boolean;
}

/** Decorative: the text next to it must say the same thing. */
export function ConnectionLine({ nodes, wires, large }: Props) {
  const node = large ? '!h-5 !w-5 !border-3' : '';
  const wire = large ? '!h-hair' : '';
  return (
    <div className={`conn ${large ? 'px-2' : ''}`} aria-hidden="true">
      <span className={`node ${nodes[0]} ${node}`} />
      <span className={`wire ${wires[0]} ${wire}`} />
      {/* the middle node is the safety layer: square-cornered */}
      <span className={`node ${nodes[1]} ${node} ${large ? '!rounded-safety' : ''}`} />
      <span className={`wire ${wires[1]} ${wire}`} />
      <span className={`node ${nodes[2]} ${node}`} />
    </div>
  );
}
