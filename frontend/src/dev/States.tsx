import type { ReactNode } from 'react';

import { Banner } from '../components/Banner';
import { Button } from '../components/Button';
import { ConnectionLine } from '../components/ConnectionLine';
import { Field } from '../components/Field';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';

function State({ title, when, children }: { title: string; when: string; children: ReactNode }) {
  return (
    <section className="panel px-6 py-5">
      <h2 className="h2">{title}</h2>
      <p className="small mb-3.5 mt-0.5">{when}</p>
      {children}
    </section>
  );
}

const small = (label: string, variant: 'primary' | 'secondary' | 'quiet' = 'secondary') => (
  <Button variant={variant} small={variant !== 'quiet'}>{label}</Button>
);

export default function DevStates() {
  return (
    <div className="flex flex-col gap-7">
      <div className="flex flex-col gap-1.5">
        <h1 className="h1">Every state says what happened and what to do next</h1>
        <p className="lede">Empty, loading, error and paused states use the same banners, badges and buttons as the rest of the app. None is a dead end.</p>
      </div>
      <div className="grid grid-cols-2 gap-5">
        <State title="Overview, first visit" when="No apps found yet">
          <StateMessage title="Find the apps your company uses" actions={<>{small('Upload export')}{small('Connect sign-in provider', 'primary')}</>}>
            Connect your sign-in provider or upload a finance export. We'll list every app we find.
          </StateMessage>
        </State>
        <State title="Loading the app list" when="Shapes match the real rows, so nothing jumps">
          <SkeletonRows label="Loading applications" />
        </State>
        <State title="Reading the app's documentation" when="After the admin names an app">
          <div className="mb-3"><ConnectionLine nodes={['live', '', '']} wires={['live', '']} /></div>
          <div role="status" className="font-semibold">Reading Calendly's documentation</div>
          <p className="small mt-0.5">Usually under a minute. Next, you'll add a read-only key.</p>
        </State>
        <State title="No API description found" when="Handed to an engineer automatically">
          <Banner tone="info" title="This one needs an engineer">
            We couldn't find a machine-readable API description for this app. We've sent an engineer everything they need, and you'll get an email when it's ready.
          </Banner>
        </State>
        <State title="Key not accepted" when="The app rejected the key during Test connection">
          <Field label="Access key" type="password" defaultValue="cal_pat_xxxxxxxx" error="Calendly didn't accept this key. Check you copied all of it, or create a new key." />
        </State>
        <State title="Missing permission" when="The key works but can't see some data">
          <Banner tone="warn" title="Your key can't see meetings" actions={small('Test again')}>
            In Calendly, add the "Read scheduled meetings" permission to this key, then test again.
          </Banner>
        </State>
        <State title="Connection expired" when="Updates stop until the admin reconnects">
          <Banner tone="warn" title="Your Calendly connection expired" actions={small('Reconnect')}>
            Reconnect it to keep data up to date. Your last data, from 3 days ago, is still shown.
          </Banner>
        </State>
        <State title="Paused for review" when="The user count dropped by more than 20%">
          <Banner tone="warn" title="Zoom's user count dropped from 298 to 231" actions={<>{small('Review count')}{small('Keep the new count', 'quiet')}</>}>
            We've paused updates until you confirm it's correct.
          </Banner>
        </State>
        <State title="The app changed how it sends data" when="A field the connection relies on disappeared">
          <Banner tone="risk" title="Calendly changed how it sends data">
            We've paused updates and alerted an engineer. Your last good data, from 12 December, is still shown and marked as not current.
          </Banner>
        </State>
        <State title="Safe test didn't pass" when="After the repair attempts run out">
          <Banner tone="info" title="This connection needs an engineer" actions={small('See what we checked', 'quiet')}>
            The safe test found a problem we couldn't fix automatically. Nothing changed in Calendly, and an engineer has the full details.
          </Banner>
        </State>
        <State title="Live updates paused" when="The progress feed lost its connection">
          <Banner tone="warn" title="Live updates paused" actions={small('Reconnect now')}>
            The test is still running. Reconnecting in 5 seconds.
          </Banner>
        </State>
        <State title="Partial view" when="Shown wherever that app's numbers appear">
          <Banner tone="info" title="You're seeing only part of your organization" actions={small('Fix access')}>
            This connection uses a regular user's key. Reconnect with an admin or owner key to see everyone.
          </Banner>
        </State>
      </div>
    </div>
  );
}
