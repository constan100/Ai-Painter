import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { LANGS, PAGES, pageMeta } from './src/locales/meta.js';

const escapeHtml = value => String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');

// Search engines need a real address and real tags for every language, so after the build each page
// (/, /gallery, /fr/, /fr/gallery) gets its own index.html with the right language, title, description,
// canonical link and hreflang alternates, plus a sitemap. Set VITE_SITE_URL (for example https://www.mehdihrairi.com)
// to get absolute links; without it only the language, title and description are written.
function localizedPages() {
  let config;
  return {
    name: 'nocturne-localized-pages',
    apply: 'build',
    configResolved(resolved) { config = resolved; },
    closeBundle() {
      const out = resolve(config.root, config.build.outDir);
      const template = readFileSync(resolve(out, 'index.html'), 'utf8');
      const site = String(process.env.VITE_SITE_URL || '').replace(/\/$/, '');
      const base = config.base.endsWith('/') ? config.base : `${config.base}/`;
      const route = (lang, page) => `${lang === 'fr' ? 'fr/' : ''}${page === 'gallery' ? 'gallery' : ''}`;
      const url = (lang, page) => `${site}${base}${route(lang, page)}`;
      const urls = [];
      for (const lang of LANGS) {
        for (const page of Object.keys(PAGES)) {
          const { title, description } = pageMeta(lang, page);
          const tags = [`<meta name="description" content="${escapeHtml(description)}" />`];
          if (site) {
            tags.push(`<link rel="canonical" href="${url(lang, page)}" />`);
            for (const other of LANGS) tags.push(`<link rel="alternate" hreflang="${other}" href="${url(other, page)}" />`);
            tags.push(`<link rel="alternate" hreflang="x-default" href="${url('en', page)}" />`);
            tags.push(`<meta property="og:url" content="${url(lang, page)}" />`);
            urls.push({ lang, page });
          }
          tags.push(
            '<meta property="og:type" content="website" />', '<meta property="og:site_name" content="Nocturne" />',
            `<meta property="og:title" content="${escapeHtml(title)}" />`, `<meta property="og:description" content="${escapeHtml(description)}" />`,
            `<meta property="og:locale" content="${lang === 'fr' ? 'fr_FR' : 'en_US'}" />`,
            `<meta property="og:locale:alternate" content="${lang === 'fr' ? 'en_US' : 'fr_FR'}" />`,
            '<meta name="twitter:card" content="summary" />',
          );
          // Plain text for crawlers and visitors without JavaScript; React replaces it as soon as the app starts.
          const h1 = page === 'gallery' ? title.replace(/ · Nocturne$/, '') : 'Nocturne';
          const html = template
            .replace('<html lang="en">', `<html lang="${lang}">`)
            .replace(/<title>[\s\S]*?<\/title>/, `<title>${escapeHtml(title)}</title>`)
            .replace('</head>', `    ${tags.join('\n    ')}\n  </head>`)
            .replace('<div id="root"></div>', `<div id="root"><main><h1>${escapeHtml(h1)}</h1><p>${escapeHtml(description)}</p></main></div>`);
          const file = resolve(out, route(lang, page), 'index.html');
          mkdirSync(dirname(file), { recursive: true });
          writeFileSync(file, html);
        }
      }
      if (site) {
        const entries = urls.map(({ lang, page }) => `  <url>\n    <loc>${url(lang, page)}</loc>\n${LANGS.map(other => `    <xhtml:link rel="alternate" hreflang="${other}" href="${url(other, page)}" />`).join('\n')}\n    <xhtml:link rel="alternate" hreflang="x-default" href="${url('en', page)}" />\n  </url>`);
        writeFileSync(resolve(out, 'sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${entries.join('\n')}\n</urlset>\n`);
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), localizedPages()],
  base: process.env.VITE_BASE || '/ui/',
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8765',
      '/files': 'http://127.0.0.1:8765',
      '/download': 'http://127.0.0.1:8765',
      '/assets': 'http://127.0.0.1:8765',
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
