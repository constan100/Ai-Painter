import React from 'react';
import { langPath, studioPath } from '../api';
import { lang, t } from '../i18n';
import { useAccess } from './Access';

const TAB_ICONS = {
  studio: <><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z" /><path d="M19 17l.7 1.8 1.8.7-1.8.7L19 22l-.7-1.8-1.8-.7 1.8-.7L19 17z" /></>,
  gallery: <><rect x="3.5" y="3.5" width="7" height="7" rx="1" /><rect x="13.5" y="3.5" width="7" height="7" rx="1" /><rect x="3.5" y="13.5" width="7" height="7" rx="1" /><rect x="13.5" y="13.5" width="7" height="7" rx="1" /></>,
};

export function Header({ page, state, theme, onToggleTheme }) {
  const engine = state?.generator;
  const { visitor, offline, checking } = useAccess();
  return <>
  <header className="site-header">
    <a className="brand" href={studioPath('/')} aria-label={t('header.home')}>
      <span className="brand-copy">
        <strong className="wordmark"><span className="sr-only">Nocturne</span><span aria-hidden="true">N<svg className="wordmark-star" viewBox="0 0 100 100" focusable="false"><path d="M50 8C52.5 36 64 47.5 92 50C64 52.5 52.5 64 50 92C47.5 64 36 52.5 8 50C36 47.5 47.5 36 50 8Z" fill="currentColor" /></svg>CTURNE</span></strong>
        <small>{t('header.tagline')}</small>
      </span>
    </a>
    <nav aria-label={t('header.mainNav')}>
      <a className={page === 'studio' ? 'selected' : ''} href={studioPath('/')} aria-current={page === 'studio' ? 'page' : undefined}>{t('nav.studio')}</a>
      <a className={page === 'gallery' ? 'selected' : ''} href={studioPath('/gallery')} aria-current={page === 'gallery' ? 'page' : undefined}>{t('nav.gallery')}</a>
    </nav>
    <div className="header-tools">
      <a className="lang-switch" href={langPath(lang === 'fr' ? 'en' : 'fr')} hrefLang={lang === 'fr' ? 'en' : 'fr'} lang={lang === 'fr' ? 'en' : 'fr'} aria-label={t('lang.switchAria')} title={t('lang.switchLabel')}>{t('lang.switchShort')}</a>
      <button type="button" className="theme-toggle" data-mode={theme} onClick={onToggleTheme} aria-label={theme === 'light' ? t('theme.toDark') : t('theme.toLight')} title={theme === 'light' ? t('theme.darkTitle') : t('theme.lightTitle')}><svg className="tt-icon tt-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.2" /><path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4M5.3 5.3l1.7 1.7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7" /></svg><svg className="tt-icon tt-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 14.6A8.3 8.3 0 0 1 9.4 4 8.3 8.3 0 1 0 20 14.6Z" /></svg></button>
      <div className={`engine-badge ${checking ? 'is-checking' : offline ? 'is-offline' : 'is-online'}`} title={!offline && !visitor && engine ? `${engine.backend || 'LOCAL'} · ${engine.model || 'painting engine'}` : undefined}><i /> <span>{checking ? t('engine.checking') : offline ? t('engine.offline') : t('engine.online')}</span></div>
    </div>
  </header>
  {/* Phones: the two pages move to a thumb-reach bar at the bottom (the top links are hidden by CSS). */}
  <nav className="tab-bar" aria-label={t('header.pages')}>
    {[['studio', t('nav.studio'), '/'], ['gallery', t('nav.gallery'), '/gallery']].map(([id, label, path]) => <a key={id} href={studioPath(path)} className={page === id ? 'on' : ''} aria-current={page === id ? 'page' : undefined}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{TAB_ICONS[id]}</svg><span>{label}</span>
    </a>)}
  </nav>
  </>;
}
