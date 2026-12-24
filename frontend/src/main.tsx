import '@fontsource/public-sans/400.css';
import '@fontsource/public-sans/500.css';
import '@fontsource/public-sans/600.css';
import '@fontsource/public-sans/700.css';
import '@fontsource/ibm-plex-mono/400.css';
import '@fontsource/ibm-plex-mono/500.css';
import './styles/base.css';
import './styles/tokens.css';
import './styles/layout.css';

import { lazy, StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';

import { AuthGate } from './auth/AuthGate';
import { DemoAccess } from './auth/DemoAccess';

// Loaded after sign-in: the sample data is sized for the signed-in customer as it loads.
const App = lazy(() => import('./App').then((m) => ({ default: m.App })));

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <DemoAccess>
        <AuthGate>
          <Suspense fallback={null}>
            <App />
          </Suspense>
        </AuthGate>
      </DemoAccess>
    </BrowserRouter>
  </StrictMode>,
);
