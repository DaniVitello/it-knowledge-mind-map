/** Chat↔graph bridge (spec §8.7): links entities in the visitor's message against the
 * release (concepts by title or alias, areas by name) and derives a graph action.
 * It works even if the backend is a stub: the intent is resolved on the client
 * against documented data, never made up.
 */
import type { ConceptIndexEntry, AreaInfo } from '../lib/types';
import { normalizeText } from '../lib/search';

export interface LinkedEntities {
  concepts: ConceptIndexEntry[];
  areas: AreaInfo[];
}

export type GraphAction =
  | { kind: 'path'; from: string; to: string; label: string }
  | { kind: 'areas'; areas: string[]; label: string }
  | { kind: 'neighborhood'; uid: string; label: string }
  | { kind: 'area'; area: string; label: string };

function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** Whole-phrase match with word boundaries (tolerant to accents/spaces). */
function phraseInText(normText: string, phrase: string): boolean {
  const p = normalizeText(phrase);
  if (p.length < 2) return false;
  const re = new RegExp(`(^|[^a-z0-9])${escapeRe(p).replace(/\s+/g, '\\s+')}([^a-z0-9]|$)`, 'i');
  return re.test(normText);
}

export function linkEntities(text: string, concepts: ConceptIndexEntry[], areas: AreaInfo[]): LinkedEntities {
  const norm = normalizeText(text);
  const matchedAreas = areas.filter((a) => phraseInText(norm, a.name) || phraseInText(norm, a.uid.replace(/-/g, ' ')));
  // Length of the name it was mentioned with: the most specific goes first.
  const named = (c: ConceptIndexEntry) => Math.max(0, ...[c.title, ...(c.aliases ?? [])]
    .filter((n) => phraseInText(norm, n)).map((n) => n.length));
  const matchedConcepts = concepts
    .map((c) => ({ c, length: named(c) }))
    .filter((x) => x.length > 0)
    .sort((a, b) => b.length - a.length)
    .map((x) => x.c);
  // dedupe by uid
  const seen = new Set<string>();
  const conceptsUnique = matchedConcepts.filter((c) => (seen.has(c.uid) ? false : (seen.add(c.uid), true)));
  return { concepts: conceptsUnique, areas: matchedAreas };
}

const RELATIONAL = /relaci|conexi|conecta|v[ií]ncul|entre|compara|diferencia|\by\b|\band\b|->|↔/i;

/** Derives the graph action from the linked entities and the intent. */
export function deriveAction(_text: string, ent: LinkedEntities): GraphAction | null {
  const { concepts, areas } = ent;
  if (areas.length >= 2) {
    const [a, b] = areas;
    return { kind: 'areas', areas: [a.uid, b.uid], label: `${a.name} ↔ ${b.name}` };
  }
  if (concepts.length >= 2) {
    const [a, b] = concepts;
    return { kind: 'path', from: a.uid, to: b.uid, label: `${a.title} → ${b.title}` };
  }
  if (concepts.length === 1) {
    return { kind: 'neighborhood', uid: concepts[0].uid, label: `Vecindad de ${concepts[0].title}` };
  }
  if (areas.length === 1) {
    return { kind: 'area', area: areas[0].uid, label: areas[0].name };
  }
  return null;
}

export function actionToUrl(a: GraphAction): string {
  switch (a.kind) {
    case 'path': return `/graph?from=${a.from}&to=${a.to}`;
    case 'areas': return `/graph?areas=${a.areas.join(',')}`;
    case 'neighborhood': return `/graph/view/${a.uid}`;
    case 'area': return `/graph?area=${a.area}`;
  }
}

/** Readable intent phrase for the UI (what is about to be activated). */
export function actionVerb(a: GraphAction): string {
  switch (a.kind) {
    case 'path': return 'Ver el camino entre';
    case 'areas': return 'Resaltar las relaciones entre';
    case 'neighborhood': return 'Explorar la vecindad de';
    case 'area': return 'Resaltar el área';
  }
}

export { RELATIONAL };
