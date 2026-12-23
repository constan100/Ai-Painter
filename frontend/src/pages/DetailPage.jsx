import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { copyText, request, send, studioPath, thumbUrl } from '../api';
import { paintingLabel, statusLabel, styleLabel, t } from '../i18n';
import { useAccess } from '../components/Access';
import { Status } from '../components/ArtworkCard';
import { Lightbox } from '../components/Lightbox';
import { useToast } from '../components/Toasts';

export function DetailPage({ runId }) {
  const toast = useToast();
  const { visitor, offline } = useAccess();
  const canEdit = !visitor && !offline;
  const [detail, setDetail] = useState(null);
  const [gallery, setGallery] = useState([]);
  const [error, setError] = useState('');
  const [zoom, setZoom] = useState(false);
  const [compareId, setCompareId] = useState('');
  const [selectedConceptId, setSelectedConceptId] = useState(() => decodeURIComponent(window.location.hash.slice(1)));
  const load = useCallback(() => request(`/api/run/${encodeURIComponent(runId)}`).then(data => setDetail(data.run)).catch(err => setError(err.message)), [runId]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { request('/api/gallery').then(data => setGallery(data.artworks || [])).catch(() => {}); }, []);
  useEffect(() => {
    if (!detail) return;
    const concepts = detail.concepts || [];
    const requested = decodeURIComponent(window.location.hash.slice(1));
    setSelectedConceptId(concepts.some(concept => concept.concept_id === requested) ? requested : concepts[0]?.concept_id || '');
  }, [detail, runId]);
  useEffect(() => setCompareId(''), [selectedConceptId]);

  const concepts = detail?.concepts || [];
  const selected = concepts.find(concept => concept.concept_id === selectedConceptId) || concepts[0];
  const selectedIndex = Math.max(0, concepts.findIndex(concept => concept.concept_id === selected?.concept_id));

  // Neighbours across the whole collection (gallery order is newest first).
  const position = gallery.findIndex(item => item.artwork_id === `${runId}:${selected?.concept_id}`);
  const prevItem = position > 0 ? gallery[position - 1] : null;
  const nextItem = position >= 0 && position < gallery.length - 1 ? gallery[position + 1] : null;
  const goTo = useCallback(item => { if (item) window.location.href = studioPath(item.details_url); }, []);
  const goPrev = useMemo(() => prevItem ? () => goTo(prevItem) : undefined, [prevItem, goTo]);
  const goNext = useMemo(() => nextItem ? () => goTo(nextItem) : undefined, [nextItem, goTo]);
  useEffect(() => {
    if (zoom) return undefined;
    const onKey = event => {
      if (event.target.closest?.('input, textarea, select, [contenteditable]') || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === 'ArrowLeft') goPrev?.();
      if (event.key === 'ArrowRight') goNext?.();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [zoom, goPrev, goNext]);

  async function reroll(conceptId) {
    try { await send('/api/reroll', { run_id: runId, concept_id: conceptId }); toast(t('detail.rerollStarted')); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function toggleFavorite() {
    const id = `${runId}:${selected.concept_id}`;
    const current = gallery.find(item => item.artwork_id === id);
    const next = !current?.favorite;
    setGallery(list => list.map(item => item.artwork_id === id ? { ...item, favorite: next } : item));
    try { await send('/api/favorite', { artwork_id: id, favorite: next }); toast(next ? t('gallery.favAdded') : t('gallery.favRemoved')); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function copyPrompt() {
    toast(await copyText(selected?.prompt || '') ? t('detail.promptCopied') : t('detail.promptNotCopied'), 'info');
  }
  async function share() {
    const url = window.location.href;
    if (navigator.share) { try { await navigator.share({ title: selected?.title || t('detail.shareTitle'), url }); return; } catch { return; } }
    toast(await copyText(url) ? t('detail.linkCopied') : t('detail.linkNotCopied'));
  }
  function chooseConcept(event, conceptId) {
    event.preventDefault();
    setSelectedConceptId(conceptId);
    window.history.replaceState(null, '', studioPath(`/run/${encodeURIComponent(runId)}#${encodeURIComponent(conceptId)}`));
  }

  if (error && !detail) return <main className="subpage"><div className="empty-archive">{t('detail.error', { error })}<p><a className="text-link" href={studioPath('/gallery')}>{t('detail.backLink')}</a></p></div></main>;
  if (!detail) return <main className="subpage"><div className="empty-archive"><span className="spinner" /> {t('detail.loading')}</div></main>;

  const title = selected?.title || detail.subject || t('detail.untitled');
  const words = String(title).split(' ');
  const lastWord = words.length > 1 ? words.pop() : '';
  const canvas = selected?.width && selected?.height ? `${selected.width} × ${selected.height}` : t('detail.studioOriginal');
  const favorite = Boolean(gallery.find(item => item.artwork_id === `${runId}:${selected?.concept_id}`)?.favorite);
  const finishedVariants = (selected?.variants || []).filter(variant => variant.final?.url);
  const compare = finishedVariants.find(variant => variant.variant_id === compareId);
  const providers = [...new Set((selected?.ideas || []).map(idea => idea.provider).filter(Boolean))];

  return <main className="subpage detail-page plate-page">
    <div className="plate-topbar">
      <a className="back-link" href={studioPath('/gallery')}>{t('detail.back')}</a>
      <div className="plate-pager" aria-label={t('detail.browse')}>
        <button type="button" className="pager-button" disabled={!prevItem} onClick={goPrev} aria-label={t('detail.prevAria')} title={t('detail.newerTitle')}>{t('detail.newer')}</button>
        <button type="button" className="pager-button" disabled={!nextItem} onClick={goNext} aria-label={t('detail.nextAria')} title={t('detail.olderTitle')}>{t('detail.older')}</button>
      </div>
    </div>
    <section className="plate">
      <div className={`plate-layout ${concepts.length > 1 ? 'has-strip' : ''}`}>
      <div className="plate-media">
        {concepts.length > 1 && <nav className="plate-strip" aria-label={t('detail.others')}>
          {concepts.map((concept, index) => <a href={`#${encodeURIComponent(concept.concept_id)}`} key={concept.concept_id} onClick={event => chooseConcept(event, concept.concept_id)} className={concept.concept_id === selected?.concept_id ? 'strip-item selected' : 'strip-item'} aria-current={concept.concept_id === selected?.concept_id ? 'true' : undefined} title={concept.title || t('painting.n', { n: index + 1 })}>
            {concept.final?.url ? <img src={thumbUrl(concept.final.url, 240)} onError={event => { if (event.currentTarget.src !== new URL(concept.final.url, window.location.href).href) event.currentTarget.src = concept.final.url; }} alt={concept.title || t('painting.n', { n: index + 1 })} loading="lazy" /> : <span className="concept-rail-empty">✦</span>}
          </a>)}
          <span className="strip-count">{selectedIndex + 1} / {concepts.length}</span>
        </nav>}
        <div className="plate-main">
      {compare ? <div className="compare" aria-label={t('detail.compareAria')}>
        <figure><img src={selected.final.url} alt={t('detail.originalAlt', { title })} /><figcaption>{t('detail.original')}</figcaption></figure>
        <figure><img src={compare.final.url} alt={t('detail.rerollAlt', { title, id: compare.variant_id })} /><figcaption>{t('detail.rerollSeed', { seed: compare.seed ?? '—' })}</figcaption></figure>
      </div> : <div className="plate-frame"><div className="plate-mat">
        {selected?.final?.url ? <button type="button" className="plate-zoom" onClick={() => setZoom(true)} aria-label={t('detail.fullScreenAria')}><img src={selected.final.url} alt={title} /><span className="zoom-badge" aria-hidden="true">{t('detail.fullScreen')}</span></button> : <div className="image-empty">{t('detail.inProgress')}</div>}
      </div></div>}
      {finishedVariants.length > 0 && <div className="compare-picker"><span>{t('detail.compareWith')}</span>
        <button type="button" className={!compare ? 'on' : ''} onClick={() => setCompareId('')}>{t('detail.originalOnly')}</button>
        {finishedVariants.map((variant, index) => <button type="button" key={variant.variant_id} className={compare?.variant_id === variant.variant_id ? 'on' : ''} onClick={() => setCompareId(variant.variant_id)}>{t('detail.rerollN', { n: index + 1 })}</button>)}
      </div>}
        {selected?.prompt && <section className="prompt-box" aria-label={t('detail.promptAria')}>
          <div className="prompt-head"><p className="eyebrow">{t('detail.thePrompt')}</p><button type="button" className="button quiet" onClick={copyPrompt}>{t('detail.copyPrompt')}</button></div>
          <p className="prompt-text">{selected.prompt}</p>
          {selected.negative_prompt && <details><summary>{t('detail.negative')}</summary><p className="prompt-text muted">{selected.negative_prompt}</p></details>}
          {providers.length > 0 && <p className="prompt-sources">{t('detail.inspiredBy')} <span className="cap">{providers.map(name => String(name).replaceAll('_', ' ')).join(' · ')}</span></p>}
        </section>}
        </div>
      </div>
      <div className="plate-info">
      <p className="eyebrow">{t('detail.plate', { n: String(selectedIndex + 1).padStart(2, '0'), label: paintingLabel(selected?.concept_id) || t('detail.studyWord') })}</p>
      <h1>{lastWord ? <>{words.join(' ')} <em>{lastWord}</em></> : title}</h1>
      <p className="plate-sub">{detail.style ? styleLabel(detail.style) : t('card.painterly')} · {canvas} · {statusLabel(selected?.status || detail.status)}</p>
      <p className="plate-text">{selected?.rationale || t('detail.rationale')}</p>
      <div className="plate-specs">
        <div><span>{t('detail.spec.style')}</span><strong>{detail.style ? styleLabel(detail.style) : t('card.painterly')}</strong></div>
        <div><span>{t('detail.spec.canvas')}</span><strong>{canvas}</strong></div>
        {selected?.seed != null && <div><span>{t('detail.spec.seed')}</span><strong>{selected.seed}</strong></div>}
        <div><span>{t('detail.spec.status')}</span><Status value={selected?.status || detail.status} /></div>
      </div>
      <div className="plate-actions">
        {selected?.final?.download_url && <a className="button primary" href={selected.final.download_url}>{t('detail.download')}</a>}
        {canEdit && selected && <button type="button" className="button quiet" onClick={() => reroll(selected.concept_id)}>{t('detail.reroll')}</button>}
        {canEdit && <button type="button" className={`button quiet ${favorite ? 'is-fav' : ''}`} onClick={toggleFavorite} aria-pressed={favorite}>{favorite ? t('detail.favourite') : t('detail.notFavourite')}</button>}
        <button type="button" className="button quiet" onClick={share}>{t('detail.share')}</button>
      </div>
      {detail.links && Object.keys(detail.links).length > 0 && <details className="story-downloads"><summary>{t('detail.runFiles')} <span>＋</span></summary><div>{Object.entries(detail.links).map(([key, url]) => <a key={key} href={url}>{key.replaceAll('_', ' ')} ↓</a>)}</div></details>}
      </div>
      </div>
    </section>
    {concepts.length > 1 && <section className="concept-rail" aria-label={t('detail.others')}>
      <div className="section-heading"><div><p className="eyebrow">{t('detail.series')}</p><h2>{t('detail.interpretations')}</h2></div><span>{selectedIndex + 1} / {concepts.length}</span></div>
      <div className="concept-rail-items">{concepts.map((concept, index) => <a href={`#${encodeURIComponent(concept.concept_id)}`} key={concept.concept_id} onClick={event => chooseConcept(event, concept.concept_id)} className={concept.concept_id === selected?.concept_id ? 'concept-rail-item selected' : 'concept-rail-item'} aria-current={concept.concept_id === selected?.concept_id ? 'true' : undefined}>
        {concept.final?.url ? <img src={thumbUrl(concept.final.url, 240)} onError={event => { if (event.currentTarget.src !== new URL(concept.final.url, window.location.href).href) event.currentTarget.src = concept.final.url; }} alt="" loading="lazy" /> : <span className="concept-rail-empty">✦</span>}
        <span><b>{concept.title || t('painting.n', { n: index + 1 })}</b><small>{paintingLabel(concept.concept_id)} · {concept.status ? statusLabel(concept.status) : t('detail.studyWord')}</small></span>
      </a>)}</div>
    </section>}
    {selected?.ideas?.length > 0 && <section className="detail-inspiration ideas-inspiration"><div><p className="eyebrow">{t('detail.collected')}</p><h2>{t('detail.board')}</h2></div><div className="idea-strip">{selected.ideas.slice(0, 6).map((idea, index) => <a href={idea.source_url || idea.url} key={`${idea.url}-${index}`} target="_blank" rel="noreferrer"><img src={idea.url} alt={idea.title || idea.caption || t('detail.reference')} loading="lazy" /><span>{idea.title || idea.provider || t('detail.referenceShort')}{idea.provider ? <small> · {String(idea.provider).replaceAll('_', ' ')}</small> : null}</span></a>)}</div></section>}
    {zoom && selected?.final?.url && <Lightbox src={selected.final.url} alt={title} onClose={() => setZoom(false)} onPrev={goPrev} onNext={goNext} />}
  </main>;
}
