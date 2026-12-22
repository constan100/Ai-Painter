import React from 'react';
import { studioPath } from '../api';

const TAB_ICONS = {
  studio: <><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z" /><path d="M19 17l.7 1.8 1.8.7-1.8.7L19 22l-.7-1.8-1.8-.7 1.8-.7L19 17z" /></>,
  gallery: <><rect x="3.5" y="3.5" width="7" height="7" rx="1" /><rect x="13.5" y="3.5" width="7" height="7" rx="1" /><rect x="3.5" y="13.5" width="7" height="7" rx="1" /><rect x="13.5" y="13.5" width="7" height="7" rx="1" /></>,
};

export function Header({ page, state, theme, onToggleTheme }) {
  const engine = state?.generator;
  return <>
  <header className="site-header">
    <a className="brand" href={studioPath('/')} aria-label="Nocturne Studio home">
      <span className="brand-copy">
        <strong className="wordmark"><span className="sr-only">Nocturne</span><span aria-hidden="true">N<svg className="wordmark-star" viewBox="0 0 100 100" focusable="false"><path d="M50 8C52.5 36 64 47.5 92 50C64 52.5 52.5 64 50 92C47.5 64 36 52.5 8 50C36 47.5 47.5 36 50 8Z" fill="currentColor" /></svg>CTURNE</span></strong>
        <small>Painter Studio</small>
      </span>
    </a>
    <nav aria-label="Main navigation">
      <a className={page === 'studio' ? 'selected' : ''} href={studioPath('/')} aria-current={page === 'studio' ? 'page' : undefined}>Studio</a>
      <a className={page === 'gallery' ? 'selected' : ''} href={studioPath('/gallery')} aria-current={page === 'gallery' ? 'page' : undefined}>Gallery</a>
    </nav>
    <div className="header-tools">
      <button type="button" className="theme-toggle" onClick={onToggleTheme} aria-label={theme === 'light' ? 'Switch to the dark theme' : 'Switch to the light theme'} title={theme === 'light' ? 'Dark theme' : 'Light theme'}>{theme === 'light' ? '☾' : '☀'}</button>
      <div className="engine-badge"><i /> <span>{engine?.backend || 'LOCAL'} · {engine?.model || 'painting engine'}</span></div>
    </div>
  </header>
  {/* Phones: the two pages move to a thumb-reach bar at the bottom (the top links are hidden by CSS). */}
  <nav className="tab-bar" aria-label="Pages">
    {[['studio', 'Studio', '/'], ['gallery', 'Gallery', '/gallery']].map(([id, label, path]) => <a key={id} href={studioPath(path)} className={page === id ? 'on' : ''} aria-current={page === id ? 'page' : undefined}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{TAB_ICONS[id]}</svg><span>{label}</span>
    </a>)}
  </nav>
  </>;
}
