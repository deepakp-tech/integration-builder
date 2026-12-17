import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, Route, Routes, useLocation } from 'react-router-dom';

import { api } from './api/client';
import type { Job } from './api/types';
import { buttonClass } from './components/Button';
import { Sidebar } from './components/Sidebar';
import { StateMessage } from './components/StateMessage';
import { placeholder } from './copy/common';

// Dev builds only: the condition is replaced at build time, so the page isn't shipped.
const DevStates = import.meta.env.DEV ? lazy(() => import('./dev/States')) : null;

const SCREENS = [
  '/', '/people', '/people/:id', '/connect', '/jobs/:id/plan', '/jobs/:id/progress',
  '/jobs/:id/results', '/jobs/:id/detail',
];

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
              {SCREENS.map((path) => (
                <Route key={path} path={path} element={<Placeholder />} />
              ))}
              {DevStates && <Route path="/dev/states" element={<DevStates />} />}
              <Route path="*" element={<Placeholder title={placeholder.notFoundTitle} />} />
            </Routes>
          </Suspense>
        </div>
      </main>
    </div>
  );
}
