import React, { useEffect, useRef } from 'react';
import { styleLabel, t } from '../i18n';

export const DATE_RANGES = [
  { id: 'any', label: t('date.any'), days: 0 },
  { id: 'today', label: t('date.today'), days: 1 },
  { id: '7', label: t('date.7'), days: 7 },
  { id: '30', label: t('date.30'), days: 30 },
];
export const ORIENTATIONS = ['landscape', 'portrait', 'square'];

export const emptyFilters = { styles: [], orientations: [], dateRange: 'any', minSide: null, favorites: false, hideIncomplete: false };

export const longSide = item => Math.max(Number(item.width) || 0, Number(item.height) || 0);
export function orientationOf(item) {
  const w = Number(item.width) || 0; const h = Number(item.height) || 0;
  if (!w || !h || Math.abs(w - h) / Math.max(w, h) < 0.04) return 'square';
  return w > h ? 'landscape' : 'portrait';
}
export const styleName = item => String(item.style || '').trim();
export const titleCase = text => text.replace(/\b\w/g, char => char.toUpperCase());

export function countActive(filters, bounds) {
  return filters.styles.length + filters.orientations.length + (filters.dateRange !== 'any' ? 1 : 0)
    + (filters.minSide != null && filters.minSide > bounds.min ? 1 : 0) + (filters.favorites ? 1 : 0) + (filters.hideIncomplete ? 1 : 0);
}

export function applyFilters(item, filters, now) {
  if (filters.styles.length && !filters.styles.includes(styleName(item))) return false;
  if (filters.orientations.length && !filters.orientations.includes(orientationOf(item))) return false;
  if (filters.minSide != null && longSide(item) < filters.minSide) return false;
  if (filters.favorites && !item.favorite) return false;
  if (filters.hideIncomplete && item.status !== 'completed') return false;
  if (filters.dateRange !== 'any') {
    const days = DATE_RANGES.find(range => range.id === filters.dateRange)?.days || 0;
    const stamp = Date.parse(item.completed_at || '');
    if (!stamp || now - stamp > days * 86400000) return false;
  }
  return true;
}

const toggle = (list, value) => (list.includes(value) ? list.filter(entry => entry !== value) : [...list, value]);

export function FilterDrawer({ open, onClose, filters, onChange, styles, bounds, resultCount, hasIncomplete }) {
  const panel = useRef(null);
  const opener = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    opener.current = document.activeElement;
    panel.current?.querySelector('button, input, select')?.focus();
    const onKey = event => {
      if (event.key === 'Escape') { onClose(); return; }
      if (event.key !== 'Tab' || !panel.current) return;
      const focusable = [...panel.current.querySelectorAll('button:not(:disabled), input, select')];
      if (!focusable.length) return;
      const first = focusable[0]; const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKey);
    const overflow = document.body.style.overflow; document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = overflow; opener.current?.focus?.(); };
  }, [open, onClose]);

  const set = patch => onChange({ ...filters, ...patch });
  const minSide = filters.minSide ?? bounds.min;
  const activeCount = countActive(filters, bounds);

  return <div className={`filter-drawer-root ${open ? 'open' : ''}`} aria-hidden={!open}>
    <div className="filter-dim" onClick={onClose} />
    <aside className="filter-drawer" ref={panel} role="dialog" aria-modal="true" aria-label={t('filters.title')} tabIndex={-1}>
      <header><h2>{t('filters.title')}</h2><button type="button" className="filter-close" onClick={onClose} aria-label={t('filters.close')}>✕</button></header>
      <div className="filter-body">
        <section>
          <h3>{t('filters.style')} {filters.styles.length > 0 && <span>{t('filters.selected', { n: filters.styles.length })}</span>}</h3>
          <div className="filter-pills">
            {styles.map(([name, count]) => <button key={name} type="button" className={filters.styles.includes(name) ? 'on' : ''} aria-pressed={filters.styles.includes(name)} onClick={() => set({ styles: toggle(filters.styles, name) })}>{titleCase(styleLabel(name))} <small>{count}</small></button>)}
          </div>
        </section>
        <section>
          <h3>{t('filters.orientation')}</h3>
          <div className="filter-pills">
            {ORIENTATIONS.map(name => <button key={name} type="button" className={filters.orientations.includes(name) ? 'on' : ''} aria-pressed={filters.orientations.includes(name)} onClick={() => set({ orientations: toggle(filters.orientations, name) })}>{t(`orientation.${name}`)}</button>)}
          </div>
        </section>
        <section>
          <h3>{t('filters.date')} <span>{DATE_RANGES.find(range => range.id === filters.dateRange)?.label}</span></h3>
          <div className="filter-pills">
            {DATE_RANGES.map(range => <button key={range.id} type="button" className={filters.dateRange === range.id ? 'on' : ''} aria-pressed={filters.dateRange === range.id} onClick={() => set({ dateRange: range.id })}>{range.label}</button>)}
          </div>
        </section>
        {bounds.max > bounds.min && <section>
          <h3>{t('filters.resolution')} <span>{minSide > bounds.min ? `${minSide}+ px` : t('filters.anySize')}</span></h3>
          <input className="filter-range" type="range" min={bounds.min} max={bounds.max} step={64} value={minSide} onChange={event => { const value = Number(event.target.value); set({ minSide: value <= bounds.min ? null : value }); }} aria-label={t('filters.minSide')} />
          <div className="filter-range-scale"><span>{bounds.min}</span><span>{t('filters.longest')}</span><span>{bounds.max}</span></div>
        </section>}
        <section className="filter-switches">
          <label><span>{t('filters.favOnly')}</span><input type="checkbox" checked={filters.favorites} onChange={event => set({ favorites: event.target.checked })} /><i aria-hidden="true" /></label>
          {hasIncomplete && <label><span>{t('filters.hideIncomplete')}</span><input type="checkbox" checked={filters.hideIncomplete} onChange={event => set({ hideIncomplete: event.target.checked })} /><i aria-hidden="true" /></label>}
        </section>
      </div>
      <footer>
        <button type="button" className="filter-reset" disabled={!activeCount} onClick={() => onChange({ ...emptyFilters })}>{t('filters.reset')}</button>
        <button type="button" className="filter-show" onClick={onClose}>{t('filters.show', { n: resultCount })}</button>
      </footer>
    </aside>
  </div>;
}
