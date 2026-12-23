import { BackgroundControls, BackgroundLoop } from '../components/BackgroundLoop';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { readStored, request, send, writeStored } from '../api';
import { useAccess } from '../components/Access';
import { ArtworkCard } from '../components/ArtworkCard';
import { useToast } from '../components/Toasts';
import { t } from '../i18n';
import { FilterDrawer, applyFilters, countActive, emptyFilters, styleName } from '../components/FilterDrawer';

const sorters = {
  newest: () => 0,
  oldest: (a, b) => (a.__i < b.__i ? 1 : -1),
  title: (a, b) => String(a.title || '').localeCompare(String(b.title || '')),
  style: (a, b) => String(a.style || '').localeCompare(String(b.style || '')) || String(a.title || '').localeCompare(String(b.title || '')),
};

const PAGE_SIZES = [12, 24, 48];

// 1 … 4 5 [6] 7 8 … 20: always the ends and a window around the current page.
function pageItems(page, count) {
  const keep = new Set([1, count, page - 1, page, page + 1]);
  if (page <= 3) { keep.add(2); keep.add(3); keep.add(4); }
  if (page >= count - 2) { keep.add(count - 1); keep.add(count - 2); keep.add(count - 3); }
  const sorted = [...keep].filter(n => n >= 1 && n <= count).sort((a, b) => a - b);
  return sorted.flatMap((n, i) => (i && n - sorted[i - 1] > 1 ? ['gap-' + n, n] : [n]));
}

function Pagination({ page, count, onPage }) {
  if (count <= 1) return null;
  return <nav className="pagination" aria-label={t('gallery.pages')}>
    <button type="button" className="page-step" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label={t('gallery.prevPageAria')}>{t('gallery.prevPage')}</button>
    <ol>
      {pageItems(page, count).map(item => (typeof item === 'string'
        ? <li key={item} className="page-gap" aria-hidden="true">…</li>
        : <li key={item}><button type="button" className={item === page ? 'chosen' : ''} aria-current={item === page ? 'page' : undefined} aria-label={t('gallery.page', { n: item })} onClick={() => onPage(item)}>{item}</button></li>))}
    </ol>
    <button type="button" className="page-step" disabled={page >= count} onClick={() => onPage(page + 1)} aria-label={t('gallery.nextPageAria')}>{t('gallery.nextPage')}</button>
  </nav>;
}

function Skeletons() {
  return <div className="gallery-grid constellation-grid" aria-hidden="true">{Array.from({ length: 6 }, (_, index) => <div key={index} className="art-card skeleton-card"><div className="skeleton-image" /><div className="skeleton-line" /><div className="skeleton-line short" /></div>)}</div>;
}

export function GalleryPage() {
  const { visitor, offline } = useAccess();
  const toast = useToast();
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState(() => ({ ...emptyFilters, ...readStored('nocturne.gallery.filters', {}) }));
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [sort, setSort] = useState(() => readStored('nocturne.gallery.sort', 'newest'));
  const [pageSize, setPageSize] = useState(() => (PAGE_SIZES.includes(Number(readStored('nocturne.gallery.pageSize', 12))) ? Number(readStored('nocturne.gallery.pageSize', 12)) : 12));
  // The page survives a trip to a painting's detail page and back (same tab only).
  const [page, setPage] = useState(() => Number(sessionStorage.getItem('nocturne.gallery.page')) || 1);
  const top = useRef(null);
  const [artworks, setArtworks] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { request('/api/gallery').then(data => setArtworks(data.artworks || [])).catch(err => { setError(err.message); setArtworks([]); }); }, []);
  useEffect(() => writeStored('nocturne.gallery.sort', sort), [sort]);
  useEffect(() => writeStored('nocturne.gallery.filters', filters), [filters]);
  useEffect(() => writeStored('nocturne.gallery.pageSize', pageSize), [pageSize]);

  async function toggleFavorite(item) {
    const next = !item.favorite;
    setArtworks(list => list.map(art => art.artwork_id === item.artwork_id ? { ...art, favorite: next } : art));
    try { await send('/api/favorite', { artwork_id: item.artwork_id, favorite: next }); toast(next ? t('gallery.favAdded') : t('gallery.favRemoved')); }
    catch (err) {
      setArtworks(list => list.map(art => art.artwork_id === item.artwork_id ? { ...art, favorite: !next } : art));
      toast(err.message, 'error');
    }
  }

  const list = artworks || [];
  const nowStamp = useMemo(() => Date.now(), [filters.dateRange, artworks]);
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const rows = list.map((item, index) => ({ ...item, __i: index }))
      .filter(item => (!needle || `${item.title} ${item.subject} ${item.style} ${item.run_id}`.toLowerCase().includes(needle))
        && applyFilters(item, filters, nowStamp));
    return sort === 'newest' ? rows : rows.sort(sorters[sort]);
  }, [list, query, filters, nowStamp, sort]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pageCount);
  const visible = filtered.slice((current - 1) * pageSize, current * pageSize);
  useEffect(() => { if (artworks) sessionStorage.setItem('nocturne.gallery.page', String(current)); }, [current, artworks]);
  const firstFilters = useRef(true);
  useEffect(() => { if (firstFilters.current) { firstFilters.current = false; return; } setPage(1); }, [query, filters, sort, pageSize]);
  const goToPage = next => { setPage(next); top.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' }); };
  const styles = useMemo(() => {
    const counts = new Map();
    list.forEach(item => { const name = styleName(item); if (name) counts.set(name, (counts.get(name) || 0) + 1); });
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [list]);
  const bounds = useMemo(() => {
    const sizes = list.map(item => Math.max(Number(item.width) || 0, Number(item.height) || 0)).filter(Boolean);
    return sizes.length ? { min: Math.floor(Math.min(...sizes) / 64) * 64, max: Math.ceil(Math.max(...sizes) / 64) * 64 } : { min: 0, max: 0 };
  }, [list]);
  const activeCount = countActive(filters, bounds);
  const hasIncomplete = list.some(item => item.status !== 'completed');

  return <main className="subpage gallery-page">
    <div className="gallery-hero">
      {/* The same looping paintings as the home page. */}
      <BackgroundLoop className="gallery-banner" />
      <BackgroundControls />
      <div className="gallery-intro"><div><p className="eyebrow">{t('gallery.collection', { n: list.length })}</p><h1>{t('gallery.title')}</h1><p>{t('gallery.lead')}</p></div>
        <label className="search-box gallery-search"><span aria-hidden="true">⌕</span><input aria-label={t('gallery.searchLabel')} value={query} onChange={event => setQuery(event.target.value)} placeholder={t('gallery.searchPlaceholder')} /></label>
      </div>
    </div>
    <div className="gallery-tools constellation-tools" ref={top}>
      <button type="button" className={`filter-open ${activeCount ? 'active' : ''}`} onClick={() => setDrawerOpen(true)} aria-haspopup="dialog" aria-expanded={drawerOpen}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" /></svg> {t('gallery.filters')}{activeCount > 0 && <b>{activeCount}</b>}
      </button>
      <div className="gallery-meta">
        <label className="sort-select"><span>{t('gallery.sort')}</span><select value={sort} onChange={event => setSort(event.target.value)} aria-label={t('gallery.sortLabel')}><option value="newest">{t('gallery.newest')}</option><option value="oldest">{t('gallery.oldest')}</option><option value="title">{t('gallery.byTitle')}</option><option value="style">{t('gallery.byStyle')}</option></select></label>
        <label className="sort-select"><span>{t('gallery.perPage')}</span><select value={pageSize} onChange={event => setPageSize(Number(event.target.value))} aria-label={t('gallery.perPageLabel')}>{PAGE_SIZES.map(size => <option key={size} value={size}>{size}</option>)}</select></label>
        <span className="collection-count" role="status">{filtered.length > pageSize ? t('gallery.range', { from: (current - 1) * pageSize + 1, to: Math.min(filtered.length, current * pageSize), total: filtered.length }) : t('gallery.count', { n: filtered.length })}</span>
      </div>
    </div>
    {error && <p className="error-message" role="alert">{error}</p>}
    {artworks === null ? <Skeletons /> : filtered.length ? <><div className="gallery-grid constellation-grid">{visible.map(item => <ArtworkCard key={item.artwork_id} item={item} compact className="constellation-card" onToggleFavorite={visitor || offline ? undefined : toggleFavorite} />)}</div><Pagination page={current} count={pageCount} onPage={goToPage} /></> : <div className="empty-archive">{filters.favorites && !list.some(item => item.favorite) ? t('gallery.emptyFav') : list.length ? (activeCount ? <>{t('gallery.noMatchFilters')} <button type="button" className="link-button" onClick={() => setFilters({ ...emptyFilters })}>{t('gallery.resetFilters')}</button></> : t('gallery.noMatchSearch')) : t('gallery.empty')}</div>}
  <FilterDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} filters={filters} onChange={setFilters} styles={styles} bounds={bounds} resultCount={filtered.length} hasIncomplete={hasIncomplete} />
  </main>;
}
