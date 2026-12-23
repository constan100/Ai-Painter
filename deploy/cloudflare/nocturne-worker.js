// Cloudflare Worker for https://www.mehdihrairi.com/nocturne
//
//  - The website itself (pages, scripts, images) and the exported example paintings are served from Cloudflare
//    (Worker static assets, the ./site folder), so they load even when your PC is off.
//  - API calls and full-size images go through the tunnel to the studio on your PC. Visitors can only read the
//    favourite paintings there; painting needs the password, and needs the PC to be on.
//
// Routes: www.mehdihrairi.com/nocturne*  and  mehdihrairi.com/nocturne*   (see wrangler.toml)

const PREFIX = '/nocturne';
const ORIGIN = 'https://nocturne-origin.mehdihrairi.com';
const OFFLINE_STATUSES = [502, 503, 504, 521, 522, 523, 524, 530];

// "/nocturne/api/x" -> "/api/x" when the request belongs to the studio on the PC, otherwise null (a site file).
export function studioPath(pathname) {
  const path = pathname.slice(PREFIX.length) || '/';
  return /^\/(api|files|thumb|download)(\/|$)/.test(path) ? path : null;
}

// The pages of the site and the file that holds each one. Every page and language has its own HTML file so search engines
// find the right language, title and tags without running JavaScript; paintings (/run/...) share the app's page.
// Returns null for anything else (scripts, images, the sitemap...), which is served as the file it names.
export function pageFile(pathname) {
  const path = (pathname.slice(PREFIX.length) || '/').replace(/\/+$/, '') || '/';
  const french = path === '/fr' || path.startsWith('/fr/');
  const rest = french ? path.slice(3) || '/' : path;
  if (rest === '/') return french ? '/fr/index.html' : '/index.html';
  if (rest === '/gallery') return french ? '/fr/gallery/index.html' : '/gallery/index.html';
  if (french && rest.startsWith('/run/')) return '/fr/index.html';
  return null;
}

const json = (body, status) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' } });

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === PREFIX) return Response.redirect(`${url.origin}${PREFIX}/`, 301);
    if (url.pathname === `${PREFIX}/fr`) return Response.redirect(`${url.origin}${PREFIX}/fr/`, 301);

    const path = studioPath(url.pathname);
    if (path === null) {
      // A site file or an app page: served by Cloudflare. Unknown paths fall back to the app (single page app).
      const asset = new URL(pageFile(url.pathname) || url.pathname.slice(PREFIX.length) || '/', url.origin);
      return env.ASSETS.fetch(new Request(asset, request));
    }

    const origin = (env && env.ORIGIN) || ORIGIN;
    const headers = new Headers(request.headers);
    headers.delete('host');
    // API bodies are small, so read them whole instead of streaming them on.
    const body = ['GET', 'HEAD'].includes(request.method) ? undefined : await request.arrayBuffer();
    let response;
    try {
      response = await fetch(new URL(path + url.search, origin), { method: request.method, headers, redirect: 'manual', body });
    } catch {
      return path.startsWith('/api/') ? json({ offline: true, error: 'The studio is offline.' }, 503) : new Response('The studio is offline.', { status: 503 });
    }
    if (OFFLINE_STATUSES.includes(response.status)) {
      return path.startsWith('/api/') ? json({ offline: true, error: 'The studio is offline.' }, 503) : new Response('The studio is offline.', { status: 503 });
    }
    const out = new Response(response.body, response);
    // Keep the studio's login cookie to the /nocturne part of the portfolio site.
    const cookies = response.headers.getSetCookie ? response.headers.getSetCookie() : [];
    if (cookies.length) {
      out.headers.delete('Set-Cookie');
      for (const cookie of cookies) out.headers.append('Set-Cookie', cookie.replace(/;\s*Path=\/(?=;|$)/i, `; Path=${PREFIX}`));
    }
    return out;
  },
};
