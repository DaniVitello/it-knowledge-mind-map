/** Normalización de texto compartida por el índice y la consulta. Las dos puntas
 * DEBEN usar la misma función: si no, las palabras con tilde nunca coinciden. */

export function norm(s: string): string {
  return (s || '').replace(/[\u2010-\u2015]/g, '-').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
}

export function tokenize(text: string): string[] {
  return norm(text).match(/[a-z0-9_]+/g) ?? [];
}

export function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** `phrase` aparece en `normText` como palabra o frase completa. */
export function phraseInText(normText: string, phrase: string): boolean {
  const p = norm(phrase);
  if (p.length < 2) return false;
  return new RegExp(`(^|[^a-z0-9])${escapeRe(p)}([^a-z0-9]|$)`).test(normText);
}

export const STOPWORDS = new Set(('que para como cual cuales entre sobre una uno un del los las con por sus es el la de y '
  + 'en al se su lo mas menos favor hola decime explica explicame dime sabes a o e u son ser hay me mi te tu si no qué '
  + 'sirve sirven hace hacen the of and to in is are what how').split(' '));
