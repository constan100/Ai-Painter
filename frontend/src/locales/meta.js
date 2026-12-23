// Page titles and descriptions for search engines. Plain JavaScript so vite.config.js can read it at build time.
import en from './en.js';
import fr from './fr.js';

export const LANGS = ['en', 'fr'];
export const PAGES = { studio: '/', gallery: '/gallery' };
const dict = { en, fr };

export const pageMeta = (lang, page) => ({ title: dict[lang][`meta.${page}.title`], description: dict[lang][`meta.${page}.description`] });
