import { useSearchParams } from 'react-router-dom';

import { AppTile } from '../components/AppTile';
import { Badge } from '../components/Badge';
import { Button } from '../components/Button';
import { DataTable, type Column } from '../components/DataTable';
import { overview, renewalsPage as copy } from '../copy/dashboard';
import { useCalendly } from '../dashboard/live';
import { Dashboard } from '../dashboard/SampleBanner';
import { usd, yearlyValue, type SampleApp } from '../sample/portfolio';
import { AppDrawer } from './overview/Drawer';
import { renewalDate, renewalHealth, Renewals, upcomingRenewals } from './overview/Renewals';
import { RenewalValue } from './overview/RenewalValue';

const TONE = { good: 'ok', fair: 'warn', poor: 'risk' } as const;

export default function RenewalsPage() {
  const calendly = useCalendly();
  const [params, setParams] = useSearchParams();
  const open = params.get('app');
  const mode = params.get('view') === 'people' ? 'people' : 'detail';
  const rows = upcomingRenewals();

  const columns: Column<SampleApp>[] = [
    {
      key: 'app',
      header: copy.columns.app,
      render: (a) => (
        <div className="flex items-center gap-3">
          <AppTile name={a.name} />
          <div className="flex items-center gap-2 font-semibold">
            {a.name} <Badge tone="idle">{overview.live.sample}</Badge>
          </div>
        </div>
      ),
    },
    { key: 'date', header: copy.columns.date, render: (a) => renewalDate(a.renewsIn!) },
    { key: 'days', header: copy.columns.days, numeric: true, render: (a) => overview.renewals.in(a.renewsIn!) },
    {
      key: 'usage',
      header: copy.columns.usage,
      numeric: true,
      render: (a) => (a.people !== null && a.active !== null ? `${a.active} / ${a.people}` : overview.apps.noData),
    },
    {
      key: 'value',
      header: copy.columns.value,
      numeric: true,
      render: (a) => {
        const value = yearlyValue(a);
        return value === null ? copy.notKnown : usd(value);
      },
    },
    {
      key: 'health',
      header: copy.columns.health,
      render: (a) => {
        const h = renewalHealth(a);
        return <Badge tone={TONE[h]}>{overview.renewals.health[h]}</Badge>;
      },
    },
    {
      key: 'action',
      header: copy.columns.action,
      render: (a) => (
        <Button variant="secondary" small onClick={() => setParams({ app: a.id })}>
          {copy.review}
        </Button>
      ),
    },
  ];

  return (
    <Dashboard>
      <div className="flex flex-col gap-1.5">
        <h1 className="h1">{copy.title}</h1>
        <p className="lede">{copy.lede}</p>
      </div>
      <RenewalValue apps={rows} />
      <Renewals onOpen={(id) => setParams({ app: id })} />
      <section aria-labelledby="upcoming-renewals-h" className="panel px-6 pb-4 pt-5">
        <h2 id="upcoming-renewals-h" className="h2 mb-3">{copy.tableTitle}</h2>
        <div className="overflow-x-auto">
          <DataTable
            caption={copy.tableTitle}
            columns={columns}
            rows={rows}
            rowKey={(a) => a.id}
            empty={<p className="small py-4">{overview.renewals.empty}</p>}
          />
        </div>
      </section>
      {open && <AppDrawer id={open} mode={mode} calendly={calendly} onClose={() => setParams({})} />}
    </Dashboard>
  );
}
