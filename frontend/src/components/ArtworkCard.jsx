import React, { useState } from 'react';
import { studioPath, thumbUrl } from '../api';
import { statusLabel, styleLabel, t } from '../i18n';

export function Status({ value }) {
  const label = statusLabel(value);
  return <span className={`status status-${String(value || 'ready').toLowerCase()}`}>{label}</span>;
}

export function ArtworkCard({ item, compact = false, className = '', onToggleFavorite }) {
  const [loaded, setLoaded] = useState(false);
  const image = item.final_url;
  const orientation = item.width && item.height
    ? item.width > item.height ? t('card.landscape') : item.height > item.width ? t('card.portrait') : t('card.square')
    : t('card.study');
  const href = studioPath(item.details_url || `/run/${item.run_id}#${item.concept_id}`);
  const title = item.title || item.subject || t('card.untitled');
  const showStatus = item.status && item.status !== 'completed';
  return <article className={`art-card ${compact ? 'compact' : ''} ${className}`}>
    <a href={href} className={`art-image ${loaded || !image ? 'is-loaded' : 'is-loading'}`} aria-label={t('card.open', { title })}>
      {image ? <img src={thumbUrl(image, 720)} alt={title} loading="lazy" decoding="async" onLoad={() => setLoaded(true)} onError={event => { if (event.currentTarget.src !== image) event.currentTarget.src = image; }} /> : <div className="image-empty">✳</div>}
      <span className="image-index">{orientation}</span>
    </a>
    {onToggleFavorite && <button type="button" className={`fav-button ${item.favorite ? 'on' : ''}`} aria-pressed={Boolean(item.favorite)} aria-label={item.favorite ? t('card.favRemove', { title }) : t('card.favAdd', { title })} onClick={() => onToggleFavorite(item)}>{item.favorite ? '♥' : '♡'}</button>}
    <div className="art-copy">
      <div className="art-title-row"><h3><a href={href}>{title}</a></h3>{showStatus && <Status value={item.status} />}</div>
      <p>{item.style ? styleLabel(item.style) : t('card.painterly')}{item.width && item.height ? ` · ${item.width} × ${item.height}` : ''}</p>
      {!compact && <div className="art-links"><a href={href}>{t('card.explore')} <span>↗</span></a>{item.download_url && <a href={item.download_url}>{t('card.download')} <span>↓</span></a>}</div>}
    </div>
  </article>;
}
