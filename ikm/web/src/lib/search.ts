/** Búsqueda cliente sobre el release: índice invertido liviano con scoring
 * título > cuerpo, tolerante a tildes. Determinista y testeable sin DOM.
 */
import type { ClientIndex, ConceptIndexEntry, ReleaseBootstrap } from './types';

export interface SearchDoc {
  uid: string;
  title: string;
  slug: string;
  areaUid: string | null;
  numero: number | null;
  marksCount: number;
  titleNorm: string;
  aliases: { text: string; norm: string }[];
  bodyNorm: string;
  /** section -> texto normalizado (para snippet contextual). */
  sections: Map<string, string>;
}

export interface SearchIndex {
  docs: SearchDoc[];
  byUid: Map<string, SearchDoc>;
  /** Areas del bootstrap con nombre normalizado (para intención de área, D9). */
  areas: { uid: string; nameNorm: string }[];
}

export interface SearchResult {
  uid: string;
  title: string;
  slug: string;
  areaUid: string | null;
  score: number;
  snippet: string;
  section: string | null;
}

export function normalizeText(s: string): string {
  return (s || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function tokenize(q: string): string[] {
  return normalizeText(q).split(/[^a-z0-9]+/).filter((t) => t.length > 1);
}

const HEADER_RE = /^Concepto:.*?\|.*?Seccion:.*?\n/;

export function buildSearchIndex(bootstrap: ReleaseBootstrap, clientIndex: ClientIndex | null): SearchIndex {
  const sectionsByUid = new Map<string, Map<string, string>>();
  if (clientIndex) {
    for (const ch of clientIndex.chunks) {
      let map = sectionsByUid.get(ch.entity_uid);
      if (!map) {
        map = new Map();
        sectionsByUid.set(ch.entity_uid, map);
      }
      const body = ch.text.replace(HEADER_RE, '');
      map.set(ch.section, (map.get(ch.section) ?? '') + ' ' + normalizeText(body));
    }
  }
  const docs: SearchDoc[] = bootstrap.concepts.map((c: ConceptIndexEntry) => {
    const sections = sectionsByUid.get(c.uid) ?? new Map<string, string>();
    let bodyNorm = '';
    for (const text of sections.values()) bodyNorm += ' ' + text;
    return {
      uid: c.uid,
      title: c.title,
      slug: c.slug,
      areaUid: c.area_uid,
      numero: c.numero,
      marksCount: c.marks_count,
      titleNorm: normalizeText(c.title),
      aliases: (c.aliases ?? []).map((text) => ({ text, norm: normalizeText(text) })),
      bodyNorm: bodyNorm.trim(),
      sections,
    };
  });
  const areas = (bootstrap.areas ?? []).map((a) => ({ uid: a.uid, nameNorm: normalizeText(a.name) }));
  return { docs, byUid: new Map(docs.map((d) => [d.uid, d])), areas };
}

/** ¿El término aparece como palabra completa (no dentro de una palabra más larga)? */
export function containsWord(textNorm: string, term: string): boolean {
  if (!term) return false;
  return new RegExp(`(^|[^a-z0-9])${term}([^a-z0-9]|$)`).test(textNorm);
}

/** Filtro de listados: título o alias contienen lo escrito. */
export function matchesConcept(c: Pick<ConceptIndexEntry, 'title' | 'aliases'>, query: string): boolean {
  const q = normalizeText(query);
  return [c.title, ...(c.aliases ?? [])].some((t) => normalizeText(t).includes(q));
}

function areaTokens(uid: string, nameNorm: string): string[] {
  return [...tokenize(nameNorm), ...tokenize(uid.replace(/-/g, ' '))];
}

/** Intención de área (D9): todas las palabras de la query nombran al área
 * (por nombre o por uid). Devuelve el uid del área o null. */
export function areaIntentUid(index: SearchIndex, query: string): string | null {
  const terms = tokenize(query);
  if (terms.length === 0) return null;
  for (const area of index.areas) {
    const tokens = new Set(areaTokens(area.uid, area.nameNorm));
    if (terms.every((t) => tokens.has(t))) return area.uid;
  }
  return null;
}

/** Índice cacheado por identidad de bootstrap+clientIndex (una sola
 * construcción por release, no en cada apertura de la paleta, §6.2). */
let cacheBootstrap: ReleaseBootstrap | null = null;
let cacheClientIndex: ClientIndex | null = null;
let cacheIndex: SearchIndex | null = null;

export function getSearchIndex(bootstrap: ReleaseBootstrap, clientIndex: ClientIndex | null): SearchIndex {
  if (cacheIndex && cacheBootstrap === bootstrap && cacheClientIndex === clientIndex) {
    return cacheIndex;
  }
  cacheIndex = buildSearchIndex(bootstrap, clientIndex);
  cacheBootstrap = bootstrap;
  cacheClientIndex = clientIndex;
  return cacheIndex;
}

function snippetAround(text: string, term: string, radius = 70): string {
  const i = text.indexOf(term);
  if (i < 0) return text.slice(0, radius * 2).trim();
  const start = Math.max(0, i - radius);
  const end = Math.min(text.length, i + term.length + radius);
  return (start > 0 ? '…' : '') + text.slice(start, end).trim() + (end < text.length ? '…' : '');
}

export interface SearchOptions {
  area?: string | null;
  limit?: number;
}

export function search(index: SearchIndex, query: string, opts: SearchOptions = {}): SearchResult[] {
  const terms = tokenize(query);
  if (terms.length === 0) return [];
  const limit = opts.limit ?? 20;
  const intentArea = areaIntentUid(index, query);
  const queryNorm = normalizeText(query);
  const results: SearchResult[] = [];

  for (const doc of index.docs) {
    if (opts.area && doc.areaUid !== opts.area) continue;
    let score = 0;
    let matchedAll = true;
    let bestSection: string | null = null;
    let bestTerm = terms[0];
    const alias = doc.aliases.find((a) => a.norm === queryNorm)
      ?? doc.aliases.find((a) => terms.every((t) => containsWord(a.norm, t)));

    for (const term of terms) {
      let termScore = 0;
      // Word-boundary (D9): el término debe ser palabra completa, nunca un
      // fragmento dentro de una palabra más larga ("go" ≠ "gano"/"golang").
      if (doc.titleNorm === term) termScore += 40;
      else if (containsWord(doc.titleNorm, term)) {
        const firstWord = doc.titleNorm.split(/[^a-z0-9]+/).filter(Boolean)[0];
        termScore += firstWord === term ? 22 : 14;
      }

      if (doc.aliases.some((a) => containsWord(a.norm, term))) termScore += 10;

      if (containsWord(doc.bodyNorm, term)) {
        termScore += 4;
        for (const [section, text] of doc.sections) {
          if (containsWord(text, term)) {
            termScore += 1;
            if (!bestSection) {
              bestSection = section;
              bestTerm = term;
            }
          }
        }
      }
      if (termScore === 0) matchedAll = false;
      score += termScore;
    }

    // Todas las palabras deben aparecer en algún lado (AND suave).
    if (!matchedAll || score === 0) continue;
    if (terms.length > 1 && containsWord(doc.titleNorm, queryNorm)) score += 12;
    // Nombrarlo por su alias exacto vale casi como escribir el título.
    if (alias) score += alias.norm === queryNorm ? 30 : 8;
    // Intención de área: los conceptos de esa área suben primero (D9).
    if (intentArea && doc.areaUid === intentArea) score += 30;

    const porAlias = alias && !terms.some((t) => containsWord(doc.titleNorm, t));
    const snippet = porAlias ? `También: ${alias.text}` : bestSection
      ? snippetAround(doc.sections.get(bestSection) ?? '', bestTerm)
      : doc.title;
    results.push({
      uid: doc.uid, title: doc.title, slug: doc.slug, areaUid: doc.areaUid,
      score, snippet, section: bestSection,
    });
  }

  results.sort((a, b) => b.score - a.score || a.title.localeCompare(b.title));
  return results.slice(0, limit);
}