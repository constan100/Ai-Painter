export const sourceNames = {
  wikimedia_commons: 'Wikimedia Commons', openverse: 'Openverse', met: 'The Met',
  artic: 'Art Institute of Chicago', cleveland: 'Cleveland Museum of Art', nasa: 'NASA Image Library',
  loc: 'Library of Congress', rijksmuseum: 'Rijksmuseum', internet_archive: 'Internet Archive',
};

// The rail only shows steps that take real time; oil painting adds a fourth.
const STEPS = [
  { id: 'explore', icon: 'search' },
  { id: 'plan', icon: 'eye' },
  { id: 'generate', icon: 'palette' },
  { id: 'oil', icon: 'brush' },
];
export const progressSteps = oil => (oil ? STEPS : STEPS.slice(0, 3));

// When the site is hosted apart from the studio server, build with VITE_API_BASE=https://api.example.com.
// Left empty, the page talks to the server it was loaded from (local use, or the bundled studio).
export const API_BASE = String(import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');
const SERVED_PATH = /^\/(files|thumb|download)\//;
// The server returns image and download links as paths; point them at the API host.
const rebase = value => {
  if (!API_BASE) return value;
  if (typeof value === 'string') return SERVED_PATH.test(value) ? `${API_BASE}${value}` : value;
  if (Array.isArray(value)) return value.map(rebase);
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, rebase(item)]));
  return value;
};

// The hosted site keeps a static copy of the favourite paintings (made by `painter-export-showcase`), so the gallery
// still shows examples when the computer that paints is switched off.
const SHOWCASE = `${import.meta.env.BASE_URL}showcase/`;
const showcaseFile = path => {
  if (path.split('?')[0] === '/api/gallery') return 'gallery.json';
  if (path.split('?')[0] === '/api/state') return 'state.json';
  const run = /^\/api\/run\/([^/?#]+)/.exec(path);
  return run ? `runs/${run[1]}.json` : null;
};
const fromShowcase = value => {
  if (typeof value === 'string') return value.startsWith('showcase:') ? `${SHOWCASE}${value.slice(9)}` : value;
  if (Array.isArray(value)) return value.map(fromShowcase);
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, fromShowcase(item)]));
  return value;
};
const offlineError = () => Object.assign(new Error('The studio is offline right now.'), { offline: true });

export async function request(path, options) {
  let response;
  try { response = await fetch(`${API_BASE}${path}`, { cache: 'no-store', credentials: API_BASE ? 'include' : 'same-origin', ...options }); }
  catch { response = null; }
  const data = response ? await response.json().catch(() => ({})) : {};
  if (!response || (response.status === 503 && data.offline)) {
    const file = !options?.method && showcaseFile(path);
    if (file) {
      const copy = await fetch(`${SHOWCASE}${file}`).then(reply => (reply.ok ? reply.json() : null)).catch(() => null);
      if (copy) return fromShowcase({ ...copy, offline: true });
    }
    throw offlineError();
  }
  if (!response.ok) throw Object.assign(new Error(data.error || `Request failed (${response.status})`), { status: response.status });
  return rebase(data);
}

export function send(path, payload = {}) {
  return request(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }).catch(error => {
    // A visitor who tries to paint or change something is asked for the password.
    if (error.status === 401 && path !== '/api/login') window.dispatchEvent(new Event('painter-auth'));
    throw error;
  });
}

// The app is built for a base path (/ui/ by default, /nocturne/ when it lives on a portfolio site), while the
// bundled studio can also serve it at /. This is the base without its trailing slash, e.g. "/ui" or "/nocturne".
const BASE_PREFIX = String(import.meta.env.BASE_URL || '/').replace(/\/$/, '');
const onBase = pathname => BASE_PREFIX !== '' && (pathname === BASE_PREFIX || pathname.startsWith(`${BASE_PREFIX}/`));
// Pages in French live under /fr (for example /nocturne/fr/gallery); English has no prefix.
const FRENCH = /^\/fr(?=\/|$)/;
const afterBase = () => { const pathname = window.location.pathname; return onBase(pathname) ? pathname.slice(BASE_PREFIX.length) : pathname; };
export const currentLang = () => (FRENCH.test(afterBase()) ? 'fr' : 'en');
export const routePathname = () => afterBase().replace(FRENCH, '');
const pagePrefix = (lang = currentLang()) => `${onBase(window.location.pathname) ? BASE_PREFIX : ''}${lang === 'fr' ? '/fr' : ''}`;
// A link to a page of this site, in the language of the current page.
export function studioPath(path = '/') {
  return `${pagePrefix()}${path.startsWith('/') ? path : `/${path}`}`;
}
// The same page in another language (keeps the query and the #painting).
export function langPath(lang) {
  const { search, hash } = window.location;
  return `${pagePrefix(lang)}${routePathname() || '/'}${search}${hash}`;
}

export function currentRoute() {
  const path = routePathname() || '/';
  return path === '/gallery' ? 'gallery' : path.startsWith('/run/') ? 'detail' : 'studio';
}

// /files/<run>/<path> -> cached JPEG thumbnail
export function thumbUrl(url, width = 640) {
  if (!url) return url;
  if (url.includes('/showcase/img/')) return width <= 300 ? url.replace('__full.jpg', '__240.jpg') : width <= 900 ? url.replace('__full.jpg', '__720.jpg') : url;
  const path = API_BASE && url.startsWith(API_BASE) ? url.slice(API_BASE.length) : url;
  if (!path.startsWith('/files/')) return url;
  return `${API_BASE}${path.replace('/files/', '/thumb/')}?w=${width}`;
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
