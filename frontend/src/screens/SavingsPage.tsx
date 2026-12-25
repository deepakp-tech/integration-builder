import { useSearchParams } from 'react-router-dom';

import { savingsPage as copy } from '../copy/dashboard';
import { useCalendly } from '../dashboard/live';
import { Dashboard } from '../dashboard/SampleBanner';
import { AppDrawer } from './overview/Drawer';
import { Savings } from './overview/Savings';
import { SavingsTotal } from './overview/SavingsTotal';

export default function SavingsPage() {
  const calendly = useCalendly();
  const [params, setParams] = useSearchParams();
  const open = params.get('app');
  const mode = params.get('view') === 'people' ? 'people' : 'detail';

  return (
    <Dashboard>
      <div className="flex flex-col gap-1.5">
        <h1 className="h1">{copy.title}</h1>
        <p className="lede">{copy.lede}</p>
      </div>
      <SavingsTotal />
      <Savings calendly={calendly} onReview={(id) => setParams({ app: id, view: 'people' })} />
      {open && <AppDrawer id={open} mode={mode} calendly={calendly} onClose={() => setParams({})} />}
    </Dashboard>
  );
}
