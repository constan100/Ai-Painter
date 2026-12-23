import React, { useCallback, useEffect, useState } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import './style.css';
import './theme-noir.css';
import './improvements.css';
import { currentRoute, readStored, request, routePathname, writeStored } from './api';
import { Header } from './components/Header';
import { Footer } from './components/Footer';
import { AccessContext } from './components/Access';
import { Login } from './components/Login';
import { ToastProvider } from './components/Toasts';
import { t } from './i18n';
import { DetailPage } from './pages/DetailPage';
import { GalleryPage } from './pages/GalleryPage';
import { StudioPage } from './pages/StudioPage';

const ACCESS_KEY = 'nocturne.access';

function initialTheme() {
  const stored = readStored('nocturne.theme', null);
  return stored || 'dark';
}

function App() {
  const [state, setState] = useState(null);
  const [page, setPage] = useState(currentRoute);
  const [theme, setTheme] = useState(initialTheme);
  // Moving between pages reloads the app, so the last known access state is remembered to avoid a green-then-red flash.
  const remembered = readStored(ACCESS_KEY, null);
  const [visitor, setVisitor] = useState(Boolean(remembered?.visitor));   // not signed in: may browse the examples, cannot paint
  const [offline, setOffline] = useState(Boolean(remembered?.offline));   // the computer that paints is switched off
  const [checking, setChecking] = useState(!remembered);                  // nothing known yet: show a neutral badge
  const [unlocking, setUnlocking] = useState(false);
  const routePath = routePathname();
  const runId = page === 'detail' ? decodeURIComponent(routePath.slice('/run/'.length)) : '';
  const refresh = useCallback(async () => { const data = await request('/api/state'); setState(data); }, []);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try { const data = await request('/api/state'); if (alive) { setState(data); setOffline(Boolean(data.offline)); setVisitor(Boolean(data.visitor)); setChecking(false); writeStored(ACCESS_KEY, { offline: Boolean(data.offline), visitor: Boolean(data.visitor) }); } }
      catch (error) { if (alive) { setState(current => current); if (error.offline) { setOffline(true); writeStored(ACCESS_KEY, { offline: true, visitor: false }); } setChecking(false); } }
    };
    // Trying to paint or change something as a visitor asks for the password.
    const onLock = () => setUnlocking(true);
    window.addEventListener('painter-auth', onLock);
    poll(); const timer = setInterval(poll, 1200);
    const onPop = () => setPage(currentRoute());
    window.addEventListener('popstate', onPop);
    return () => { alive = false; clearInterval(timer); window.removeEventListener('popstate', onPop); window.removeEventListener('painter-auth', onLock); };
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
  // Keep the tab title and description right when the page changes without a reload.
  useEffect(() => {
    const key = page === 'gallery' ? 'gallery' : 'studio';
    document.title = t(`meta.${key}.title`);
    document.querySelector('meta[name="description"]')?.setAttribute('content', t(`meta.${key}.description`));
    // Single paintings come from the studio, not from this site: keep them out of search results.
    let robots = document.querySelector('meta[name="robots"]');
    if (page === 'detail') {
      if (!robots) { robots = document.createElement('meta'); robots.name = 'robots'; document.head.appendChild(robots); }
      robots.content = 'noindex';
    } else robots?.remove();
  }, [page]);
  useEffect(() => { document.documentElement.dataset.theme = theme; writeStored('nocturne.theme', theme); }, [theme]);
  const access = { visitor, offline, checking, unlock: () => setUnlocking(true) };
  return <AccessContext.Provider value={access}><div className={`app-shell ${page === 'studio' ? 'is-home' : ''} ${page === 'gallery' ? 'is-gallery' : ''}`}>
    <a className="skip-link" href="#main-content">{t('a11y.skip')}</a>
    <Header page={page === 'detail' ? 'gallery' : page} state={state} theme={theme} onToggleTheme={toggleTheme} />
    <div id="main-content" className="page-transition" key={page} tabIndex={-1}>
      {page === 'gallery' ? <GalleryPage /> : page === 'detail' ? <DetailPage runId={runId} /> : <StudioPage state={state} onRefresh={refresh} />}
    </div>
    <Footer overlay={page === 'studio'} />
    {unlocking && <Login onDone={() => window.location.reload()} onCancel={() => setUnlocking(false)} />}
  </div></AccessContext.Provider>;
}

createRoot(document.getElementById('root')).render(<React.StrictMode><ToastProvider><App /></ToastProvider></React.StrictMode>);
