/** Chat retrieval over the static release: entity linking, BM25 and graph
 * expansion. Pure and without network: it receives the data already loaded. */
import { GLOSSARY } from './glossary.js';
import { escapeRe, norm, phraseInText, STOPWORDS, tokenize } from './text.js';

export interface Chunk {
  chunk_id: string;
  entity_uid: string;
  section: string;
  text: string;
  source_class?: string;
}
export interface ConceptEntry { uid: string; title: string; slug: string; area_uid: string | null; aliases: string[] }
export interface AreaEntry { uid: string; name: string }
export interface RelationEntry { source_uid: string; target_uid: string; type: string; text: string }

export interface ReleaseData {
  releaseId: string;
  chunks: Chunk[];
  concepts: ConceptEntry[];
  areas: AreaEntry[];
  relations: RelationEntry[];
  adj: Map<string, Set<string>>;
  index: BM25;
}

export interface Retrieved {
  entities: string[];
  chunks: Chunk[];
  relations: RelationEntry[];
}

const GLOSSARY_RE = GLOSSARY.map(([es, en]) => {
  // Accepts singular and plural of the registered term ("proceso" / "procesos").
  const stem = norm(es).replace(/(?<=[^aeiou])es$|s$/, '');
  return [new RegExp(`(^|[^a-z0-9])${escapeRe(stem)}(es|s)?([^a-z0-9]|$)`), en] as const;
});

/** Normalized question + English equivalents of the terms it contains. */
export function expandQuery(question: string): string {
  const p = norm(question);
  const extra = GLOSSARY_RE.filter(([re]) => re.test(p)).map(([, en]) => en);
  return [p, ...new Set(extra)].join(' ');
}

export class BM25 {
  private postings = new Map<string, Array<[number, number]>>();
  private lens: number[] = [];
  private avg = 1;

  constructor(private chunks: Chunk[]) {
    chunks.forEach((ch, i) => {
      const tf = new Map<string, number>();
      const toks = tokenize(ch.text);
      for (const t of toks) tf.set(t, (tf.get(t) ?? 0) + 1);
      for (const [t, n] of tf) {
        const list = this.postings.get(t);
        if (list) list.push([i, n]); else this.postings.set(t, [[i, n]]);
      }
      this.lens.push(toks.length);
    });
    this.avg = this.lens.reduce((a, b) => a + b, 0) / (this.lens.length || 1) || 1;
  }

  search(query: string, topK = 10): Chunk[] {
    const k1 = 1.5;
    const b = 0.75;
    const n = this.chunks.length;
    const scores = new Map<number, number>();
    for (const t of new Set(tokenize(query).filter((w) => !STOPWORDS.has(w)))) {
      const list = this.postings.get(t);
      if (!list) continue;
      const idf = Math.log((n - list.length + 0.5) / (list.length + 0.5) + 1);
      for (const [i, tf] of list) {
        const den = tf + k1 * (1 - b + (b * this.lens[i]) / this.avg);
        scores.set(i, (scores.get(i) ?? 0) + (idf * tf * (k1 + 1)) / den);
      }
    }
    return [...scores].sort((x, y) => y[1] - x[1] || x[0] - y[0]).slice(0, topK).map(([i]) => this.chunks[i]);
  }
}

interface EntityHit { uid: string; level: number; length: number }

/** Named concepts: what the person wrote wins over what was translated, and the
 * most specific title goes first ("Testing Backend" before "Testing"). */
export function linkEntities(question: string, concepts: ConceptEntry[]): string[] {
  return entityHits(question, concepts).map((h) => h.uid);
}

function entityHits(question: string, concepts: ConceptEntry[]): EntityHit[] {
  const original = norm(question);
  const expanded = expandQuery(question);
  const words = new Set(tokenize(expanded));
  const hits: EntityHit[] = [];
  for (const c of concepts) {
    const names = [c.title, ...c.aliases].map(norm).filter((t) => t.length >= 2);
    const longest = (xs: string[]) => Math.max(0, ...xs.map((x) => x.length));
    const direct = longest(names.filter((t) => phraseInText(original, t)));
    const translated = longest(names.filter((t) => phraseInText(expanded, t)));
    const scattered = longest(names.filter((t) => {
      const ws = tokenize(t).filter((w) => w.length >= 3 && !STOPWORDS.has(w));
      return ws.length >= 2 && ws.every((w) => words.has(w));
    }));
    if (direct) hits.push({ uid: c.uid, level: 0, length: direct });
    else if (translated) hits.push({ uid: c.uid, level: 1, length: translated });
    else if (scattered) hits.push({ uid: c.uid, level: 2, length: scattered });
  }
  return hits.sort((a, b) => a.level - b.level || b.length - a.length);
}

export function linkAreas(question: string, areas: AreaEntry[]): string[] {
  const p = expandQuery(question);
  return areas.filter((a) => phraseInText(p, a.name) || phraseInText(p, a.uid.replace(/-/g, ' '))).map((a) => a.uid);
}

export function shortestPath(adj: Map<string, Set<string>>, from: string, to: string): string[] {
  if (from === to || !adj.has(from) || !adj.has(to)) return [];
  const prev = new Map<string, string>([[from, '']]);
  const queue = [from];
  for (let i = 0; i < queue.length; i++) {
    for (const nb of adj.get(queue[i])!) {
      if (prev.has(nb)) continue;
      prev.set(nb, queue[i]);
      if (nb === to) {
        const path = [to];
        while (prev.get(path[0])) path.unshift(prev.get(path[0])!);
        return path;
      }
      queue.push(nb);
    }
  }
  return [];
}

const KEY_SECTIONS = ['objetivo', 'ideas_clave', 'como_funciona', 'estado_actual'];
/** Ten named concepts, plus some titles that exist in two areas (HTTP, SQL). */
const MAX_ENTITIES = 12;
/** Beyond these, only concepts written literally count: loose words bring noise. */
const MAX_LOOSE_ENTITIES = 4;
const MAX_RELATIONS = 12;
const MAX_PATH = 5;

/** Joins the named concepts with the shortest paths, closest pairs first. A path that
 * would only repeat a union already made is skipped. */
function joinPaths(adj: Map<string, Set<string>>, entities: string[]): string[][] {
  const group = new Map(entities.map((uid) => [uid, uid]));
  const options = entities.flatMap((from, i) => entities.slice(i + 1).map((to) => shortestPath(adj, from, to)))
    .filter((p) => p.length && p.length <= MAX_PATH).sort((a, b) => a.length - b.length);
  return options.filter((path) => {
    const [a, b] = [group.get(path[0])!, group.get(path[path.length - 1])!];
    if (a === b) return false;
    for (const [uid, g] of group) if (g === b) group.set(uid, a);
    return true;
  });
}

/** Context for answering: named concept pages, their explained relations, the concepts
 * closest in meaning (`similar`, already ordered) and BM25. */
export function retrieve(question: string, data: ReleaseData, similar: string[] = []): Retrieved {
  const entities = entityHits(question, data.concepts)
    .filter((h, i) => i < MAX_LOOSE_ENTITIES || h.level === 0).slice(0, MAX_ENTITIES).map((h) => h.uid);
  const areas = linkAreas(question, data.areas);
  const byUid = new Map(data.concepts.map((c) => [c.uid, c]));
  const paths = joinPaths(data.adj, entities);

  const areaOf = (uid: string) => byUid.get(uid)?.area_uid ?? '';
  const pairs = new Set(paths.flatMap((path) => path.slice(1).map((u, i) => [path[i], u].sort().join('|'))));
  const pairOf = (r: RelationEntry) => [r.source_uid, r.target_uid].sort().join('|');
  const relevance = (r: RelationEntry): number => {
    if (pairs.has(pairOf(r))) return 3;
    if (areas.length >= 2) {
      const [x, y] = [areaOf(r.source_uid), areaOf(r.target_uid)];
      if (x !== y && areas.includes(x) && areas.includes(y)) return 2;
    }
    return entities.includes(r.source_uid) || entities.includes(r.target_uid) ? 1 : 0;
  };
  const relations = data.relations
    .map((r) => ({ r, s: relevance(r) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || Number(b.r.type !== 'untyped') - Number(a.r.type !== 'untyped'))
    // One relation for each step that joins the named concepts, so that all of them fit.
    .filter((x, i, all) => x.s < 3 || all.findIndex((y) => pairOf(y.r) === pairOf(x.r)) === i)
    .slice(0, Math.max(MAX_RELATIONS, pairs.size))
    .map((x) => x.r);

  const chunks: Chunk[] = [];
  const seen = new Set<string>();
  const addChunks = (list: Chunk[]) => {
    for (const ch of list) if (!seen.has(ch.chunk_id)) { seen.add(ch.chunk_id); chunks.push(ch); }
  };
  const pageSections = (uid: string, sections: string[]) => sections.flatMap((s) =>
    data.chunks.filter((c) => c.entity_uid === uid && c.section === s).slice(0, 1));

  // With a single entity the whole page is sent; with several, the essentials of each one.
  const sections = entities.length > MAX_LOOSE_ENTITIES ? KEY_SECTIONS.slice(0, 1)
    : entities.length > 1 ? KEY_SECTIONS.slice(0, 2) : KEY_SECTIONS;
  for (const uid of entities) addChunks(pageSections(uid, sections));
  for (const uid of paths.flatMap((path) => path.slice(1, -1))) addChunks(pageSections(uid, ['objetivo']));
  if (areas.length === 1 && !entities.length) {
    for (const c of data.concepts.filter((x) => x.area_uid === areas[0]).slice(0, 8)) addChunks(pageSections(c.uid, ['objetivo']));
  }
  // One passage of each similar concept, and a second one of the closest two.
  for (const uid of similar) addChunks(pageSections(uid, ['objetivo']));
  for (const uid of similar.slice(0, 2)) addChunks(pageSections(uid, ['ideas_clave']));
  // Titles add the English terms that the person did not type.
  const titles = entities.map((u) => byUid.get(u)?.title ?? '');
  addChunks(data.index.search([expandQuery(question), ...titles].join(' '), 10));
  return { entities, chunks, relations };
}
