import { Badge } from '../../components/Badge';
import { overview, savingsPage } from '../../copy/dashboard';
import { savingsTotal, usd } from '../../sample/portfolio';

const copy = savingsPage.total;

function Figure({ label, value, note, estimate, large }: { label: string; value: string; note?: string; estimate?: boolean; large?: boolean }) {
  return (
    <div>
      <div className="text-sm font-semibold">{label}</div>
      <div className={`num font-bold ${large ? 'text-hero' : 'text-figure'}`}>
        {value} {estimate && <Badge tone="warn">{overview.kpis.estimate}</Badge>}
      </div>
      {note && <div className="text-sm">{note}</div>}
    </div>
  );
}

/** The dashboard's savings figure, with what it adds up to over a year. */
export function SavingsTotal() {
  const { seats, monthly } = savingsTotal();
  return (
    <section aria-label={copy.label} className="kpi-hero rounded-lg bg-brand px-6 py-5 text-paper shadow-card">
      <div className="grid items-start gap-x-6 gap-y-4 lg:grid-cols-3">
        <Figure label={copy.monthly} value={usd(monthly)} note={copy.note} estimate large />
        <Figure label={copy.yearly} value={usd(monthly * 12)} note={copy.yearlyNote} estimate />
        <Figure label={copy.seats} value={seats.toLocaleString('en-US')} note={copy.seatsNote} />
      </div>
    </section>
  );
}
