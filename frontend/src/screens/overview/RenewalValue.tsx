import { Badge } from '../../components/Badge';
import { overview, renewalsPage } from '../../copy/dashboard';
import { usd, yearlyValue, type SampleApp } from '../../sample/portfolio';

const copy = renewalsPage.value;

/** What the renewing apps cost a year in total. Apps without a known value are named as missing,
 *  never added as zero. */
export function RenewalValue({ apps }: { apps: SampleApp[] }) {
  if (apps.length === 0) return null;
  const values = apps.map(yearlyValue).filter((v) => v !== null);
  const missing = apps.length - values.length;
  return (
    <section aria-label={copy.label} className="panel px-6 py-5">
      <div className="small">{copy.label}</div>
      {values.length === 0 ? (
        <div className="text-lg font-bold text-ink-3">{renewalsPage.notKnown}</div>
      ) : (
        <>
          <div className="num text-figure font-bold">
            {usd(values.reduce((n, v) => n + v, 0))} <Badge tone="warn">{overview.kpis.estimate}</Badge>
          </div>
          <div className="small">{copy.note(values.length)}</div>
        </>
      )}
      {missing > 0 && <div className="small">{copy.missing(missing)}</div>}
    </section>
  );
}
