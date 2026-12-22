export const sourceNames = {
  wikimedia_commons: 'Wikimedia Commons', openverse: 'Openverse', met: 'The Met',
  artic: 'Art Institute of Chicago', cleveland: 'Cleveland Museum of Art', nasa: 'NASA Image Library',
  loc: 'Library of Congress', rijksmuseum: 'Rijksmuseum', internet_archive: 'Internet Archive',
};

// The rail only shows steps that take real time; oil painting adds a fourth.
const STEPS = [
  { label: 'Explore Ideas', icon: 'search', saying: 'Gathering inspiration…' },
  { label: 'Plan the Painting', icon: 'eye', saying: 'Planning the painting…' },
  { label: 'Generate the Image', icon: 'palette', saying: 'Generating the image…' },
  { label: 'Oil Painting', icon: 'brush', saying: 'Laying in the colour…' },
];
export const progressSteps = oil => (oil ? STEPS : STEPS.slice(0, 3));

// "concept_2" -> "Painting 2" (the ids stay as they are on the server).
export const paintingLabel = id => { const m = /^concept_(\d+)$/.exec(id || ''); return m ? `Painting ${m[1]}` : id; };

export async function request(path, options) {
  let response;
  try { response = await fetch(path, { cache: 'no-store', ...options }); }
  catch { throw new Error('Painter Studio API is unreachable. Keep `uv run painter-studio --no-browser` running on port 8765.'); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

export function send(path, payload = {}) {
  return request(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
}

// Vite serves the frontend under /ui/, while the bundled studio serves it at /.
export function studioPath(path = '/') {
  const prefix = window.location.pathname.startsWith('/ui/') ? '/ui' : '';
  return `${prefix}${path.startsWith('/') ? path : `/${path}`}`;
}

export function currentRoute() {
  const path = window.location.pathname.replace(/^\/ui(?=\/|$)/, '') || '/';
  return path === '/gallery' ? 'gallery' : path.startsWith('/run/') ? 'detail' : 'studio';
}

// /files/<run>/<path> -> cached JPEG thumbnail
export function thumbUrl(url, width = 640) {
  if (!url || !url.startsWith('/files/')) return url;
  return `${url.replace('/files/', '/thumb/')}?w=${width}`;
}

export function formatDuration(seconds) {
  const total = Math.max(0, Math.round(seconds || 0));
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  if (minutes >= 60) return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
  if (minutes >= 1) return rest >= 30 && minutes < 10 ? `${minutes + 1} min` : `${minutes} min`;
  return `${rest} s`;
}

export function readStored(key, fallback) {
  try { const value = JSON.parse(window.localStorage.getItem(key)); return value ?? fallback; } catch { return fallback; }
}

export function writeStored(key, value) {
  try { window.localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ }
}

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {
    const area = document.createElement('textarea');
    area.value = text; area.style.position = 'fixed'; area.style.opacity = '0';
    document.body.appendChild(area); area.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch { ok = false; }
    area.remove();
    return ok;
  }
}

// Thumbnail for a painting style: public/styles/<slug>.jpg, made from a painting generated in that style.
export const styleThumb = style => `${import.meta.env.BASE_URL}styles/${String(style).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')}.jpg`;
