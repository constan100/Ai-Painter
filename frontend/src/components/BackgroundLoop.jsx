import { useEffect, useRef, useSyncExternalStore } from 'react';

// Ten paintings, one per Studio style, that loop behind the Studio and Gallery heroes.
// One shared store drives both pages, so the loop never restarts when moving between them
// and the previous/next buttons change the picture everywhere.
const BASE = `${import.meta.env.BASE_URL}backgrounds/`;
// 2560 px wide for desktops; phones and small windows get the 1280 px copy.
const SMALL = typeof window !== 'undefined' && window.matchMedia('(max-width: 900px)').matches;
export const BACKGROUNDS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(n => `${BASE}bg-${n}${SMALL ? '-sm' : ''}.jpg`);
const COUNT = BACKGROUNDS.length;
const LOOP_SECONDS = 250; // a full loop of all ten paintings (25 s each)
const SLIDE_MS = (LOOP_SECONDS * 1000) / COUNT;

let state = { index: Math.floor(Date.now() / SLIDE_MS) % COUNT, at: Date.now() };
let target = state.index;
let timer = null;
const listeners = new Set();

function preload(index) {
  return new Promise(resolve => {
    const image = new Image();
    image.onload = resolve; image.onerror = resolve;
    image.src = BACKGROUNDS[index];
  });
}
function schedule() {
  clearTimeout(timer);
  if (!listeners.size) return;
  timer = setTimeout(() => step(1), Math.max(1000, SLIDE_MS - (Date.now() - state.at)));
}
// Move by `delta` slides. A manual change restarts the 25 s countdown for the next automatic one.
function step(delta) {
  target = (target + delta + COUNT) % COUNT;
  const wanted = target;
  preload(wanted).then(() => {
    if (wanted !== target) return; // a newer click superseded this one
    state = { index: wanted, at: Date.now() };
    listeners.forEach(listener => listener());
    schedule();
  });
}
function subscribe(listener) {
  listeners.add(listener);
  if (listeners.size === 1) schedule();
  return () => { listeners.delete(listener); if (!listeners.size) clearTimeout(timer); };
}
const snapshot = () => state.index;

export function BackgroundLoop({ className }) {
  const index = useSyncExternalStore(subscribe, snapshot);
  const seen = useRef({ cur: index, prev: null });
  if (seen.current.cur !== index) seen.current = { cur: index, prev: seen.current.cur };
  const { cur, prev } = seen.current;
  return <div className={className} aria-hidden="true">
    {prev !== null && <i key={`p${prev}`} className="bg-loop-layer is-prev" style={{ backgroundImage: `url("${BACKGROUNDS[prev]}")` }} />}
    <i key={`c${cur}`} className={`bg-loop-layer ${prev !== null ? 'is-in' : ''}`} style={{ backgroundImage: `url("${BACKGROUNDS[cur]}")` }} />
  </div>;
}

export function BackgroundControls() {
  const index = useSyncExternalStore(subscribe, snapshot);
  return <div className="bg-controls" role="group" aria-label="Change the background painting">
    <button type="button" onClick={() => step(-1)} aria-label="Previous background painting"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg></button>
    <span aria-live="polite">{index + 1} / {COUNT}</span>
    <button type="button" onClick={() => step(1)} aria-label="Next background painting"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" /></svg></button>
  </div>;
}
