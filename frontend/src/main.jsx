import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import './theme-noir.css';
import { visionIdeas } from './visionIdeas';

const sourceNames = {
  wikimedia_commons: 'Wikimedia Commons', openverse: 'Openverse', met: 'The Met',
  artic: 'Art Institute of Chicago', cleveland: 'Cleveland Museum of Art', nasa: 'NASA Image Library',
  loc: 'Library of Congress',
  rijksmuseum: 'Rijksmuseum',
  internet_archive: 'Internet Archive',
};

async function request(path, options) {
  let response;
  try { response = await fetch(path, { cache: 'no-store', ...options }); }
  catch { throw new Error('Painter Studio API is unreachable. Keep `uv run painter-studio --no-browser` running on port 8765.'); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function send(path, payload = {}) {
  return request(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
}

// Vite serves the frontend under /ui/, while the bundled studio serves it at /.
function studioPath(path = '/') {
  const prefix = window.location.pathname.startsWith('/ui/') ? '/ui' : '';
  return `${prefix}${path.startsWith('/') ? path : `/${path}`}`;
}

function currentRoute() {
  const path = window.location.pathname.replace(/^\/ui(?=\/|$)/, '') || '/';
  return path === '/gallery' ? 'gallery' : path.startsWith('/run/') ? 'detail' : 'studio';
}

function Header({ page, state }) {
  const engine = state?.generator;
  return <header className="site-header">
    <a className="brand" href={studioPath('/')} aria-label="Nocturne Studio home">
      <img src="/assets/nocturne-logo.svg" alt="" />
      <span className="brand-copy"><strong>NOCTURNE</strong><small>Painter Studio</small></span>
    </a>
    <nav aria-label="Main navigation">
      <a className={page === 'studio' ? 'selected' : ''} href={studioPath('/')}>Studio</a>
      <a className={page === 'gallery' ? 'selected' : ''} href={studioPath('/gallery')}>Gallery</a>
    </nav>
    <div className="engine-badge"><i /> <span>{engine?.backend || 'LOCAL'} · {engine?.model || 'painting engine'}</span></div>
  </header>;
}

function Status({ value }) {
  const label = String(value || 'ready').replaceAll('_', ' ');
  return <span className={`status status-${String(value || 'ready').toLowerCase()}`}>{label}</span>;
}

function ArtworkCard({ item, compact = false, className = '' }) {
  const image = item.final_url;
  const orientation = item.width && item.height
    ? item.width > item.height ? 'Landscape' : item.height > item.width ? 'Portrait' : 'Square'
    : 'Study';
  const href = studioPath(item.details_url || `/run/${item.run_id}#${item.concept_id}`);
  return <article className={`art-card ${compact ? 'compact' : ''} ${className}`}>
    <a href={href} className="art-image">
      {image ? <img src={image} alt={item.title || 'Painting'} loading="lazy" /> : <div className="image-empty">✳</div>}
      <span className="image-index">{orientation}</span>
    </a>
    <div className="art-copy">
      <div className="art-title-row"><h3><a href={href}>{item.title || item.subject || 'Untitled study'}</a></h3><Status value={item.status} /></div>
      <p>{item.style || 'Painterly study'}{item.width && item.height ? ` · ${item.width} × ${item.height}` : ''}</p>
      {!compact && <div className="art-links"><a href={href}>Explore study <span>↗</span></a>{item.download_url && <a href={item.download_url}>Download <span>↓</span></a>}</div>}
    </div>
  </article>;
}

function Field({ label, children, className = '' }) {
  return <label className={`field ${className}`}><span>{label}</span>{children}</label>;
}

function StudioPage({ state, onRefresh }) {
  const [form, setForm] = useState({ subject: '', sources: [], style: '', aspect: 'auto', concepts: '1', resolution: '1600', oil_painting: false });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const lastIdeaIndex = useRef(-1);
  const [preflight, setPreflight] = useState(null);
  const defaults = state?.defaults;
  const hasActive = Boolean(state?.active);
  // Re-check dependencies (LLM, image generator, Docker for oil painting) while the form is visible.
  useEffect(() => {
    if (hasActive) return undefined;
    let alive = true;
    const check = () => request(`/api/preflight?oil_painting=${form.oil_painting ? 1 : 0}`)
      .then(data => { if (alive) setPreflight(data); })
      .catch(() => { if (alive) setPreflight(null); });
    check();
    const timer = setInterval(check, 10000);
    return () => { alive = false; clearInterval(timer); };
  }, [form.oil_painting, hasActive]);
  const preflightIssues = preflight?.issues || [];
  const blocked = preflightIssues.length > 0 || Boolean(preflight?.llm_recovering);
  useEffect(() => {
    if (!state) return;
    setForm(current => ({
      ...current,
      sources: current.sources.length ? current.sources : state.sources.map(source => source.id),
      style: current.style || defaults?.style || state.styles?.[0] || '',
      aspect: current.aspect || defaults?.aspect || 'auto',
      concepts: current.concepts === '1' ? String(Math.max(1, Number(defaults?.concepts) || 1)) : current.concepts,
      resolution: current.resolution === '1600' ? String(defaults?.resolution || 1600) : current.resolution,
      oil_painting: current.oil_painting || Boolean(defaults?.oil_painting),
    }));
  }, [state?.sources?.length, state?.styles?.length]);
  const active = state?.active;
  const runs = state?.runs || [];
  const completedRun = runs.find(run => ['completed', 'partial'].includes(run.status) && (run.concepts || []).some(concept => concept.final_url));
  const completedConcept = completedRun?.concepts?.find(concept => concept.final_url && concept.status === 'completed') || completedRun?.concepts?.find(concept => concept.final_url);
  const showProgressForm = !active && completedRun && !showNewForm;
  const failedJob = (state?.jobs || []).find(job => ['failed', 'interrupted'].includes(job.status));
  const resumableJobs = (state?.jobs || []).filter(job => job.resume_available && job.run_id);
  const artworks = runs.flatMap(run => (run.concepts || []).filter(concept => concept.final_url).map(concept => ({
    ...concept, run_id: run.run_id, subject: run.subject, style: run.style, status: concept.status || run.status,
    details_url: `/run/${run.run_id}#${concept.concept_id}`,
  })));
  const update = (key, value) => setForm(current => ({ ...current, [key]: value }));
  const toggleSource = id => update('sources', form.sources.includes(id) ? form.sources.filter(value => value !== id) : [...form.sources, id]);
  function inspire() {
    const previous = lastIdeaIndex.current >= 0 ? lastIdeaIndex.current : visionIdeas.indexOf(form.subject);
    let index = Math.floor(Math.random() * visionIdeas.length);
    if (visionIdeas.length > 1 && index === previous) index = (index + 1 + Math.floor(Math.random() * (visionIdeas.length - 1))) % visionIdeas.length;
    lastIdeaIndex.current = index;
    update('subject', visionIdeas[index]);
  }
  async function start(event) {
    event.preventDefault(); setBusy(true); setError('');
    try { await send('/api/run', { ...form, subject: form.subject.trim() }); setShowNewForm(false); await onRefresh(); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function stop() {
    setError('');
    try { await send('/api/stop'); await onRefresh(); } catch (err) { setError(err.message); }
  }
  async function resume(runId) {
    setError('');
    try { await send('/api/resume', { run_id: runId }); await onRefresh(); } catch (err) { setError(err.message); }
  }
  return <>
    <main className="home-page home-blue-hour">
      <section className="blue-hour-stage">
        <div className="blue-hour-image" aria-hidden="true" style={artworks[0]?.final_url ? { backgroundImage: `url("${artworks[0].final_url}")` } : undefined} />
        <div className="blue-hour-copy">
          <p className="eyebrow">A canvas in the quiet hours</p>
          <h1>Follow the<br />blue hour.</h1>
          <p>Gather a few traces of inspiration.<br />Let the scene find its own direction.</p>
          <div className="journey-steps" aria-label="Painting process">
            <span><i>01</i> Imagine</span><b /><span><i>02</i> Gather</span><b /><span><i>03</i> Paint</span>
          </div>
        </div>
        {active ? <ActiveProgress job={active} onStop={stop} error={error} /> : showProgressForm ? <CompletedProgress run={completedRun} concept={completedConcept} onCreate={() => setShowNewForm(true)} /> : <form className="blue-brief" onSubmit={start}>
          <div className="blue-brief-heading"><span className="eyebrow">Start a new painting</span><span className="brief-star">✦</span></div>
          <h2>Describe your scene</h2>
          <div className="field blue-subject-field">
            <div className="vision-field-heading"><label htmlFor="vision-input">Your vision</label><button type="button" className="inspire-button" onClick={inspire} disabled={busy}><span aria-hidden="true">✦</span> Inspire me</button></div>
            <textarea id="vision-input" maxLength="500" value={form.subject} onChange={event => update('subject', event.target.value)} placeholder="An old stone bridge, lost in moonlit mist…" />
          </div>
          <Field label="Painting style" className="blue-style-field">
            <select value={form.style} onChange={event => update('style', event.target.value)}>{(state?.styles || []).map(style => <option key={style}>{style}</option>)}</select>
          </Field>
          <fieldset className="aspect-picker">
            <legend>Composition</legend>
            <div className="aspect-choices">
              {[
                ['auto', 'Auto'], ['landscape', 'Landscape'], ['portrait', 'Portrait'], ['square', 'Square'],
              ].map(([value, label]) => <button key={value} type="button" className={`aspect-choice ${form.aspect === value ? 'selected' : ''}`} aria-pressed={form.aspect === value} onClick={() => update('aspect', value)}>
                <span className={`aspect-frame aspect-${value}`} aria-hidden="true"><i /></span><span>{label}</span>
              </button>)}
            </div>
          </fieldset>
          <details className="more-options blue-options"><summary>Canvas and inspiration settings <span>＋</span></summary>
            <div className="form-grid hero-form-grid">
              <Field label="Concepts"><input type="number" min="1" max="12" value={form.concepts} onChange={event => update('concepts', event.target.value)} /></Field>
              <Field label="Final max edge (px)"><input type="number" min="256" step="32" value={form.resolution} onChange={event => update('resolution', event.target.value)} /><small className="field-help">Generated references upscale to this size.</small></Field>
            </div>
            <fieldset className="source-select"><legend>Inspiration sources</legend><div className="source-list">{(state?.sources || []).map(source => <label key={source.id} className={form.sources.includes(source.id) ? 'source active' : 'source'}><input type="checkbox" checked={form.sources.includes(source.id)} onChange={() => toggleSource(source.id)} />{sourceNames[source.id] || source.label}</label>)}</div></fieldset>
            <label className="paint-toggle"><input type="checkbox" checked={form.oil_painting} onChange={event => update('oil_painting', event.target.checked)} /><span><b>Paint in oils</b><small>Continue the generated references with Hydrogen Brush</small></span></label>
          </details>
          {blocked && <div className="preflight-warning" role="status">
            <b>{preflight?.llm_recovering && !preflightIssues.length ? 'Reloading the local model…' : 'Not ready to paint yet'}</b>
            {preflight?.llm_recovering && <p>The local LLM is being reloaded after the last stopped run.</p>}
            <ul>{preflightIssues.map(issue => <li key={`${issue.component}-${issue.message}`}><strong>{issue.component}:</strong> {issue.message} {issue.fix}</li>)}</ul>
          </div>}
          <div className="form-actions blue-submit"><button className="button primary" disabled={busy || blocked} title={blocked ? 'Resolve the items above first' : undefined}>{busy ? 'Preparing…' : 'Begin with a spark'} <span>↗</span></button><span className="private-note">A little patience goes a long way.</span></div>
          {error && <p className="error-message" role="alert">{error}</p>}
        </form>}
      </section>
      {!active && failedJob && <aside className="home-job-error" role="alert">
        <div><p className="eyebrow">The last painting stopped</p><h2>{failedJob.subject || 'Painting job'}</h2><p>{failedJob.error || `Worker exited with code ${failedJob.exit_code ?? 'unknown'}.`}</p></div>
        <details><summary>Show worker log</summary><pre>{failedJob.log_tail || 'The worker did not write a log.'}</pre></details>
      </aside>}
      <section className="home-archive">
        <div className="section-heading archive-heading"><div><p className="eyebrow">Collected in the studio</p><h2>Recent paintings</h2></div><a className="text-link" href={studioPath('/gallery')}>Enter the gallery <span>↗</span></a></div>
        {artworks.length ? <div className="art-grid">{artworks.slice(0, 3).map(item => <ArtworkCard key={`${item.run_id}:${item.concept_id}`} item={item} />)}</div> : <div className="home-empty"><span>✦</span><p>Your first painting will find its place here.</p><a href={studioPath('/gallery')}>Explore the gallery ↗</a></div>}
        {!active && resumableJobs.length > 0 && <div className="resume-list"><h3>Saved work</h3>{resumableJobs.map(job => <div key={job.id} className="resume-row"><span>{job.subject || job.run_id}</span><Status value={job.status} /><button className="button quiet" onClick={() => resume(job.run_id)}>Resume saved references</button></div>)}</div>}
      </section>
    </main>
    <footer className="site-footer"><span>NOCTURNE · PAINTER STUDIO</span><span>LOCAL CREATIVE WORKFLOW</span></footer>
  </>;
}

const progressStages = ['Explore Ideas', 'Analyze Visuals', 'Compose Scene', 'Paint Details', 'Finalize'];

function progressStage(job) {
  const log = (job.log_tail || '').toLowerCase();
  if (['run_completed', 'output_bundle_created', 'gallery_viewer_ready'].some(event => log.includes(event))) return 4;
  if (log.includes('paint_started') || log.includes('parallel_paint_started')) return 3;
  if (log.includes('generated_reference_ready') || log.includes('generated_reference_started') || log.includes('concept_brief_created')) return 2;
  if (log.includes('inspiration_references_ready') || log.includes('source_started') || log.includes('source_completed')) return 1;
  return 0;
}

function ProgressSteps({ stage, complete = false }) {
  const current = complete ? progressStages.length : Math.max(0, Math.min(stage, progressStages.length - 1));
  return <ol className="ps-steps" aria-label="Painting progress">
    {progressStages.map((label, index) => {
      const done = complete || index < current;
      const now = !complete && index === current;
      return <li key={label} className={`${done ? 'done' : ''} ${now ? 'current' : ''}`} aria-current={now ? 'step' : undefined}>
        <span className="ps-mark">{done ? '✓' : now ? '•' : ''}</span><span className="ps-label">{label}</span><span className="ps-note">{done ? 'Done' : now ? 'Now' : ''}</span>
      </li>;
    })}
  </ol>;
}

function ProgressAtmosphere() {
  return <div className="progress-atmosphere" aria-hidden="true"><svg viewBox="0 0 640 250" preserveAspectRatio="none">
    <defs><linearGradient id="progress-gold-wave"><stop stopColor="#93683b" stopOpacity="0" /><stop offset=".48" stopColor="#efbd70" /><stop offset="1" stopColor="#f3d9a1" stopOpacity="0" /></linearGradient><linearGradient id="progress-blue-wave"><stop stopColor="#496477" stopOpacity="0" /><stop offset=".5" stopColor="#7396ad" stopOpacity=".72" /><stop offset="1" stopColor="#496477" stopOpacity="0" /></linearGradient><filter id="progress-soft-glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="5" /></filter></defs>
    <path className="wave-glow" d="M-30 143 C100 36 188 230 310 133 S500 48 675 138" />
    <path className="wave-gold" d="M-30 143 C100 36 188 230 310 133 S500 48 675 138" />
    <path className="wave-blue" d="M-30 169 C120 242 210 42 345 133 S528 214 675 88" />
  </svg></div>;
}

function ActiveProgress({ job, onStop, error }) {
  const concepts = job.live_concepts || [];
  const currentStage = progressStage(job);
  const displayedConcept = concepts.find(concept => concept.preview_url) || concepts[0];
  const hasImage = Boolean(displayedConcept?.preview_url);
  const stateText = displayedConcept?.phase_text || (hasImage ? 'A first image is ready; the remaining details are taking shape.' : ['Searching for inspiration', 'Reading the visual references', 'Composing your scene', 'Painting the details', 'Adding the final light'][currentStage]);
  const pct = displayedConcept?.progress_pct != null ? Math.round(displayedConcept.progress_pct) : null;
  return <section className="blue-brief progress-brief progress-split" aria-live="polite">
    <div className="ps-canvas">
      <div className={`ps-frame ${hasImage ? 'has-image' : 'is-waiting'}`}>
        {hasImage ? <img className="progress-reveal" src={displayedConcept.preview_url} alt={displayedConcept.title || 'Generated painting preview'} /> : <><ProgressAtmosphere /><p>{currentStage < 2 ? 'Gathering inspiration for your scene…' : 'The canvas opens when your painting is ready.'}</p></>}
      </div>
      <div className="ps-meta"><span>Live canvas</span>{pct != null && <span>{pct}%</span>}</div>
    </div>
    <div className="ps-side">
      <div className="ps-top"><span className="eyebrow">Painting in progress</span><span className="progress-pulse"><i /> Live</span></div>
      <h2>Your painting is <em>taking shape</em></h2>
      <p className="progress-subtitle">{job.subject || 'Your scene is taking shape'}{job.concept_count > 1 ? ` · ${job.concept_count} concepts` : ''}</p>
      <ProgressSteps stage={currentStage} />
      <p className="ps-state">{stateText}</p>
      <div className="ps-actions"><button className="button danger" onClick={onStop}>Stop painting</button></div>
      {error && <p className="error-message" role="alert">{error}</p>}
    </div>
  </section>;
}

function CompletedProgress({ run, concept, onCreate }) {
  const detailsHref = studioPath(`/run/${encodeURIComponent(run.run_id)}#${encodeURIComponent(concept.concept_id)}`);
  return <section className="blue-brief progress-brief progress-split completed-brief" aria-live="polite">
    <div className="ps-canvas">
      <div className="ps-frame has-image"><img className="progress-reveal" src={concept.final_url} alt={concept.title || run.subject || 'Generated painting'} /></div>
      <div className="ps-meta"><span>{concept.title || run.subject || 'Completed painting'}</span><span>{concept.concept_id}</span></div>
    </div>
    <div className="ps-side">
      <div className="ps-top"><span className="eyebrow">Painting complete</span><span className="progress-finished">✓ Ready</span></div>
      <h2>Your painting is <em>ready</em></h2>
      <p className="progress-subtitle">The finished canvas is waiting in your gallery.</p>
      <ProgressSteps stage={progressStages.length} complete />
      <div className="ps-actions"><a className="button primary" href={detailsHref}>View generated paintings <span>↗</span></a><button type="button" className="progress-new-button" onClick={onCreate}>Start another painting</button></div>
    </div>
  </section>;
}

function GalleryPage({ state }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [artworks, setArtworks] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => { request('/api/gallery').then(data => setArtworks(data.artworks || [])).catch(err => setError(err.message)); }, []);
  const filtered = useMemo(() => artworks.filter(item => `${item.title} ${item.subject} ${item.style} ${item.run_id}`.toLowerCase().includes(query.toLowerCase()) && (filter === 'all' || item.status === filter)), [artworks, query, filter]);
  return <main className="subpage gallery-page">
    <div className="gallery-intro"><div><p className="eyebrow">The collection · {artworks.length} studies</p><h1>Constellations of Work</h1><p>Find a world to wander into.</p></div>
      <label className="search-box gallery-search"><span>⌕</span><input aria-label="Search paintings" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search the collection…" /></label>
    </div>
    <div className="gallery-tools constellation-tools"><div className="filter-tabs">{['all', 'completed', 'partial', 'failed'].map(value => <button key={value} className={filter === value ? 'chosen' : ''} onClick={() => setFilter(value)}>{value === 'all' ? 'All scenes' : value}</button>)}</div><span className="collection-count">{filtered.length} {filtered.length === 1 ? 'painting' : 'paintings'}</span></div>
    {error && <p className="error-message" role="alert">{error}</p>}
    {filtered.length ? <div className="gallery-grid constellation-grid">{filtered.map(item => <ArtworkCard key={item.artwork_id} item={item} compact className="constellation-card" />)}</div> : <div className="empty-archive">{artworks.length ? 'No studies match this search.' : 'The gallery is empty. Start a study to add the first work.'}</div>}
  </main>;
}

function DetailPage({ runId }) {
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [selectedConceptId, setSelectedConceptId] = useState(() => decodeURIComponent(window.location.hash.slice(1)));
  const load = useCallback(() => request(`/api/run/${encodeURIComponent(runId)}`).then(data => setDetail(data.run)).catch(err => setError(err.message)), [runId]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!detail) return;
    const concepts = detail.concepts || [];
    const requested = decodeURIComponent(window.location.hash.slice(1));
    setSelectedConceptId(concepts.some(concept => concept.concept_id === requested) ? requested : concepts[0]?.concept_id || '');
  }, [detail, runId]);
  async function reroll(conceptId) {
    setMessage('Starting a new interpretation…'); setError('');
    try { await send('/api/reroll', { run_id: runId, concept_id: conceptId }); setMessage('Re-roll started. Track it in the Studio.'); }
    catch (err) { setError(err.message); setMessage(''); }
  }
  function chooseConcept(event, conceptId) {
    event.preventDefault();
    setSelectedConceptId(conceptId);
    window.history.replaceState(null, '', studioPath(`/run/${encodeURIComponent(runId)}#${encodeURIComponent(conceptId)}`));
  }
  if (error && !detail) return <main className="subpage"><div className="empty-archive">Could not open this study: {error}<p><a className="text-link" href={studioPath('/gallery')}>Back to gallery ↗</a></p></div></main>;
  if (!detail) return <main className="subpage"><div className="empty-archive"><span className="spinner" /> Loading study…</div></main>;
  const concepts = detail.concepts || [];
  const selected = concepts.find(concept => concept.concept_id === selectedConceptId) || concepts[0];
  const selectedIndex = Math.max(0, concepts.findIndex(concept => concept.concept_id === selected?.concept_id));
  const title = selected?.title || detail.subject || 'Untitled study';
  const words = String(title).split(' ');
  const lastWord = words.length > 1 ? words.pop() : '';
  const canvas = selected?.width && selected?.height ? `${selected.width} × ${selected.height}` : 'Studio original';
  return <main className="subpage detail-page plate-page">
    <a className="back-link" href={studioPath('/gallery')}>← Back to gallery</a>
    {message && <p className="success-message" role="status">{message}</p>}{error && <p className="error-message" role="alert">{error}</p>}
    <section className="plate">
      <p className="eyebrow">Plate {String(selectedIndex + 1).padStart(2, '0')} · {selected?.concept_id || 'study'}</p>
      <div className="plate-frame"><div className="plate-mat">
        {selected?.final?.url ? <img src={selected.final.url} alt={selected.title || detail.subject} /> : <div className="image-empty">Painting in progress</div>}
      </div></div>
      <h1>{lastWord ? <>{words.join(' ')} <em>{lastWord}</em></> : title}</h1>
      <p className="plate-sub">{detail.style || 'Painterly study'} · {canvas} · {String(selected?.status || detail.status || 'ready').replaceAll('_', ' ')}</p>
      <p className="plate-text">{selected?.rationale || selected?.prompt || 'An original interpretation, shaped from the shared inspiration board.'}</p>
      <div className="plate-specs">
        <div><span>Style</span><strong>{detail.style || 'Painterly study'}</strong></div>
        <div><span>Canvas</span><strong>{canvas}</strong></div>
        {selected?.seed != null && <div><span>Seed</span><strong>{selected.seed}</strong></div>}
        <div><span>Status</span><Status value={selected?.status || detail.status} /></div>
      </div>
      <div className="plate-actions">
        {selected?.final?.download_url && <a className="button primary" href={selected.final.download_url}>Download painting ↓</a>}
        {selected && <button className="button quiet" onClick={() => reroll(selected.concept_id)}>Create a re-roll ↗</button>}
      </div>
      {detail.links && <details className="story-downloads"><summary>Run files and contact sheets <span>＋</span></summary><div>{Object.entries(detail.links).map(([key, url]) => <a key={key} href={url}>{key.replaceAll('_', ' ')} ↓</a>)}</div></details>}
    </section>
    {concepts.length > 1 && <section className="concept-rail" aria-label="Other concepts from this painting">
      <div className="section-heading"><div><p className="eyebrow">The study series</p><h2>Other interpretations</h2></div><span>{selectedIndex + 1} / {concepts.length}</span></div>
      <div className="concept-rail-items">{concepts.map((concept, index) => <a href={`#${encodeURIComponent(concept.concept_id)}`} key={concept.concept_id} onClick={event => chooseConcept(event, concept.concept_id)} className={concept.concept_id === selected?.concept_id ? 'concept-rail-item selected' : 'concept-rail-item'} aria-current={concept.concept_id === selected?.concept_id ? 'true' : undefined}>
        {concept.final?.url ? <img src={concept.final.url} alt="" loading="lazy" /> : <span className="concept-rail-empty">✦</span>}
        <span><b>{concept.title || `Concept ${index + 1}`}</b><small>{concept.concept_id} · {concept.status || 'study'}</small></span>
      </a>)}</div>
    </section>}
    {selected?.ideas?.length > 0 && <section className="detail-inspiration ideas-inspiration"><div><p className="eyebrow">Collected before the painting</p><h2>Inspiration board</h2></div><div className="idea-strip">{selected.ideas.slice(0, 6).map((idea, index) => <a href={idea.source_url || idea.url} key={`${idea.url}-${index}`} target="_blank" rel="noreferrer"><img src={idea.url} alt={idea.title || idea.caption || 'Inspiration reference'} /><span>{idea.title || idea.provider || 'Reference'}</span></a>)}</div></section>}
  </main>;
}

function App() {
  const [state, setState] = useState(null);
  const [page, setPage] = useState(currentRoute);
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
  return <div className="app-shell"><Header page={page === 'detail' ? 'gallery' : page} state={state} />{page === 'gallery' ? <GalleryPage state={state} /> : page === 'detail' ? <DetailPage runId={runId} /> : <StudioPage state={state} onRefresh={refresh} />}</div>;
}

createRoot(document.getElementById('root')).render(<React.StrictMode><App /></React.StrictMode>);
