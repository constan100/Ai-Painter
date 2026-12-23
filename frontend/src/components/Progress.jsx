import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { formatDuration, progressSteps, studioPath } from '../api';
import { paintingLabel, t } from '../i18n';
import { estimateSeconds, progressStage } from '../progressMath';

function useNow(active) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

export function ProgressSteps({ stage, oil = false, complete = false }) {
  const steps = progressSteps(oil);
  const current = complete ? steps.length : Math.max(0, Math.min(stage, steps.length - 1));
  return <ol className="ps-steps" aria-label={t('progress.label')}>
    {steps.map(({ id }, index) => {
      const label = t(`progress.step.${id}`);
      const done = complete || index < current;
      const now = !complete && index === current;
      return <li key={label} className={`${done ? 'done' : ''} ${now ? 'current' : ''}`} aria-current={now ? 'step' : undefined}>
        <span className="ps-mark">{done ? '✓' : now ? '•' : ''}</span><span className="ps-label">{label}</span><span className="ps-note">{done ? t('progress.done') : now ? t('progress.now') : ''}</span>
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

const ICON_PATHS = {
  search: <><circle cx="11" cy="11" r="7" /><path d="m21 21-4.35-4.35" /></>,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  palette: <><path d="M12 3a9 9 0 1 0 0 18c1.1 0 2-.9 2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1.1.9-2 2-2h2.3A3.7 3.7 0 0 0 21 10.7C21 6.4 17 3 12 3z" /><circle cx="7.5" cy="10.5" r=".6" /><circle cx="12" cy="7.5" r=".6" /><circle cx="16.5" cy="10.5" r=".6" /></>,
  brush: <><path d="m9.06 11.9 8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08" /><path d="M7.07 14.94c-1.66 0-3 1.35-3 3.02 0 1.33-2.5 1.52-2 2.02 1.08 1.1 2.49 2.02 4 2.02 2.2 0 4-1.8 4-4.04a3.01 3.01 0 0 0-3-3.02z" /></>,
  star: <path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z" />,
  check: <path d="M20 6 9 17l-5-5" />,
};
function Icon({ name, size = 22 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICON_PATHS[name]}</svg>;
}
const easeInOut = u => (u < 0.5 ? 4 * u * u * u : 1 - ((-2 * u + 2) ** 3) / 2);

function reducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

// Position of the travelling light along the rail (0..4), eased whenever the stage changes.
function useStagePos(stage) {
  const [pos, setPos] = useState(stage);
  const [moving, setMoving] = useState(false);
  const from = useRef(stage);
  useEffect(() => {
    if (reducedMotion()) { setPos(stage); from.current = stage; return undefined; }
    const start = performance.now();
    const origin = from.current;
    if (origin === stage) return undefined;
    let frame;
    const tick = now => {
      const u = Math.min(1, (now - start) / 1100);
      const value = origin + (stage - origin) * easeInOut(u);
      from.current = value; setPos(value); setMoving(u < 1);
      if (u < 1) frame = requestAnimationFrame(tick); else from.current = stage;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [stage]);
  return { pos, moving };
}

// The generated image is revealed behind the card by a sweep of gold light instead of appearing at once.
// A new image (for example the next Hydrogen Brush frame) sweeps in over the previous one.
function RevealBackdrop({ url }) {
  const [layers, setLayers] = useState([]);
  useEffect(() => {
    if (!url) return;
    setLayers(current => (current.length && current[current.length - 1].url === url ? current : [...current.slice(-2), { url, id: `${Date.now()}-${current.length}`, go: false }]));
  }, [url]);
  const ready = id => {
    setLayers(current => current.map(layer => (layer.id === id ? { ...layer, go: true } : layer)));
    setTimeout(() => setLayers(current => (current.length > 1 && current[current.length - 1].id === id ? [current[current.length - 1]] : current)), 3200);
  };
  return <div className="cine-reveal" aria-hidden="true">
    {layers.map(layer => <div key={layer.id} className={`cine-sweep ${layer.go ? 'go' : ''}`}>
      <img className="cine-reveal-img" src={layer.url} alt="" onLoad={() => ready(layer.id)} />
      <i className="cine-beam" />
    </div>)}
  </div>;
}

// Gold light ribbons and drifting dust behind the card. One static frame under reduced motion.
function GoldLight({ progress }) {
  const canvas = useRef(null);
  const level = useRef(progress);
  level.current = progress;
  useEffect(() => {
    const el = canvas.current;
    if (!el) return undefined;
    const ctx = el.getContext('2d');
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    let width = 0; let height = 0; let frame;
    const resize = () => { width = el.clientWidth; height = el.clientHeight; el.width = width * dpr; el.height = height * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
    resize();
    const observer = new ResizeObserver(resize); observer.observe(el);
    const dust = Array.from({ length: 70 }, () => ({ x: Math.random(), y: Math.random(), v: 0.02 + Math.random() * 0.05, s: 0.6 + Math.random() * 1.5, f: Math.random() * 6 }));
    const draw = now => {
      const t = now / 1000; const p = 0.45 + level.current * 0.55;
      ctx.clearRect(0, 0, width, height); ctx.globalCompositeOperation = 'lighter';
      for (let k = 0; k < 6; k++) {
        ctx.beginPath();
        for (let i = 0; i <= width; i += 6) {
          const u = i / width;
          const y = height * 0.36 + Math.sin(u * 5 + t * 0.6 + k * 0.5) * 9 * p * Math.sin(u * Math.PI) + Math.sin(u * 11 - t * 0.8 + k) * 4;
          if (i) ctx.lineTo(i, y); else ctx.moveTo(i, y);
        }
        ctx.strokeStyle = `rgba(235,190,110,${(0.08 + 0.4 * (1 - k / 6)) * p})`;
        ctx.lineWidth = k === 0 ? 2 : 1; ctx.shadowColor = 'rgba(240,190,100,.9)'; ctx.shadowBlur = k === 0 ? 12 : 5; ctx.stroke();
      }
      ctx.shadowBlur = 0;
      for (const q of dust) {
        q.y -= q.v * 0.016; if (q.y < 0) q.y = 1;
        ctx.fillStyle = `rgba(243,220,160,${(0.2 + 0.5 * Math.abs(Math.sin(t * 1.2 + q.f))) * p})`;
        ctx.beginPath(); ctx.arc(q.x * width + Math.sin(t * 0.5 + q.f) * 8, q.y * height, q.s, 0, 6.3); ctx.fill();
      }
      ctx.globalCompositeOperation = 'source-over';
      if (!reducedMotion()) frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); observer.disconnect(); };
  }, []);
  return <canvas ref={canvas} className="cine-light" aria-hidden="true" />;
}

function StageRail({ stage, steps }) {
  const count = steps.length;
  const { pos, moving } = useStagePos(stage);
  const lastLit = useRef(-1);
  const [popped, setPopped] = useState(-1);
  const current = Math.min(stage, count - 1);
  const arrived = pos >= current - 0.02;
  useEffect(() => { if (arrived && lastLit.current !== current) { lastLit.current = current; setPopped(current); } }, [arrived, current]);
  const percent = (pos / (count - 1)) * 100;
  const gap = 100 / count;
  return <div className="cine-rail">
    <div className="cine-track" style={{ left: `${gap / 2}%`, right: `${gap / 2}%` }} aria-hidden="true">
      <div className="cine-fill" style={{ width: `${percent}%` }} />
      {moving && <><div className="cine-tail" style={{ left: `${Math.max(0, percent - 9)}%`, width: `${Math.min(9, percent)}%` }} /><div className="cine-comet" style={{ left: `${percent}%` }} /></>}
    </div>
    <ol className="cine-nodes" aria-label={t('progress.label')}>
      {steps.map(({ id, icon }, index) => {
        const label = t(`progress.step.${id}`);
        const reached = index === 0 || pos >= index - 0.02;
        const done = index < stage && reached;
        const now = index === current && reached;
        return <li key={label} className={`cine-node ${done ? 'done' : ''} ${now ? 'cur' : ''}`} style={{ left: `${index * gap}%`, width: `${gap}%` }} aria-current={now ? 'step' : undefined}>
          <span className={`cine-icon ${popped === index && now ? 'pop' : ''}`} key={popped === index && now ? `pop-${index}` : `s-${index}`}><Icon name={icon} /><span className="cine-check" aria-hidden="true"><Icon name="check" size={12} /></span></span>
          <span className="cine-label">{label}</span>
          <span className="cine-now">{done ? t('progress.done') : now ? t('progress.now') : ''}</span>
        </li>;
      })}
    </ol>
  </div>;
}

const STATUS_KEYS = { preparing: 'progress.waiting', generating: 'progress.generating', ready: 'progress.imageReady', painting: 'progress.painting', completed: 'progress.statusDone' };
const conceptStatus = concept => (concept.status === 'painting' && concept.progress_pct != null ? t('progress.paintingPct', { pct: Math.round(concept.progress_pct) }) : STATUS_KEYS[concept.status] ? t(STATUS_KEYS[concept.status]) : concept.status);

// One card per concept, below the progress card: waiting, being painted, or its finished image (revealed with a gold sweep).
function GeneratedCards({ job, concepts, stage, displayedId, onPick }) {
  const total = Math.max(1, Number(job.concept_count) || concepts.length || 1);
  const items = Array.from({ length: total }, (_, index) => {
    const id = `concept_${index + 1}`;
    return concepts.find(concept => concept.concept_id === id) || { concept_id: id, status: 'preparing' };
  });
  // Images are painted one after another: the first card still without a picture is the one in progress.
  const activeId = stage >= 2 ? items.find(item => !item.preview_url)?.concept_id : null;
  return <div className="gen-cards" style={{ '--gen-cols': Math.min(total, 4) }} role="list" aria-label={t('progress.generated')}>
    {items.map((item, index) => {
      const done = Boolean(item.preview_url);
      const state = done ? 'done' : item.concept_id === activeId ? 'active' : 'wait';
      const label = done ? conceptStatus(item) : state === 'active' ? t('progress.paintingEllipsis') : t('progress.waiting');
      const title = item.title && item.title !== item.concept_id ? item.title : t('painting.n', { n: index + 1 });
      const body = <>
        <span className="gen-im">
          {done && <><img src={item.preview_url} alt="" /><i className="gen-sweep" /></>}
          {!done && <b className="gen-num">{index + 1}</b>}
        </span>
        <span className="gen-meta"><span>{title}</span><em>{label}</em></span>
      </>;
      return done
        ? <button key={item.concept_id} type="button" role="listitem" className={`gen-card ${state} ${item.concept_id === displayedId ? 'on' : ''}`} onClick={() => onPick(item.concept_id)} aria-label={`${title}, ${label}. ${t('progress.showBg')}`}>{body}</button>
        : <div key={item.concept_id} role="listitem" className={`gen-card ${state}`}>{body}</div>;
    })}
  </div>;
}

// When the form has just been submitted, the card grows out of the form's box: it opens up in height and eases from the form's width to its own.
function useLaunchGrow(stackRef, launch, onLaunched) {
  const played = useRef(false);
  useLayoutEffect(() => {
    if (played.current) return undefined;
    played.current = true;
    const stack = stackRef.current;
    const card = stack?.querySelector('.progress-cine');
    const fresh = launch && Date.now() - launch.at < 10000;
    if (!fresh || !card || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { onLaunched?.(); return undefined; }
    const box = card.getBoundingClientRect();
    const overlaps = launch.top < box.bottom && launch.bottom > box.top && launch.left < box.right && launch.right > box.left;
    if (!overlaps) { onLaunched?.(); return undefined; }
    // Height: the card is cut to the form's top and bottom, then opened. Width: the stack starts as wide as the form and eases to its own width.
    const inset = [launch.top - box.top, 0, box.bottom - launch.bottom, 0].map(value => `${Math.max(0, Math.round(value))}px`).join(' ');
    const timing = { duration: 800, easing: 'cubic-bezier(.65,0,.25,1)' };
    card.animate([{ clipPath: `inset(${inset})` }, { clipPath: 'inset(0px 0px 0px 0px)' }], timing);
    const stackWidth = stack.getBoundingClientRect().width;
    const formWidth = launch.right - launch.left;
    if (Math.abs(formWidth - stackWidth) > 2) stack.animate([{ width: `${Math.round(formWidth)}px` }, { width: `${Math.round(stackWidth)}px` }], timing);
    stack.classList.add('launch-in');
    const timer = setTimeout(() => { stack.classList.remove('launch-in'); onLaunched?.(); }, 2200);
    return () => clearTimeout(timer);
  }, []);
}

export function ActiveProgress({ job, timing, onStop, error, launch, onLaunched, stopping }) {
  const stackRef = useRef(null);
  useLaunchGrow(stackRef, launch, onLaunched);
  const concepts = job.live_concepts || [];
  const [picked, setPicked] = useState('');
  const now = useNow(true);
  // The server measures progress from the run's own logs; fall back to the log-event guess for jobs it cannot measure.
  const measured = job.progress || null;
  const steps = progressSteps(job.oil_painting);
  const rawStage = measured ? measured.stage : progressStage(job);
  const currentStage = Math.min(rawStage, steps.length - 1);
  // Remember the order in which images arrive so the newest one is revealed as soon as it is saved.
  const arrivals = useRef(new Map());
  for (const concept of concepts) if (concept.preview_url && !arrivals.current.has(concept.concept_id)) arrivals.current.set(concept.concept_id, arrivals.current.size + 1);
  const newest = concepts.filter(concept => concept.preview_url).sort((a, b) => arrivals.current.get(b.concept_id) - arrivals.current.get(a.concept_id))[0];
  const displayedConcept = concepts.find(concept => concept.concept_id === picked) || newest || concepts[0];
  const readyCount = concepts.filter(concept => concept.preview_url).length;
  const previewUrl = displayedConcept?.preview_url;
  const stateText = displayedConcept?.phase_text || measured?.detail || t(`progress.say.${steps[currentStage].id}`);
  const paintPct = displayedConcept?.progress_pct != null ? Math.round(displayedConcept.progress_pct) : null;

  const started = Date.parse(job.started_at || '') || now;
  const elapsed = Math.max(0, (now - started) / 1000);
  const estimate = estimateSeconds(timing, { oil: job.oil_painting, concepts: job.concept_count });
  let overall;
  let remaining;
  if (measured) {
    overall = Math.min(99, Math.max(0, measured.percent));
    remaining = measured.eta_s ?? estimate.seconds - elapsed;
  } else {
    // Painting and finalizing are near-instant without oil painting, so weight the stages by where time actually goes.
    const weights = job.oil_painting ? [0.08, 0.07, 0.2, 0.6, 0.05] : [0.25, 0.15, 0.55, 0.04, 0.01];
    const before = weights.slice(0, rawStage).reduce((sum, value) => sum + value, 0);
    const within = rawStage === 3 && paintPct != null ? paintPct / 100 : 0.35;
    const stageFraction = Math.min(1, before + weights[rawStage] * within);
    const timeFraction = Math.min(0.95, elapsed / estimate.seconds);
    overall = Math.round(Math.min(97, 100 * (estimate.measured ? (stageFraction + timeFraction) / 2 : Math.max(stageFraction, timeFraction * 0.8))));
    remaining = estimate.seconds - elapsed;
  }
  const eta = remaining > 20 ? t('progress.left', { time: formatDuration(remaining) }) : t('progress.finishing');

  return <div className="progress-stack" ref={stackRef}>
  <section className={`blue-brief progress-brief progress-split progress-cine ${stopping ? 'is-stopping' : ''}`} aria-labelledby="progress-title">
    <RevealBackdrop url={previewUrl} />
    <GoldLight progress={overall / 100} />
    <div className="cine-body">
      <p className="eyebrow cine-eyebrow">{t('progress.inProgress')} <span className="progress-pulse"><i /> {stopping ? t('progress.stopping') : t('progress.live')}</span></p>
      <h2 id="progress-title">{t('progress.creating1')} <em>{t('progress.creating2')}</em></h2>
      <p className="progress-subtitle">{job.subject || t('progress.defaultSub')}{job.concept_count > 1 ? ` · ${t('studio.paintingCount', { n: job.concept_count })}${readyCount ? ` · ${t('progress.ready', { n: readyCount })}` : ''}` : ''}</p>
      <StageRail stage={currentStage} steps={steps} />
      <div className="cine-strip">
        {previewUrl && <img className="cine-thumb" src={previewUrl} alt={displayedConcept?.title || t('progress.preview')} />}
        <div className="cine-strip-text">
          <span className="cine-state" role="status" aria-live="polite">{stateText}</span>
          <span className="cine-meta">{t('progress.elapsed', { time: formatDuration(elapsed) })} · {eta}{measured || estimate.measured ? '' : t('progress.rough')}{paintPct != null ? t('progress.brush', { pct: paintPct }) : ''}</span>
        </div>
        <b className="cine-percent" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={overall} aria-label={t('progress.overall')}>{overall}%</b>
      </div>
      <div className="cine-actions"><button className="button danger" onClick={onStop} disabled={stopping}>{stopping ? t('progress.stoppingBtn') : t('progress.stop')}</button></div>
      {error && <p className="error-message" role="alert">{error}</p>}
    </div>
  </section>
  {job.concept_count > 1 && <GeneratedCards job={job} concepts={concepts} stage={rawStage} displayedId={displayedConcept?.concept_id} onPick={setPicked} />}
  </div>;
}

export function CompletedProgress({ run, concept, onCreate, onView }) {
  const others = (run.concepts || []).filter(item => item.final_url && item.concept_id !== concept.concept_id);
  const detailsHref = studioPath(`/run/${encodeURIComponent(run.run_id)}#${encodeURIComponent(concept.concept_id)}`);
  return <section className="blue-brief progress-brief progress-split completed-brief" aria-live="polite">
    <div className="ps-canvas">
      <div className="ps-frame has-image"><img className="progress-reveal" src={concept.final_url} alt={concept.title || run.subject || t('progress.generatedPainting')} /></div>
      <div className="ps-meta"><span>{concept.title || run.subject || t('progress.completedPainting')}</span><span>{paintingLabel(concept.concept_id)}</span></div>
    </div>
    <div className="ps-side">
      <div className="ps-top"><span className="eyebrow">{t('progress.completeEyebrow')}</span><span className="progress-finished">{t('progress.finished')}</span></div>
      <h2>{t('progress.readyTitle1')} <em>{t('progress.readyTitle2')}</em></h2>
      <p className="progress-subtitle">{t('progress.readySub')}</p>
      <ProgressSteps stage={0} oil={Boolean(run.oil_painting)} complete />
      {others.length > 0 && <div className="ps-more" aria-label={t('progress.morePaintings')}>
        {others.map(item => <a key={item.concept_id} href={studioPath(`/run/${encodeURIComponent(run.run_id)}#${encodeURIComponent(item.concept_id)}`)} onClick={onView} title={item.title || item.concept_id}><img src={item.final_url} alt={item.title || item.concept_id} loading="lazy" /></a>)}
      </div>}
      <div className="ps-actions"><a className="button primary" href={detailsHref} onClick={onView}>{t('progress.viewPaintings')} <span>↗</span></a><button type="button" className="progress-new-button" onClick={onCreate}>{t('progress.another')}</button></div>
    </div>
  </section>;
}
