import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { copyText, formatDuration, readStored, request, send, sourceNames, studioPath, styleThumb, thumbUrl, writeStored } from '../api';
import { visionIdeas } from '../visionIdeas';
import { useAccess } from '../components/Access';
import { ArtworkCard, Status } from '../components/ArtworkCard';
import { Field } from '../components/Field';
import { BackgroundControls, BackgroundLoop } from '../components/BackgroundLoop';
import { ActiveProgress, CompletedProgress } from '../components/Progress';
import { estimateSeconds } from '../progressMath';
import { useToast } from '../components/Toasts';

const FORM_KEY = 'nocturne.form.v1';
const DISMISSED_KEY = 'nocturne.dismissed-jobs';

const aspectLabels = { auto: 'Auto', landscape: 'Landscape', portrait: 'Portrait', square: 'Square' };

// A style's picture, made from a painting generated in that style (a coloured block when it has none).
function StyleThumb({ style }) {
  const tint = [...String(style)].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % 360;
  return <span className="style-thumb" aria-hidden="true" style={{ background: `linear-gradient(135deg, hsl(${tint} 22% 22%), hsl(${(tint * 3 + 40) % 360} 28% 38%))` }}>
    <img src={styleThumb(style)} alt="" loading="lazy" draggable="false" onError={event => { event.currentTarget.style.display = 'none'; }} />
  </span>;
}

// The server accepts at most this many concepts per run (it reports its own limit in state.defaults.max_concepts).
const MAX_CONCEPTS = 4;
const clampConcepts = (value, max = MAX_CONCEPTS) => String(Math.min(max, Math.max(1, Math.round(Number(value)) || 1)));

// Shown instead of the painting form to visitors (password needed) and when the computer that paints is off.
function LockedStudio({ offline, onUnlock }) {
  return <div className="blue-brief command-bar locked-studio" role="region" aria-label={offline ? 'Studio offline' : 'Studio locked'}>
    <p className="eyebrow">{offline ? 'The studio is resting' : 'A private studio'}</p>
    <h2>{offline ? 'The painter is away right now.' : 'Painting is by invitation.'}</h2>
    <p>{offline
      ? 'The computer that paints is switched off. You can still browse the paintings that were made here.'
      : 'Look around the gallery as much as you like. To paint your own scene, you need the password.'}</p>
    <div className="locked-actions">
      <a className="button primary" href={studioPath('/gallery')}>See the gallery</a>
      {!offline && <button type="button" className="button quiet" onClick={onUnlock}>Unlock the studio</button>}
    </div>
  </div>;
}

export function StudioPage({ state, onRefresh }) {
  const toast = useToast();
  const { visitor, offline, unlock } = useAccess();
  const locked = visitor || offline || Boolean(state?.visitor);   // visitors and an offline studio cannot start paintings
  const saved = readStored(FORM_KEY, {});
  const [form, setForm] = useState({ subject: '', sources: saved.sources || [], style: saved.style || '', aspect: saved.aspect || 'auto', concepts: clampConcepts(saved.concepts || '1'), resolution: saved.resolution || '1600', oil_painting: saved.oil_painting ?? null });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const [dismissed, setDismissed] = useState(() => readStored(DISMISSED_KEY, []));
  const lastIdeaIndex = useRef(-1);
  const [styleOpen, setStyleOpen] = useState(false);
  const formRef = useRef(null);
  const [launch, setLaunch] = useState(null);
  const [stopping, setStopping] = useState(false);
  const stopBox = useRef(null);
  const [preflight, setPreflight] = useState(null);
  const defaults = state?.defaults;
  const maxConcepts = Number(defaults?.max_concepts) || MAX_CONCEPTS;
  const hasActive = Boolean(state?.active);

  // Re-check dependencies (LLM, image generator, Docker for oil painting) while the form is visible.
  const oil = Boolean(form.oil_painting ?? defaults?.oil_painting);
  useEffect(() => {
    if (hasActive || locked) return undefined;
    let alive = true;
    const check = () => request(`/api/preflight?oil_painting=${oil ? 1 : 0}`)
      .then(data => { if (alive) setPreflight(data); })
      .catch(() => { if (alive) setPreflight(null); });
    check();
    const timer = setInterval(check, 10000);
    return () => { alive = false; clearInterval(timer); };
  }, [oil, hasActive, locked]);
  const preflightIssues = preflight?.issues || [];
  const blocked = preflightIssues.length > 0 || Boolean(preflight?.llm_recovering);

  useEffect(() => {
    if (!state) return;
    setForm(current => ({
      ...current,
      sources: current.sources.length ? current.sources : state.sources.map(source => source.id),
      // A style remembered from an older list that no longer exists falls back to the default.
      style: (state.styles || []).includes(current.style) ? current.style : defaults?.style || state.styles?.[0] || '',
      aspect: current.aspect || defaults?.aspect || 'auto',
      concepts: saved.concepts ? clampConcepts(current.concepts, Number(defaults?.max_concepts) || MAX_CONCEPTS) : clampConcepts(defaults?.concepts, Number(defaults?.max_concepts) || MAX_CONCEPTS),
      resolution: saved.resolution ? current.resolution : String(defaults?.resolution || 1600),
    }));
  }, [state?.sources?.length, state?.styles?.length]);
  // Remember everything except the subject.
  useEffect(() => {
    const { subject, ...rest } = form;
    if (rest.sources.length) writeStored(FORM_KEY, rest);
  }, [form]);

  const active = state?.active;
  const runs = state?.runs || [];
  // A finished run's card is shown once; after the user opens it or starts another painting it stays hidden (remembered across visits).
  const completedRun = runs.find(run => ['completed', 'partial'].includes(run.status) && (run.concepts || []).some(concept => concept.final_url));
  const cardRun = completedRun && !dismissed.includes(completedRun.run_id) ? completedRun : null;
  const completedConcept = completedRun?.concepts?.find(concept => concept.final_url && concept.status === 'completed') || completedRun?.concepts?.find(concept => concept.final_url);
  const showProgressForm = !active && cardRun;
  const failedJob = (state?.jobs || []).find(job => ['failed', 'interrupted'].includes(job.status) && !dismissed.includes(job.id));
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
    event?.preventDefault();
    if (busy || blocked || !form.subject.trim()) return;
    setBusy(true); setError('');
    const box = formRef.current?.getBoundingClientRect();
    if (box) setLaunch({ top: box.top, left: box.left, right: box.right, bottom: box.bottom, at: Date.now() });
    try {
      await send('/api/run', { ...form, concepts: clampConcepts(form.concepts, maxConcepts), oil_painting: oil, subject: form.subject.trim() });
      setShowNewForm(false); toast('Painting started.'); await onRefresh();
    } catch (err) { setError(err.message); setLaunch(null); }
    finally { setBusy(false); }
  }
  function onSubjectKey(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); start(); }
  }
  async function stop() {
    setError('');
    const card = document.querySelector('.progress-cine')?.getBoundingClientRect();
    stopBox.current = card ? { top: card.top, left: card.left, right: card.right, bottom: card.bottom, at: Date.now() } : null;
    setStopping(true);
    try { await send('/api/stop'); toast('Stopping the painting…'); await onRefresh(); }
    catch (err) { setError(err.message); setStopping(false); stopBox.current = null; }
  }
  // Safety net: never leave the card stuck on "Stopping" if the job carries on.
  useEffect(() => {
    if (!stopping) return undefined;
    const timer = setTimeout(() => { setStopping(false); stopBox.current = null; }, 30000);
    return () => clearTimeout(timer);
  }, [stopping]);
  // The painting has stopped: the form opens from where the card was and settles into its own box.
  useLayoutEffect(() => {
    if (active) return;
    setStopping(false);
    const box = stopBox.current; stopBox.current = null;
    const form = formRef.current;
    if (!box || !form || Date.now() - box.at > 40000 || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (getComputedStyle(form).position !== 'absolute' || !form.offsetParent) return;
    const stage = form.offsetParent.getBoundingClientRect();
    const end = form.getBoundingClientRect();
    const frame = rect => ({ top: `${Math.round(rect.top - stage.top)}px`, left: `${Math.round(rect.left - stage.left)}px`, right: `${Math.round(stage.right - rect.right)}px`, height: `${Math.round(rect.bottom - rect.top)}px` });
    form.animate([frame(box), frame(end)], { duration: 800, easing: 'cubic-bezier(.65,0,.25,1)' });
    form.classList.add('launch-back');
    setTimeout(() => form.classList.remove('launch-back'), 1800);
  }, [active]);
  async function resume(runId) {
    setError('');
    try { await send('/api/resume', { run_id: runId }); toast('Resuming from saved references.'); await onRefresh(); } catch (err) { setError(err.message); }
  }
  async function retry(job) {
    setError('');
    try { await send('/api/retry', { job_id: job.id }); toast('Trying again.'); await onRefresh(); }
    catch (err) { toast(err.message, 'error'); }
  }
  function dismiss(id) {
    const next = [...dismissed, id].slice(-30);
    setDismissed(next); writeStored(DISMISSED_KEY, next);
  }

  const conceptCount = Math.max(1, Number(form.concepts) || 1);
  const oilExtra = Math.max(0, estimateSeconds(state?.timing, { oil: true, concepts: form.concepts }).seconds - estimateSeconds(state?.timing, { oil: false, concepts: form.concepts }).seconds);
  const estimate = estimateSeconds(state?.timing, { oil, concepts: form.concepts });

  return <>
    <main className="home-page home-blue-hour">
      <section className="blue-hour-stage">
        <BackgroundLoop className="blue-hour-image" />
        <BackgroundControls />
        <div className="blue-hour-copy">
          <p className="eyebrow">A canvas in the quiet hours</p>
          <h1>Follow the<br />blue hour.</h1>
          <p>Gather a few traces of inspiration.<br />Let the scene find its own direction.</p>
          <div className="journey-steps" aria-label="Painting process">
            <span><i>01</i> Imagine</span><b /><span><i>02</i> Gather</span><b /><span><i>03</i> Paint</span>
          </div>
        </div>
        {locked ? <LockedStudio offline={offline} onUnlock={unlock} /> : active ? <ActiveProgress job={active} timing={state?.timing} onStop={stop} error={error} launch={launch} onLaunched={() => setLaunch(null)} stopping={stopping} /> : showProgressForm ? <CompletedProgress run={completedRun} concept={completedConcept} onCreate={() => dismiss(completedRun.run_id)} onView={() => dismiss(completedRun.run_id)} /> : <form className={`blue-brief command-bar ${busy ? 'launching' : ''}`} ref={formRef} onSubmit={start}>
          <div className="cb-write">
            <div className="vision-field-heading"><label htmlFor="vision-input">Describe your scene</label><small id="vision-hint" className="field-help">Enter to begin · Shift+Enter for a new line</small><button type="button" className="inspire-button" onClick={inspire} disabled={busy}><span aria-hidden="true">✦</span> Inspire me</button></div>
            <textarea id="vision-input" maxLength="500" value={form.subject} onChange={event => update('subject', event.target.value)} onKeyDown={onSubjectKey} placeholder="An old stone bridge, lost in moonlit mist…" aria-describedby="vision-hint" rows="2" />
          </div>
          <div className="cb-bar">
            <button type="button" className="looks-pill" aria-label={`Style and canvas: ${form.style || 'none chosen'}, ${form.aspect || 'auto'} composition, ${conceptCount === 1 ? '1 painting' : `${conceptCount} paintings`}${oil ? ', painted in oils' : ''}`} aria-expanded={styleOpen} aria-controls="looks-panel" onClick={() => setStyleOpen(open => !open)}>
              <StyleThumb style={form.style} />
              <span className="looks-summary"><span className="looks-name"><b>{form.style || 'Choose a style'}</b><span className="looks-sep" aria-hidden="true" /><span className="looks-comp"><span className={`aspect-frame aspect-${form.aspect || 'auto'}`} aria-hidden="true"><i /></span><span>{aspectLabels[form.aspect] || 'Auto'}</span></span><span className="looks-sep" aria-hidden="true" /><span className="looks-count">{conceptCount === 1 ? '1 painting' : `${conceptCount} paintings`}</span></span>{oil && <small>Painted in oils</small>}</span>
              <span className="style-change"><span className="sc-label">Style<span className="sc-more"> and canvas</span></span><span className="sc-round" aria-hidden="true"><i>▾</i></span></span>
            </button>
            <span className="cb-est" role="status" title={`${Number(form.concepts) > 1 ? `${form.concepts} paintings` : '1 painting'}, ${oil ? 'with oil painting' : 'no oil'}${estimate.measured ? ', from your recent runs' : ' (rough guess until you finish a run)'}`}><span aria-hidden="true">◷</span> About <b>{formatDuration(estimate.seconds)}</b></span>
            <button className="button primary" disabled={busy || blocked || !form.subject.trim()} title={blocked ? 'Resolve the items below first' : !form.subject.trim() ? 'Describe your scene first' : undefined}>{busy ? 'Preparing…' : 'Begin with a spark'} <span>↗</span></button>
          </div>
          <div id="looks-panel" className={`looks-panel ${styleOpen ? 'open' : ''}`} inert={!styleOpen}>
            <div className="looks-inner" onKeyDown={event => { if (event.key === 'Escape') setStyleOpen(false); }}>
              <fieldset className="style-picker">
                <legend>Painting style</legend>
                <div className="style-chips" role="radiogroup" aria-label="Painting style">
                  {(state?.styles || []).map((style, index) => <button key={style} style={{ '--i': index }} type="button" role="radio" aria-checked={form.style === style} className={`style-chip ${form.style === style ? 'selected' : ''}`} onClick={() => update('style', style)} title={style}>
                    <StyleThumb style={style} />
                    <span className="style-name">{style}</span>
                  </button>)}
                </div>
              </fieldset>
              <div className="looks-two">
                <fieldset className="aspect-picker">
                  <legend>Composition</legend>
                  <div className="aspect-choices">
                    {[['auto', 'Auto'], ['landscape', 'Landscape'], ['portrait', 'Portrait'], ['square', 'Square']].map(([value, label]) => <button key={value} type="button" className={`aspect-choice ${form.aspect === value ? 'selected' : ''}`} aria-pressed={form.aspect === value} onClick={() => update('aspect', value)}>
                      <span className={`aspect-frame aspect-${value}`} aria-hidden="true"><i /></span><span>{label}</span>
                    </button>)}
                  </div>
                </fieldset>
                <div className="count-box">
                  <span className="looks-top-label" id="paintings-label">Paintings</span>
                  <div className="count-step" role="group" aria-labelledby="paintings-label">
                    <button type="button" aria-label="One fewer painting" disabled={conceptCount <= 1} onClick={() => update('concepts', clampConcepts(conceptCount - 1, maxConcepts))}>−</button>
                    <output aria-live="polite">{conceptCount}</output>
                    <button type="button" aria-label="One more painting" disabled={conceptCount >= maxConcepts} onClick={() => update('concepts', clampConcepts(conceptCount + 1, maxConcepts))}>+</button>
                  </div>
                </div>
              </div>
              <button type="button" className={`oil-card ${oil ? 'on' : ''}`} role="switch" aria-checked={oil} onClick={() => update('oil_painting', !oil)}>
                <span className="oil-sw" aria-hidden="true" />
                <span className="oil-text"><b>Paint in oils</b><small>Slower, much richer (Hydrogen Brush).</small></span>
                <span className="oil-eta" title="Extra time oil painting adds to this run">+{formatDuration(oilExtra)}</span>
              </button>
              <button type="button" className="looks-done" onClick={() => setStyleOpen(false)}>Done</button>
              <details className="more-options blue-options"><summary>Canvas and inspiration settings <span>＋</span></summary>
            <div className="form-grid hero-form-grid">
              <Field label="Final max edge (px)"><input type="number" min="256" step="32" value={form.resolution} onChange={event => update('resolution', event.target.value)} /><small className="field-help">Generated references upscale to this size.</small></Field>
            </div>
            {defaults?.inspiration !== false && <fieldset className="source-select"><legend>Inspiration sources</legend><div className="source-list">{(state?.sources || []).map(source => <label key={source.id} className={form.sources.includes(source.id) ? 'source active' : 'source'}><input type="checkbox" checked={form.sources.includes(source.id)} onChange={() => toggleSource(source.id)} />{sourceNames[source.id] || source.label}</label>)}</div></fieldset>}
          </details>
            </div>
          </div>
          {blocked && <div className="preflight-warning" role="status">
            <b>{preflight?.llm_recovering && !preflightIssues.length ? 'Reloading the local model…' : 'Not ready to paint yet'}</b>
            {preflight?.llm_recovering && <p>The local LLM is being reloaded after the last stopped run.</p>}
            <ul>{preflightIssues.map(issue => <li key={`${issue.component}-${issue.message}`}><strong>{issue.component}:</strong> {issue.message} {issue.fix}</li>)}</ul>
          </div>}
          {error && <p className="error-message" role="alert">{error}</p>}
        </form>}
      </section>
      {!active && failedJob && <aside className="home-job-error" role="alert">
        <div className="job-error-main">
          <p className="eyebrow">The last painting {failedJob.status === 'interrupted' ? 'was interrupted' : 'stopped'}</p>
          <h2>{failedJob.subject || 'Painting job'}</h2>
          <p>{failedJob.error_hint || failedJob.error || `Worker exited with code ${failedJob.exit_code ?? 'unknown'}.`}</p>
          <div className="job-error-actions">
            {failedJob.can_retry && <button type="button" className="button primary" onClick={() => retry(failedJob)} disabled={blocked}>Retry</button>}
            <button type="button" className="button quiet" onClick={() => dismiss(failedJob.id)}>Dismiss</button>
          </div>
        </div>
        <details><summary>Show worker log</summary><div className="log-tools"><button type="button" className="button quiet" onClick={async () => toast(await copyText(failedJob.log_tail || '') ? 'Log copied.' : 'Could not copy the log.')}>Copy log</button></div><pre>{failedJob.log_tail || 'The worker did not write a log.'}</pre></details>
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
