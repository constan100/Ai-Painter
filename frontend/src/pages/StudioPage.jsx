import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { formatDuration, readStored, request, send, sourceNames, studioPath, styleThumb, thumbUrl, writeStored } from '../api';
import { visionIdeas } from '../visionIdeas';
import { useAccess } from '../components/Access';
import { Field } from '../components/Field';
import { BackgroundControls, BackgroundLoop } from '../components/BackgroundLoop';
import { ActiveProgress, CompletedProgress } from '../components/Progress';
import { estimateSeconds } from '../progressMath';
import { useToast } from '../components/Toasts';
import { sourceLabel, styleLabel, t } from '../i18n';

const FORM_KEY = 'nocturne.form.v1';
const DISMISSED_KEY = 'nocturne.dismissed-jobs';

// Offline visitors write to the owner from their own mail app.
const ACCESS_MAILTO = `mailto:mehdihrairi6@gmail.com?subject=${encodeURIComponent(t('studio.mailSubject'))}&body=${encodeURIComponent(t('studio.mailBody'))}`;

const aspectLabels = { auto: t('studio.auto'), landscape: t('studio.landscape'), portrait: t('studio.portrait'), square: t('studio.square') };

// A style's picture, made from a painting generated in that style (a coloured block when it has none).
function StyleThumb({ style }) {
  const tint = [...String(style)].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % 360;
  return <span className="style-thumb" aria-hidden="true" style={{ background: `linear-gradient(135deg, hsl(${tint} 22% 22%), hsl(${(tint * 3 + 40) % 360} 28% 38%))` }}>
    <img key={style} src={styleThumb(style)} alt="" loading="lazy" draggable="false" onError={event => { event.currentTarget.style.display = 'none'; }} />
  </span>;
}

// The server accepts at most this many concepts per run (it reports its own limit in state.defaults.max_concepts).
const MAX_CONCEPTS = 4;
const clampConcepts = (value, max = MAX_CONCEPTS) => String(Math.min(max, Math.max(1, Math.round(Number(value)) || 1)));

export function StudioPage({ state, onRefresh }) {
  const toast = useToast();
  const { visitor, offline, unlock } = useAccess();
  const locked = (visitor || Boolean(state?.visitor)) && !offline;   // signed-out visitors get a locked card; an offline studio still shows the form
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
    if (hasActive || locked || offline) return undefined;
    let alive = true;
    const check = () => request(`/api/preflight?oil_painting=${oil ? 1 : 0}`)
      .then(data => { if (alive) setPreflight(data); })
      .catch(() => { if (alive) setPreflight(null); });
    check();
    const timer = setInterval(check, 10000);
    return () => { alive = false; clearInterval(timer); };
  }, [oil, hasActive, locked, offline]);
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
    if (offline) return;
    if (locked) { unlock(); return; }
    if (busy || blocked || !form.subject.trim()) return;
    setBusy(true); setError('');
    const box = formRef.current?.getBoundingClientRect();
    if (box) setLaunch({ top: box.top, left: box.left, right: box.right, bottom: box.bottom, at: Date.now() });
    try {
      await send('/api/run', { ...form, concepts: clampConcepts(form.concepts, maxConcepts), oil_painting: oil, subject: form.subject.trim() });
      setShowNewForm(false); toast(t('studio.started')); await onRefresh();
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
    try { await send('/api/stop'); toast(t('studio.stopping')); await onRefresh(); }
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
          <p className="eyebrow">{t('studio.eyebrow')}</p>
          <h1>{t('studio.title1')}<br />{t('studio.title2')}</h1>
          <p>{t('studio.lead1')}<br />{t('studio.lead2')}</p>
          <div className="journey-steps" aria-label={t('studio.processAria')}>
            <span><i>01</i> {t('studio.step1')}</span><b /><span><i>02</i> {t('studio.step2')}</span><b /><span><i>03</i> {t('studio.step3')}</span>
          </div>
        </div>
        {active ? <ActiveProgress job={active} timing={state?.timing} onStop={stop} error={error} launch={launch} onLaunched={() => setLaunch(null)} stopping={stopping} /> : showProgressForm ? <CompletedProgress run={completedRun} concept={completedConcept} onCreate={() => dismiss(completedRun.run_id)} onView={() => dismiss(completedRun.run_id)} /> : <form className={`blue-brief command-bar ${busy ? 'launching' : ''}`} ref={formRef} onSubmit={start}>
          <div className="cb-write">
            <div className="vision-field-heading"><label htmlFor="vision-input">{t('studio.describe')}</label><small id="vision-hint" className="field-help">{t('studio.hint')}</small><button type="button" className="inspire-button" onClick={inspire} disabled={busy}><span aria-hidden="true">✦</span> {t('studio.inspire')}</button></div>
            <textarea id="vision-input" maxLength="500" value={form.subject} onChange={event => update('subject', event.target.value)} onKeyDown={onSubjectKey} placeholder={t('studio.placeholder')} aria-describedby="vision-hint" rows="2" />
          </div>
          <div className="cb-bar">
            <button type="button" className="looks-pill" aria-label={t('studio.looksAria', { style: form.style ? styleLabel(form.style) : t('studio.noneChosen'), aspect: (aspectLabels[form.aspect] || aspectLabels.auto).toLowerCase(), count: t('studio.paintingCount', { n: conceptCount }), oil: oil ? t('studio.oilAria') : '' })} aria-expanded={styleOpen} aria-controls="looks-panel" onClick={() => setStyleOpen(open => !open)}>
              <StyleThumb style={form.style} />
              <span className="looks-summary"><span className="looks-name"><b>{form.style ? styleLabel(form.style) : t('studio.chooseStyle')}</b><span className="looks-sep" aria-hidden="true" /><span className="looks-comp"><span className={`aspect-frame aspect-${form.aspect || 'auto'}`} aria-hidden="true"><i /></span><span>{aspectLabels[form.aspect] || aspectLabels.auto}</span></span><span className="looks-sep" aria-hidden="true" /><span className="looks-count">{t('studio.paintingCount', { n: conceptCount })}</span></span>{oil && <small>{t('studio.oilNote')}</small>}</span>
              <span className="style-change"><span className="sc-label">{t('studio.styleBtn')}<span className="sc-more">{t('studio.andCanvas')}</span></span><span className="sc-round" aria-hidden="true"><i>▾</i></span></span>
            </button>
            <span className="cb-est" role="status" title={t('studio.estTitle', { count: t('studio.paintingCount', { n: conceptCount }), oil: oil ? t('studio.estOil') : t('studio.estNoOil'), basis: estimate.measured ? t('studio.estMeasured') : t('studio.estGuess') })}><span aria-hidden="true">◷</span> {t('studio.aboutTime')} <b>{formatDuration(estimate.seconds)}</b></span>
            {locked ? <button type="button" className="button primary" onClick={unlock}>{t('studio.unlock')} <span>↗</span></button> : offline ? <a className="button primary request-access" href={ACCESS_MAILTO}><i aria-hidden="true" />{t('studio.requestAccess')} <span>↗</span></a> : <button className="button primary" disabled={busy || blocked || !form.subject.trim()} title={blocked ? t('studio.resolveFirst') : !form.subject.trim() ? t('studio.describeFirst') : undefined}>{busy ? t('studio.preparing') : t('studio.begin')} <span>↗</span></button>}
          </div>
          <div id="looks-panel" className={`looks-panel ${styleOpen ? 'open' : ''}`} inert={!styleOpen}>
            <div className="looks-inner" onKeyDown={event => { if (event.key === 'Escape') setStyleOpen(false); }}>
              <fieldset className="style-picker">
                <legend>{t('studio.paintingStyle')}</legend>
                <div className="style-chips" role="radiogroup" aria-label={t('studio.paintingStyle')}>
                  {(state?.styles || []).map((style, index) => <button key={style} style={{ '--i': index }} type="button" role="radio" aria-checked={form.style === style} className={`style-chip ${form.style === style ? 'selected' : ''}`} onClick={() => update('style', style)} title={styleLabel(style)}>
                    <StyleThumb style={style} />
                    <span className="style-name">{styleLabel(style)}</span>
                  </button>)}
                </div>
              </fieldset>
              <div className="looks-two">
                <fieldset className="aspect-picker">
                  <legend>{t('studio.composition')}</legend>
                  <div className="aspect-choices">
                    {Object.entries(aspectLabels).map(([value, label]) => <button key={value} type="button" className={`aspect-choice ${form.aspect === value ? 'selected' : ''}`} aria-pressed={form.aspect === value} onClick={() => update('aspect', value)}>
                      <span className={`aspect-frame aspect-${value}`} aria-hidden="true"><i /></span><span>{label}</span>
                    </button>)}
                  </div>
                </fieldset>
                <div className="count-box">
                  <span className="looks-top-label" id="paintings-label">{t('studio.paintings')}</span>
                  <div className="count-step" role="group" aria-labelledby="paintings-label">
                    <button type="button" aria-label={t('studio.fewer')} disabled={conceptCount <= 1} onClick={() => update('concepts', clampConcepts(conceptCount - 1, maxConcepts))}>−</button>
                    <output aria-live="polite">{conceptCount}</output>
                    <button type="button" aria-label={t('studio.more')} disabled={conceptCount >= maxConcepts} onClick={() => update('concepts', clampConcepts(conceptCount + 1, maxConcepts))}>+</button>
                  </div>
                </div>
              </div>
              <button type="button" className={`oil-card ${oil ? 'on' : ''}`} role="switch" aria-checked={oil} onClick={() => update('oil_painting', !oil)}>
                <span className="oil-sw" aria-hidden="true" />
                <span className="oil-text"><b>{t('studio.oil')}</b><small>{t('studio.oilSub')}</small></span>
                <span className="oil-eta" title={t('studio.oilEta')}>+{formatDuration(oilExtra)}</span>
              </button>
              <button type="button" className="looks-done" onClick={() => setStyleOpen(false)}>{t('studio.done')}</button>
              <details className="more-options blue-options"><summary>{t('studio.moreOptions')} <span>＋</span></summary>
            <div className="form-grid hero-form-grid">
              <Field label={t('studio.maxEdge')}><input type="number" min="256" step="32" value={form.resolution} onChange={event => update('resolution', event.target.value)} /><small className="field-help">{t('studio.maxEdgeHelp')}</small></Field>
            </div>
            {defaults?.inspiration !== false && <fieldset className="source-select"><legend>{t('studio.sources')}</legend><div className="source-list">{(state?.sources || []).map(source => <label key={source.id} className={form.sources.includes(source.id) ? 'source active' : 'source'}><input type="checkbox" checked={form.sources.includes(source.id)} onChange={() => toggleSource(source.id)} />{sourceLabel(source.id, sourceNames[source.id] || source.label)}</label>)}</div></fieldset>}
          </details>
            </div>
          </div>
          {blocked && <div className="preflight-warning" role="status">
            <b>{preflight?.llm_recovering && !preflightIssues.length ? t('studio.reloading') : t('studio.notReady')}</b>
            {preflight?.llm_recovering && <p>{t('studio.recovering')}</p>}
            <ul>{preflightIssues.map(issue => <li key={`${issue.component}-${issue.message}`}><strong>{issue.component}:</strong> {issue.message} {issue.fix}</li>)}</ul>
          </div>}
          {error && <p className="error-message" role="alert">{error}</p>}
        </form>}
      </section>
    </main>
  </>;
}
