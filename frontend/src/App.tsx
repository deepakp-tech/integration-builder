import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { Link, Route, Routes, useLocation } from 'react-router-dom';

import { api } from './api/client';
import type { Job } from './api/types';
import { buttonClass } from './components/Button';
import { PaletteDialog, useShortcut, type Command } from './components/CommandPalette';
import { ToastProvider } from './components/Toasts';
import { palette } from './copy/dashboard';
import { APPS, PEOPLE } from './sample/portfolio';
import { Sidebar } from './components/Sidebar';
import { StateMessage } from './components/StateMessage';
import { placeholder } from './copy/common';
import Connect from './screens/Connect';
import Detail from './screens/Detail';
import Overview from './screens/Overview';
import Person from './screens/Person';
import Plan from './screens/Plan';
import Progress from './screens/Progress';
import Results from './screens/Results';

// Dev builds only: the condition is replaced at build time, so the page isn't shipped.
const DevStates = import.meta.env.DEV ? lazy(() => import('./dev/States')) : null;

// Calendly is listed without sample detail: its screen shows live data or a prompt to connect.
const COMMANDS: Command[] = [
  { id: 'connect', label: palette.connect, kind: palette.action, to: '/connect', sample: false },
  { id: 'app-calendly', label: 'Calendly', kind: palette.apps, to: '/?app=calendly', sample: false },
  ...APPS.map((a) => ({ id: `app-${a.id}`, label: a.name, kind: palette.apps, to: `/?app=${a.id}`, sample: true })),
  ...PEOPLE.map((p) => ({ id: `person-${p.id}`, label: p.name, kind: palette.people, to: `/people/${p.id}`, sample: true })),
];
const SAMPLE_ATTENTION = APPS.filter((a) => a.group === 'attention').length;

function Placeholder({ title = placeholder.title }: { title?: string }) {
  return (
    <StateMessage
      title={title}
      actions={<Link to="/" className={buttonClass('secondary', true)}>{placeholder.back}</Link>}
    />
  );
}

/** Jobs for the sidebar, re-read on each navigation. If the list can't be read the sidebar just
 *  has no current job; the screens report their own errors. */
function useJobs(): Job[] {
  const [jobs, setJobs] = useState<Job[]>([]);
  const { pathname } = useLocation();
  useEffect(() => {
    let live = true;
    api.listJobs().then((j) => live && setJobs(j), () => undefined);
    return () => {
      live = false;
    };
  }, [pathname]);
  return jobs;
}

export function App() {
  const jobs = useJobs();
  const [searching, setSearching] = useState(false);
  const toggle = useCallback(() => setSearching((s) => !s), []);
  useShortcut(toggle);
  return (
    <ToastProvider>
      <div className="shell min-h-screen">
        <Sidebar jobs={jobs} extraAttention={SAMPLE_ATTENTION} onSearch={toggle} />
        <main className="main">
          <div className="wrap">
            <Suspense fallback={null}>
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/people" element={<Person />} />
                <Route path="/people/:id" element={<Person />} />
                <Route path="/connect" element={<Connect />} />
                <Route path="/jobs/:id/plan" element={<Plan />} />
                <Route path="/jobs/:id/progress" element={<Progress />} />
                <Route path="/jobs/:id/results" element={<Results />} />
                <Route path="/jobs/:id/detail" element={<Detail />} />
                {DevStates && <Route path="/dev/states" element={<DevStates />} />}
                <Route path="*" element={<Placeholder title={placeholder.notFoundTitle} />} />
              </Routes>
            </Suspense>
          </div>
        </main>
      </div>
      {searching && <PaletteDialog commands={COMMANDS} onClose={() => setSearching(false)} />}
    </ToastProvider>
  );
}
