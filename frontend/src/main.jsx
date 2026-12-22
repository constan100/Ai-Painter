import React, { useCallback, useEffect, useState } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import './style.css';
import './theme-noir.css';
import './improvements.css';
import { currentRoute, readStored, request, writeStored } from './api';
import { Header } from './components/Header';
import { ToastProvider } from './components/Toasts';
import { DetailPage } from './pages/DetailPage';
import { GalleryPage } from './pages/GalleryPage';
import { StudioPage } from './pages/StudioPage';

function initialTheme() {
  const stored = readStored('nocturne.theme', null);
  return stored || 'dark';
}

function App() {
  const [state, setState] = useState(null);
  const [page, setPage] = useState(currentRoute);
  const [theme, setTheme] = useState(initialTheme);
  const routePath = window.location.pathname.replace(/^\/ui(?=\/|$)/, '');
  const runId = page === 'detail' ? decodeURIComponent(routePath.slice('/run/'.length)) : '';
  const refresh = useCallback(async () => { const data = await request('/api/state'); setState(data); }, []);
  useEffect(() => {
    let alive = true;
    const poll = async () => { try { const data = await request('/api/state'); if (alive) setState(data); } catch { if (alive) setState(current => current); } };
    poll(); const timer = setInterval(poll, 1200);
    const onPop = () => setPage(currentRoute());
    window.addEventListener('popstate', onPop);
    return () => { alive = false; clearInterval(timer); window.removeEventListener('popstate', onPop); };
  }, []);
  // The new theme grows out of the toggle button as a circle; browsers without view transitions just fade.
  const toggleTheme = event => {
    const next = theme === 'light' ? 'dark' : 'light';
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const box = event?.currentTarget?.getBoundingClientRect();
    if (calm || !document.startViewTransition || !box) {
      if (!calm) { document.documentElement.classList.add('theme-fade'); setTimeout(() => document.documentElement.classList.remove('theme-fade'), 600); }
      setTheme(next);
      return;
    }
    const x = box.left + box.width / 2, y = box.top + box.height / 2;
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    const transition = document.startViewTransition(() => flushSync(() => setTheme(next)));
    transition.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 700, easing: 'cubic-bezier(.4,0,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {});
  };
  useEffect(() => { document.documentElement.dataset.theme = theme; writeStored('nocturne.theme', theme); }, [theme]);
  return <div className={`app-shell ${page === 'studio' ? 'is-home' : ''} ${page === 'gallery' ? 'is-gallery' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <Header page={page === 'detail' ? 'gallery' : page} state={state} theme={theme} onToggleTheme={toggleTheme} />
    <div id="main-content" className="page-transition" key={page} tabIndex={-1}>
      {page === 'gallery' ? <GalleryPage /> : page === 'detail' ? <DetailPage runId={runId} /> : <StudioPage state={state} onRefresh={refresh} />}
    </div>
  </div>;
}

createRoot(document.getElementById('root')).render(<React.StrictMode><ToastProvider><App /></ToastProvider></React.StrictMode>);
