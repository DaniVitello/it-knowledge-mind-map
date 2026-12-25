/** Recuperación del chat sobre el release estático: enlace de entidades, BM25 y
 * expansión por grafo. Puro y sin red: recibe los datos ya cargados. */
import { GLOSARIO } from './glossary.js';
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

const GLOSARIO_RE = GLOSARIO.map(([es, en]) => {
  // Acepta singular y plural del término registrado ("proceso" / "procesos").
  const raiz = norm(es).replace(/(?<=[^aeiou])es$|s$/, '');
  return [new RegExp(`(^|[^a-z0-9])${escapeRe(raiz)}(es|s)?([^a-z0-9]|$)`), en] as const;
});

/** Pregunta normalizada + equivalentes en inglés de los términos que contiene. */
export function ampliarConsulta(pregunta: string): string {
  const p = norm(pregunta);
  const extra = GLOSARIO_RE.filter(([re]) => re.test(p)).map(([, en]) => en);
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

/** Conceptos nombrados: lo escrito por la persona manda sobre lo traducido, y el
 * título más específico va primero ("Testing Backend" antes que "Testing"). */
export function enlazarEntidades(pregunta: string, conceptos: ConceptEntry[]): string[] {
  const original = norm(pregunta);
  const ampliada = ampliarConsulta(pregunta);
  const palabras = new Set(tokenize(ampliada));
  const hits: Array<{ uid: string; nivel: number; largo: number }> = [];
  for (const c of conceptos) {
    const nombres = [c.title, ...c.aliases].map(norm).filter((t) => t.length >= 2);
    const largo = (xs: string[]) => Math.max(0, ...xs.map((x) => x.length));
    const directos = largo(nombres.filter((t) => phraseInText(original, t)));
    const traducidos = largo(nombres.filter((t) => phraseInText(ampliada, t)));
    const sueltos = largo(nombres.filter((t) => {
      const ws = tokenize(t).filter((w) => w.length >= 3 && !STOPWORDS.has(w));
      return ws.length >= 2 && ws.every((w) => palabras.has(w));
    }));
    if (directos) hits.push({ uid: c.uid, nivel: 0, largo: directos });
    else if (traducidos) hits.push({ uid: c.uid, nivel: 1, largo: traducidos });
    else if (sueltos) hits.push({ uid: c.uid, nivel: 2, largo: sueltos });
  }
  return hits.sort((a, b) => a.nivel - b.nivel || b.largo - a.largo).map((h) => h.uid);
}

export function enlazarAreas(pregunta: string, areas: AreaEntry[]): string[] {
  const p = ampliarConsulta(pregunta);
  return areas.filter((a) => phraseInText(p, a.name) || phraseInText(p, a.uid.replace(/-/g, ' '))).map((a) => a.uid);
}

export function caminoMasCorto(adj: Map<string, Set<string>>, from: string, to: string): string[] {
  if (from === to || !adj.has(from) || !adj.has(to)) return [];
  const prev = new Map<string, string>([[from, '']]);
  const cola = [from];
  for (let i = 0; i < cola.length; i++) {
    for (const nb of adj.get(cola[i])!) {
      if (prev.has(nb)) continue;
      prev.set(nb, cola[i]);
      if (nb === to) {
        const path = [to];
        while (prev.get(path[0])) path.unshift(prev.get(path[0])!);
        return path;
      }
      cola.push(nb);
    }
  }
  return [];
}

const SECCIONES_CLAVE = ['objetivo', 'ideas_clave', 'como_funciona', 'estado_actual'];
const MAX_ENTIDADES = 4;
const MAX_RELACIONES = 12;

/** Contexto para responder: fichas nombradas, sus relaciones explicadas y BM25. */
export function recuperar(pregunta: string, data: ReleaseData): Retrieved {
  const entities = enlazarEntidades(pregunta, data.concepts).slice(0, MAX_ENTIDADES);
  const areas = enlazarAreas(pregunta, data.areas);
  const porUid = new Map(data.concepts.map((c) => [c.uid, c]));
  const camino = entities.length >= 2 ? caminoMasCorto(data.adj, entities[0], entities[1]) : [];

  const areaDe = (uid: string) => porUid.get(uid)?.area_uid ?? '';
  const pares = new Set(camino.slice(1).map((u, i) => [camino[i], u].sort().join('|')));
  const relevancia = (r: RelationEntry): number => {
    if (pares.has([r.source_uid, r.target_uid].sort().join('|'))) return 3;
    if (areas.length >= 2) {
      const [x, y] = [areaDe(r.source_uid), areaDe(r.target_uid)];
      if (x !== y && areas.includes(x) && areas.includes(y)) return 2;
    }
    return entities.includes(r.source_uid) || entities.includes(r.target_uid) ? 1 : 0;
  };
  const relations = data.relations
    .map((r) => ({ r, s: relevancia(r) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || Number(b.r.type !== 'untyped') - Number(a.r.type !== 'untyped'))
    .slice(0, MAX_RELACIONES)
    .map((x) => x.r);

  const chunks: Chunk[] = [];
  const vistos = new Set<string>();
  const sumar = (list: Chunk[]) => {
    for (const ch of list) if (!vistos.has(ch.chunk_id)) { vistos.add(ch.chunk_id); chunks.push(ch); }
  };
  const ficha = (uid: string, secciones: string[]) => secciones.flatMap((s) =>
    data.chunks.filter((c) => c.entity_uid === uid && c.section === s).slice(0, 1));

  // Con una sola entidad se manda la ficha entera; con varias, lo esencial de cada una.
  const secciones = entities.length > 1 ? SECCIONES_CLAVE.slice(0, 2) : SECCIONES_CLAVE;
  for (const uid of entities) sumar(ficha(uid, secciones));
  for (const uid of camino.slice(1, -1)) sumar(ficha(uid, ['objetivo']));
  if (areas.length === 1 && !entities.length) {
    for (const c of data.concepts.filter((x) => x.area_uid === areas[0]).slice(0, 8)) sumar(ficha(c.uid, ['objetivo']));
  }
  // Los títulos suman los términos en inglés que la persona no escribió.
  const titulos = entities.map((u) => porUid.get(u)?.title ?? '');
  sumar(data.index.search([ampliarConsulta(pregunta), ...titulos].join(' '), 10));
  return { entities, chunks, relations };
}
