import type { ExpectedCount } from '../api/types';

/** "20", "40-50", or empty for "not sure". Null: not understood. */
export function parseExpected(text: string): ExpectedCount | null {
  const value = text.trim();
  if (!value) return { kind: 'unsure' };
  const match = /^(\d+)(?:\s*(?:-|–|to)\s*(\d+))?$/.exec(value);
  if (!match) return null;
  const low = Number(match[1]);
  if (match[2] === undefined) return { kind: 'exact', value: low };
  const high = Number(match[2]);
  return low <= high ? { kind: 'range', min: low, max: high } : null;
}

/** The server's count rule (app/approvals.py): apart by more than max(20%, 5) from the nearest
 *  bound. The server decides; this only shows the acknowledgment early. */
export function isMismatch(found: number | null, expected: ExpectedCount): boolean {
  if (expected.kind === 'unsure') return false;
  if (found === null) return true;
  const [low, high] = expected.kind === 'exact' ? [expected.value, expected.value] : [expected.min, expected.max];
  if (found >= low && found <= high) return false;
  const bound = found < low ? low : high;
  return Math.abs(found - bound) > Math.max(0.2 * bound, 5);
}
