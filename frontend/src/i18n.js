import { currentLang } from './api';
import en from './locales/en';
import fr from './locales/fr';
import { SOURCE_LABELS, STYLE_LABELS } from './locales/styles';

// The language comes from the address (/fr/...), and switching language is a normal link, so it is fixed while the page lives.
export const lang = currentLang();
const dict = { en, fr };
const plural = new Intl.PluralRules(lang);

export function t(key, vars = {}) {
  let entry = dict[lang][key] ?? en[key] ?? key;
  if (entry && typeof entry === 'object') entry = entry[plural.select(Number(vars.n))] ?? entry.other;
  return String(entry).replace(/\{(\w+)\}/g, (match, name) => (vars[name] ?? match));
}

// "photorealistic cinematic" -> "Photoréaliste cinématographique" in French; English keeps the server's name.
export const styleLabel = style => STYLE_LABELS[lang]?.[String(style).trim().toLowerCase()] || String(style);
export const sourceLabel = (id, fallback) => SOURCE_LABELS[lang]?.[id] || fallback;

if (typeof document !== 'undefined') document.documentElement.lang = lang;

// "concept_2" -> "Painting 2" (the ids stay as they are on the server).
export const paintingLabel = id => { const m = /^concept_(\d+)$/.exec(id || ''); return m ? t('painting.n', { n: m[1] }) : id; };

// Run and painting statuses come from the server in English ("completed", "partial_failure"...).
export const statusLabel = value => {
  const key = String(value || 'ready').toLowerCase();
  const translated = dict[lang][`status.${key}`];
  return translated || key.replaceAll('_', ' ');
};
