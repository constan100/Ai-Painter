import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { copyText, request, send, studioPath, paintingLabel, thumbUrl } from '../api';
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
    try { await send('/api/reroll', { run_id: runId, concept_id: conceptId }); toast('Re-roll started. Track it in the Studio.'); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function toggleFavorite() {
    const id = `${runId}:${selected.concept_id}`;
    const current = gallery.find(item => item.artwork_id === id);
    const next = !current?.favorite;
    setGallery(list => list.map(item => item.artwork_id === id ? { ...item, favorite: next } : item));
    try { await send('/api/favorite', { artwork_id: id, favorite: next }); toast(next ? 'Added to favourites.' : 'Removed from favourites.'); }
    catch (err) { toast(err.message, 'error'); }
  }
  async function copyPrompt() {
    toast(await copyText(selected?.prompt || '') ? 'Prompt copied.' : 'Could not copy the prompt.', 'info');
  }
  async function share() {
    const url = window.location.href;
    if (navigator.share) { try { await navigator.share({ title: selected?.title || 'Nocturne painting', url }); return; } catch { return; } }
    toast(await copyText(url) ? 'Link copied.' : 'Could not copy the link.');
  }
  function chooseConcept(event, conceptId) {
    event.preventDefault();
    setSelectedConceptId(conceptId);
    window.history.replaceState(null, '', studioPath(`/run/${encodeURIComponent(runId)}#${encodeURIComponent(conceptId)}`));
  }

  if (error && !detail) return <main className="subpage"><div className="empty-archive">Could not open this study: {error}<p><a className="text-link" href={studioPath('/gallery')}>Back to gallery ↗</a></p></div></main>;
  if (!detail) return <main className="subpage"><div className="empty-archive"><span className="spinner" /> Loading study…</div></main>;

  const title = selected?.title || detail.subject || 'Untitled study';
  const words = String(title).split(' ');
  const lastWord = words.length > 1 ? words.pop() : '';
  const canvas = selected?.width && selected?.height ? `${selected.width} × ${selected.height}` : 'Studio original';
  const favorite = Boolean(gallery.find(item => item.artwork_id === `${runId}:${selected?.concept_id}`)?.favorite);
  const finishedVariants = (selected?.variants || []).filter(variant => variant.final?.url);
  const compare = finishedVariants.find(variant => variant.variant_id === compareId);
  const providers = [...new Set((selected?.ideas || []).map(idea => idea.provider).filter(Boolean))];

  return <main className="subpage detail-page plate-page">
    <div className="plate-topbar">
      <a className="back-link" href={studioPath('/gallery')}>← Back to gallery</a>
      <div className="plate-pager" aria-label="Browse paintings">
        <button type="button" className="pager-button" disabled={!prevItem} onClick={goPrev} aria-label="Previous painting" title="Previous (←)">‹ Newer</button>
        <button type="button" className="pager-button" disabled={!nextItem} onClick={goNext} aria-label="Next painting" title="Next (→)">Older ›</button>
      </div>
    </div>
    <section className="plate">
      <div className={`plate-layout ${concepts.length > 1 ? 'has-strip' : ''}`}>
      <div className="plate-media">
        {concepts.length > 1 && <nav className="plate-strip" aria-label="Other paintings from this scene">
          {concepts.map((concept, index) => <a href={`#${encodeURIComponent(concept.concept_id)}`} key={concept.concept_id} onClick={event => chooseConcept(event, concept.concept_id)} className={concept.concept_id === selected?.concept_id ? 'strip-item selected' : 'strip-item'} aria-current={concept.concept_id === selected?.concept_id ? 'true' : undefined} title={concept.title || `Painting ${index + 1}`}>
            {concept.final?.url ? <img src={thumbUrl(concept.final.url, 240)} onError={event => { if (event.currentTarget.src !== new URL(concept.final.url, window.location.href).href) event.currentTarget.src = concept.final.url; }} alt={concept.title || `Painting ${index + 1}`} loading="lazy" /> : <span className="concept-rail-empty">✦</span>}
          </a>)}
          <span className="strip-count">{selectedIndex + 1} / {concepts.length}</span>
        </nav>}
        <div className="plate-main">
      {compare ? <div className="compare" aria-label="Original and re-roll side by side">
        <figure><img src={selected.final.url} alt={`${title}, original`} /><figcaption>Original</figcaption></figure>
        <figure><img src={compare.final.url} alt={`${title}, re-roll ${compare.variant_id}`} /><figcaption>Re-roll · seed {compare.seed ?? '—'}</figcaption></figure>
      </div> : <div className="plate-frame"><div className="plate-mat">
        {selected?.final?.url ? <button type="button" className="plate-zoom" onClick={() => setZoom(true)} aria-label="View the painting full screen"><img src={selected.final.url} alt={title} /><span className="zoom-badge" aria-hidden="true">⤢ Full screen</span></button> : <div className="image-empty">Painting in progress</div>}
      </div></div>}
      {finishedVariants.length > 0 && <div className="compare-picker"><span>Compare with a re-roll</span>
        <button type="button" className={!compare ? 'on' : ''} onClick={() => setCompareId('')}>Original only</button>
        {finishedVariants.map((variant, index) => <button type="button" key={variant.variant_id} className={compare?.variant_id === variant.variant_id ? 'on' : ''} onClick={() => setCompareId(variant.variant_id)}>Re-roll {index + 1}</button>)}
      </div>}
        {selected?.prompt && <section className="prompt-box" aria-label="Prompt used for this painting">
          <div className="prompt-head"><p className="eyebrow">The prompt</p><button type="button" className="button quiet" onClick={copyPrompt}>Copy prompt</button></div>
          <p className="prompt-text">{selected.prompt}</p>
          {selected.negative_prompt && <details><summary>Negative prompt</summary><p className="prompt-text muted">{selected.negative_prompt}</p></details>}
          {providers.length > 0 && <p className="prompt-sources">Inspired by: <span className="cap">{providers.map(name => String(name).replaceAll('_', ' ')).join(' · ')}</span></p>}
        </section>}
        </div>
      </div>
      <div className="plate-info">
      <p className="eyebrow">Plate {String(selectedIndex + 1).padStart(2, '0')} · {paintingLabel(selected?.concept_id) || 'study'}</p>
      <h1>{lastWord ? <>{words.join(' ')} <em>{lastWord}</em></> : title}</h1>
      <p className="plate-sub">{detail.style || 'Painterly study'} · {canvas} · {String(selected?.status || detail.status || 'ready').replaceAll('_', ' ')}</p>
      <p className="plate-text">{selected?.rationale || 'An original interpretation, shaped from the shared inspiration board.'}</p>
      <div className="plate-specs">
        <div><span>Style</span><strong>{detail.style || 'Painterly study'}</strong></div>
        <div><span>Canvas</span><strong>{canvas}</strong></div>
        {selected?.seed != null && <div><span>Seed</span><strong>{selected.seed}</strong></div>}
        <div><span>Status</span><Status value={selected?.status || detail.status} /></div>
      </div>
      <div className="plate-actions">
        {selected?.final?.download_url && <a className="button primary" href={selected.final.download_url}>Download painting ↓</a>}
        {canEdit && selected && <button type="button" className="button quiet" onClick={() => reroll(selected.concept_id)}>Create a re-roll ↗</button>}
        {canEdit && <button type="button" className={`button quiet ${favorite ? 'is-fav' : ''}`} onClick={toggleFavorite} aria-pressed={favorite}>{favorite ? '♥ Favourite' : '♡ Favourite'}</button>}
        <button type="button" className="button quiet" onClick={share}>Share link</button>
      </div>
      {detail.links && Object.keys(detail.links).length > 0 && <details className="story-downloads"><summary>Run files and contact sheets <span>＋</span></summary><div>{Object.entries(detail.links).map(([key, url]) => <a key={key} href={url}>{key.replaceAll('_', ' ')} ↓</a>)}</div></details>}
      </div>
      </div>
    </section>
    {concepts.length > 1 && <section className="concept-rail" aria-label="Other paintings from this scene">
      <div className="section-heading"><div><p className="eyebrow">The study series</p><h2>Other interpretations</h2></div><span>{selectedIndex + 1} / {concepts.length}</span></div>
      <div className="concept-rail-items">{concepts.map((concept, index) => <a href={`#${encodeURIComponent(concept.concept_id)}`} key={concept.concept_id} onClick={event => chooseConcept(event, concept.concept_id)} className={concept.concept_id === selected?.concept_id ? 'concept-rail-item selected' : 'concept-rail-item'} aria-current={concept.concept_id === selected?.concept_id ? 'true' : undefined}>
        {concept.final?.url ? <img src={thumbUrl(concept.final.url, 240)} onError={event => { if (event.currentTarget.src !== new URL(concept.final.url, window.location.href).href) event.currentTarget.src = concept.final.url; }} alt="" loading="lazy" /> : <span className="concept-rail-empty">✦</span>}
        <span><b>{concept.title || `Painting ${index + 1}`}</b><small>{paintingLabel(concept.concept_id)} · {concept.status || 'study'}</small></span>
      </a>)}</div>
    </section>}
    {selected?.ideas?.length > 0 && <section className="detail-inspiration ideas-inspiration"><div><p className="eyebrow">Collected before the painting</p><h2>Inspiration board</h2></div><div className="idea-strip">{selected.ideas.slice(0, 6).map((idea, index) => <a href={idea.source_url || idea.url} key={`${idea.url}-${index}`} target="_blank" rel="noreferrer"><img src={idea.url} alt={idea.title || idea.caption || 'Inspiration reference'} loading="lazy" /><span>{idea.title || idea.provider || 'Reference'}{idea.provider ? <small> · {String(idea.provider).replaceAll('_', ' ')}</small> : null}</span></a>)}</div></section>}
    {zoom && selected?.final?.url && <Lightbox src={selected.final.url} alt={title} onClose={() => setZoom(false)} onPrev={goPrev} onNext={goNext} />}
  </main>;
}
