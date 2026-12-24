import { StateMessage } from '../components/StateMessage';
import { myUsage } from '../copy/dashboard';
import { Dashboard } from '../dashboard/SampleBanner';
import { findPerson } from '../sample/portfolio';
import { Usage } from './person/Usage';

/** The only page an employee has. */
export default function MyUsage({ personId }: { personId: string | null }) {
  const person = personId ? findPerson(personId) : undefined;
  if (person) return <Usage person={person} own />;
  return (
    <Dashboard>
      <h1 className="h1">{myUsage.title}</h1>
      <StateMessage title={myUsage.none} />
    </Dashboard>
  );
}
