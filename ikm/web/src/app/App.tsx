import { lazy, Suspense } from 'react';
import { Navigate, Routes, Route } from 'react-router-dom';
import Shell from '../components/layout/Shell';
import { PageSkeleton } from '../components/ui';
import Landing from '../routes/Landing';
import Concepts from '../routes/Concepts';
import KbArea from '../routes/KbArea';
import Privacy from '../routes/Privacy';
import NotFound from '../routes/NotFound';

// Lazy loading: graph (canvas), concept page (markdown) and chat do not weigh on startup (§15.5).
const Concept = lazy(() => import('../routes/Concept'));
const GraphPage = lazy(() => import('../routes/GraphPage'));
const Chat = lazy(() => import('../routes/Chat'));
const Learn = lazy(() => import('../routes/Learn'));
const Plans = lazy(() => import('../routes/Plans'));
const PlanView = lazy(() => import('../routes/PlanView'));
const Today = lazy(() => import('../routes/Today'));
const Status = lazy(() => import('../routes/Status'));
const Tours = lazy(() => import('../routes/Tours'));

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route element={<Shell />}>
        <Route path="concepts" element={<Concepts />} />
        <Route path="kb" element={<Navigate to="/concepts" replace />} />
        <Route path="kb/:area" element={<KbArea />} />
        <Route path="kb/c/:uid/:slug" element={<Suspense fallback={<PageSkeleton />}><Concept /></Suspense>} />
        <Route path="graph" element={<Suspense fallback={<PageSkeleton />}><GraphPage /></Suspense>} />
        <Route path="graph/view/:uid" element={<Suspense fallback={<PageSkeleton />}><GraphPage /></Suspense>} />
        <Route path="plan" element={<Suspense fallback={<PageSkeleton />}><Plans /></Suspense>} />
        <Route path="plan/:id" element={<Suspense fallback={<PageSkeleton />}><PlanView /></Suspense>} />
        <Route path="plan/:id/today" element={<Suspense fallback={<PageSkeleton />}><Today /></Suspense>} />
        <Route path="learn" element={<Suspense fallback={<PageSkeleton />}><Learn /></Suspense>} />
        <Route path="learn/:uid" element={<Suspense fallback={<PageSkeleton />}><Learn /></Suspense>} />
        <Route path="status" element={<Suspense fallback={<PageSkeleton />}><Status /></Suspense>} />
        <Route path="tours/:id" element={<Suspense fallback={<PageSkeleton />}><Tours /></Suspense>} />
        <Route path="chat" element={<Suspense fallback={<PageSkeleton />}><Chat /></Suspense>} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
