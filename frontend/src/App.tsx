import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, Route, Routes, useLocation } from 'react-router-dom';

import { api } from './api/client';
import type { Job } from './api/types';
import { buttonClass } from './components/Button';
import { Sidebar } from './components/Sidebar';
import { StateMessage } from './components/StateMessage';
import { placeholder } from './copy/common';
import Connect from './screens/Connect';
import Detail from './screens/Detail';
import Plan from './screens/Plan';
import Progress from './screens/Progress';
import Results from './screens/Results';

// Dev builds only: the condition is replaced at build time, so the page isn't shipped.
const DevStates = import.meta.env.DEV ? lazy(() => import('./dev/States')) : null;

const PLACEHOLDERS = ['/', '/people', '/people/:id']; // dashboards: Phase 3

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
  return (
    <div className="shell min-h-screen">
      <Sidebar jobs={jobs} />
      <main className="main">
        <div className="wrap">
          <Suspense fallback={null}>
            <Routes>
              {PLACEHOLDERS.map((path) => (
                <Route key={path} path={path} element={<Placeholder />} />
              ))}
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
  );
}
