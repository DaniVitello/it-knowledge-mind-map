/** Rutas de aprendizaje sobre las relaciones `prerequisite` del release
 * (origen -> destino = "origen es prerrequisito de destino"). Puro y determinista. */
import type { ConceptSections } from '@contracts/index';
import { tokenize } from './search';
import type { GraphData } from './types';

export interface Prereqs {
  /** uid -> lo que conviene saber antes. */
  before: Map<string, string[]>;
  /** uid -> lo que habilita. */
  after: Map<string, string[]>;
}

/** `rank` es el orden del temario (área y número del vault). Las fichas a veces
 * se citan en círculo ("ARP pide IPv4", "IPv4 pide MAC"...): dentro de un ciclo
 * queda solo lo que respeta ese orden, así el resultado nunca tiene ciclos. */
export function buildPrereqs(graph: GraphData, rank: Map<string, number> = new Map()): Prereqs {
  const uids = graph.nodes.map((n) => n.uid);
  const order = new Map([...uids].sort((a, b) => (rank.get(a) ?? 0) - (rank.get(b) ?? 0) || a.localeCompare(b)).map((u, i) => [u, i]));
  const edges = graph.edges.filter((e) => e.type === 'prerequisite' && order.has(e.source) && order.has(e.target));
  const next = new Map<string, string[]>(uids.map((u) => [u, []]));
  for (const e of edges) next.get(e.source)!.push(e.target);
  const reach = new Map(uids.map((u) => {
    const seen = new Set<string>();
    const stack = [u];
    while (stack.length) for (const v of next.get(stack.pop()!)!) if (!seen.has(v)) { seen.add(v); stack.push(v); }
    return [u, seen];
  }));

  const before = new Map<string, string[]>(uids.map((u) => [u, []]));
  const after = new Map<string, string[]>(uids.map((u) => [u, []]));
  for (const e of edges) {
    const inCycle = reach.get(e.target)!.has(e.source);
    if (inCycle && order.get(e.source)! >= order.get(e.target)!) continue;
    before.get(e.target)!.push(e.source);
    after.get(e.source)!.push(e.target);
  }
  for (const list of [...before.values(), ...after.values()]) list.sort((a, b) => order.get(a)! - order.get(b)!);
  return { before, after };
}

/** Lo previo a `target`, cada prerrequisito antes de lo que habilita, y `target`
 * al final. `depth` limita a cuántos niveles de distancia se mira. */
export function learningPath(p: Prereqs, target: string, depth = Infinity): string[] {
  if (!p.before.has(target)) return [];
  const near = new Set([target]);
  let level = [target];
  for (let d = 0; d < depth && level.length; d++) {
    level = level.flatMap((u) => p.before.get(u)!).filter((u) => !near.has(u) && near.add(u));
  }
  const seen = new Set<string>();
  const order: string[] = [];
  const visit = (uid: string) => {
    if (seen.has(uid) || !near.has(uid)) return;
    seen.add(uid);
    for (const prev of p.before.get(uid) ?? []) visit(prev);
    order.push(uid);
  };
  visit(target);
  return order;
}

/** Conceptos que ya se pueden encarar: todos sus prerrequisitos están sabidos.
 * Primero lo que continúa lo aprendido; después, lo que más habilita. */
export function nextSteps(p: Prereqs, known: Set<string>, limit = 6): string[] {
  const unlocks = (uid: string) => (p.after.get(uid) ?? []).filter((u) => !known.has(u)).length;
  return [...p.before.keys()]
    .filter((uid) => !known.has(uid) && p.before.get(uid)!.every((u) => known.has(u)))
    .map((uid) => ({ uid, continues: p.before.get(uid)!.length > 0 ? 1 : 0, unlocks: unlocks(uid) }))
    .sort((a, b) => b.continues - a.continues || b.unlocks - a.unlocks || a.uid.localeCompare(b.uid))
    .slice(0, limit)
    .map((x) => x.uid);
}

/** Preguntas de `preguntas_repaso`: lista numerada; una línea sin número continúa la anterior. */
export function parseQuestions(text: string): string[] {
  const out: string[] = [];
  for (const raw of (text || '').split(/\r?\n/)) {
    const line = raw.trim();
    const start = line.match(/^(?:\d+[.)]|[-*])\s+(.*)$/);
    if (start) out.push(start[1].trim());
    else if (line && out.length) out[out.length - 1] += ` ${line}`;
  }
  return out.filter(Boolean);
}

/** Niveles que muestra una ruta por defecto: lo que hace falta de verdad para el
 * objetivo, sin remontarse a los fundamentos de toda la carrera. */
export const ESSENTIAL_DEPTH = 2;

const VACIAS = new Set(('que qué como cual cuales cuando donde quien para por con sin una uno unos unas los las del '
  + 'entre sobre este esta esto ese esa son ser hay mas menos sus the and of').split(' '));
const SIN_RESPUESTA = new Set(['preguntas_repaso', 'conexiones', 'ruta_estudio']);

/** Pasaje de la ficha con más palabras de la pregunta. Es una pista, no una
 * respuesta verificada: la ficha no trae respuestas. */
export function nearestPassage(question: string, sections: ConceptSections): { section: string; text: string } | null {
  const words = [...new Set(tokenize(question))].filter((w) => w.length > 2 && !VACIAS.has(w));
  let best: { section: string; text: string; score: number } | null = null;
  for (const [section, body] of Object.entries(sections)) {
    if (!body || SIN_RESPUESTA.has(section)) continue;
    for (const text of body.split(/\r?\n\s*\r?\n/).map((t: string) => t.trim()).filter(Boolean)) {
      const present = new Set(tokenize(text));
      const score = words.filter((w) => present.has(w)).length;
      if (score > 0 && (!best || score > best.score || (score === best.score && text.length < best.text.length))) {
        best = { section, text, score };
      }
    }
  }
  return best && { section: best.section, text: best.text };
}
