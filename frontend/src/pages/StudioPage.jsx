import React, { useEffect, useRef, useState } from 'react';
import { copyText, formatDuration, readStored, request, send, sourceNames, studioPath, styleThumb, thumbUrl, writeStored } from '../api';
import { visionIdeas } from '../visionIdeas';
import { ArtworkCard, Status } from '../components/ArtworkCard';
import { Field } from '../components/Field';
import { BackgroundControls, BackgroundLoop } from '../components/BackgroundLoop';
import { ActiveProgress, CompletedProgress } from '../components/Progress';
import { estimateSeconds } from '../progressMath';
import { useToast } from '../components/Toasts';

const FORM_KEY = 'nocturne.form.v1';
const DISMISSED_KEY = 'nocturne.dismissed-jobs';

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

export function StudioPage({ state, onRefresh }) {
  const toast = useToast();
  const saved = readStored(FORM_KEY, {});
  const [form, setForm] = useState({ subject: '', sources: saved.sources || [], style: saved.style || '', aspect: saved.aspect || 'auto', concepts: clampConcepts(saved.concepts || '1'), resolution: saved.resolution || '1600', oil_painting: saved.oil_painting ?? null });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const [dismissed, setDismissed] = useState(() => readStored(DISMISSED_KEY, []));
  const lastIdeaIndex = useRef(-1);
  const [styleOpen, setStyleOpen] = useState(false);
  const [preflight, setPreflight] = useState(null);
  const defaults = state?.defaults;
  const maxConcepts = Number(defaults?.max_concepts) || MAX_CONCEPTS;
  const hasActive = Boolean(state?.active);

  // Re-check dependencies (LLM, image generator, Docker for oil painting) while the form is visible.
  const oil = Boolean(form.oil_painting ?? defaults?.oil_painting);
  useEffect(() => {
    if (hasActive) return undefined;
    let alive = true;
    const check = () => request(`/api/preflight?oil_painting=${oil ? 1 : 0}`)
      .then(data => { if (alive) setPreflight(data); })
      .catch(() => { if (alive) setPreflight(null); });
    check();
    const timer = setInterval(check, 10000);
    return () => { alive = false; clearInterval(timer); };
  }, [oil, hasActive]);
  const preflightIssues = preflight?.issues || [];
  const blocked = preflightIssues.length > 0 || Boolean(preflight?.llm_recovering);

  useEffect(() => {
    if (!state) return;
    setForm(current => ({
      ...current,
      sources: current.sources.length ? current.sources : state.sources.map(source => source.id),
      style: current.style || defaults?.style || state.styles?.[0] || '',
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
    try {
      await send('/api/run', { ...form, concepts: clampConcepts(form.concepts, maxConcepts), oil_painting: oil, subject: form.subject.trim() });
      setShowNewForm(false); toast('Painting started.'); await onRefresh();
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  function onSubjectKey(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); start(); }
  }
  async function stop() {
    setError('');
    try { await send('/api/stop'); toast('Stopping the painting…'); await onRefresh(); } catch (err) { setError(err.message); }
  }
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
        {active ? <ActiveProgress job={active} timing={state?.timing} onStop={stop} error={error} /> : showProgressForm ? <CompletedProgress run={completedRun} concept={completedConcept} onCreate={() => dismiss(completedRun.run_id)} onView={() => dismiss(completedRun.run_id)} /> : <form className="blue-brief" onSubmit={start}>
          <div className="blue-brief-heading"><span className="eyebrow">Start a new painting</span><span className="brief-star">✦</span></div>
          <h2>Describe your scene</h2>
          <div className="field blue-subject-field">
            <div className="vision-field-heading"><label htmlFor="vision-input">Your vision</label><button type="button" className="inspire-button" onClick={inspire} disabled={busy}><span aria-hidden="true">✦</span> Inspire me</button></div>
            <textarea id="vision-input" maxLength="500" value={form.subject} onChange={event => update('subject', event.target.value)} onKeyDown={onSubjectKey} placeholder="An old stone bridge, lost in moonlit mist…" aria-describedby="vision-hint" />
            <small id="vision-hint" className="field-help">Press Enter to begin · Shift+Enter for a new line</small>
          </div>
          <fieldset className="style-picker">
            <legend>Painting style</legend>
            <button type="button" className="style-current" aria-expanded={styleOpen} aria-controls="style-panel" onClick={() => setStyleOpen(open => !open)}>
              <StyleThumb style={form.style} />
              <span className="style-name">{form.style || 'Choose a style'}</span>
              <span className="style-change">{styleOpen ? 'Close' : 'Change'} <i aria-hidden="true">▾</i></span>
            </button>
            <div id="style-panel" className={`style-panel ${styleOpen ? 'open' : ''}`} inert={!styleOpen}>
              <div className="style-chips" role="radiogroup" aria-label="Painting style" onKeyDown={event => { if (event.key === 'Escape') setStyleOpen(false); }}>
                {(state?.styles || []).map(style => <button key={style} type="button" role="radio" aria-checked={form.style === style} className={`style-chip ${form.style === style ? 'selected' : ''}`} onClick={() => { update('style', style); setStyleOpen(false); }} title={style}>
                  <StyleThumb style={style} />
                  <span className="style-name">{style}</span>
                </button>)}
              </div>
            </div>
          </fieldset>
          <fieldset className="aspect-picker">
            <legend>Composition</legend>
            <div className="aspect-choices">
              {[['auto', 'Auto'], ['landscape', 'Landscape'], ['portrait', 'Portrait'], ['square', 'Square']].map(([value, label]) => <button key={value} type="button" className={`aspect-choice ${form.aspect === value ? 'selected' : ''}`} aria-pressed={form.aspect === value} onClick={() => update('aspect', value)}>
                <span className={`aspect-frame aspect-${value}`} aria-hidden="true"><i /></span><span>{label}</span>
              </button>)}
            </div>
          </fieldset>
          <label className="paint-toggle top-level"><input type="checkbox" checked={oil} onChange={event => update('oil_painting', event.target.checked)} /><span><b>Paint in oils</b><small>Continue the generated references with Hydrogen Brush. Much slower, much richer.</small></span></label>
          <p className="time-hint" role="status"><span aria-hidden="true">◷</span> {Number(form.concepts) > 1 ? `${form.concepts} concepts` : '1 concept'}, {oil ? 'with oil painting' : 'no oil'}: about <b>{formatDuration(estimate.seconds)}</b>{estimate.measured ? ' from your recent runs' : ' (rough guess until you finish a run)'}.</p>
          <details className="more-options blue-options"><summary>Canvas and inspiration settings <span>＋</span></summary>
            <div className="form-grid hero-form-grid">
              <Field label="Concepts"><input type="number" min="1" max={maxConcepts} value={form.concepts} onChange={event => update('concepts', event.target.value === '' ? '' : String(Math.min(maxConcepts, Number(event.target.value) || 1)))} onBlur={() => update('concepts', clampConcepts(form.concepts, maxConcepts))} /></Field>
              <Field label="Final max edge (px)"><input type="number" min="256" step="32" value={form.resolution} onChange={event => update('resolution', event.target.value)} /><small className="field-help">Generated references upscale to this size.</small></Field>
            </div>
            <fieldset className="source-select"><legend>Inspiration sources</legend><div className="source-list">{(state?.sources || []).map(source => <label key={source.id} className={form.sources.includes(source.id) ? 'source active' : 'source'}><input type="checkbox" checked={form.sources.includes(source.id)} onChange={() => toggleSource(source.id)} />{sourceNames[source.id] || source.label}</label>)}</div></fieldset>
          </details>
          {blocked && <div className="preflight-warning" role="status">
            <b>{preflight?.llm_recovering && !preflightIssues.length ? 'Reloading the local model…' : 'Not ready to paint yet'}</b>
            {preflight?.llm_recovering && <p>The local LLM is being reloaded after the last stopped run.</p>}
            <ul>{preflightIssues.map(issue => <li key={`${issue.component}-${issue.message}`}><strong>{issue.component}:</strong> {issue.message} {issue.fix}</li>)}</ul>
          </div>}
          <div className="form-actions blue-submit"><button className="button primary" disabled={busy || blocked || !form.subject.trim()} title={blocked ? 'Resolve the items above first' : !form.subject.trim() ? 'Describe your scene first' : undefined}>{busy ? 'Preparing…' : 'Begin with a spark'} <span>↗</span></button><span className="private-note">A little patience goes a long way.</span></div>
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
