/** Mismo conjunto de oro que el backend Python (ikm/eval/retrieval.json). */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';
import { BM25, recuperar, type ReleaseData } from '../../api/_lib/retrieval';

const leer = (p: string) => JSON.parse(readFileSync(resolve(process.cwd(), p), 'utf-8'));

it('la recuperación del chat público no baja de lo medido', () => {
  const [chunks, bootstrap, rels, areas] = ['chunks', 'release', 'relations', 'areas'].map((f) => leer(`public/release/${f}.json`));
  const adj = new Map<string, Set<string>>();
  for (const r of rels) for (const [a, b] of [[r.source_uid, r.target_uid], [r.target_uid, r.source_uid]]) {
    if (!adj.has(a)) adj.set(a, new Set());
    adj.get(a)!.add(b);
  }
  const data: ReleaseData = {
    releaseId: '', chunks, concepts: bootstrap.concepts, areas, adj, index: new BM25(chunks),
    relations: rels.map((r: any) => ({ ...r, text: r.explanation?.text ?? '' })),
  };
  const uid = new Map<string, string>(bootstrap.concepts.map((c: any) => [`${c.area_uid}/${c.title}`, c.uid]));
  const oro = leer('../eval/retrieval.json');
  const tipos: Record<string, number[]> = {};
  const fallos: string[] = [];
  for (const caso of oro.casos) {
    const hallados = new Set(recuperar(caso.pregunta, data).chunks.slice(0, oro.k).map((c) => c.entity_uid));
    const ok = caso.esperados.filter((e: string | string[]) => [e].flat().some((t) => hallados.has(uid.get(t)!))).length / caso.esperados.length;
    (tipos[caso.tipo] ??= []).push(ok);
    if (ok < 1) fallos.push(caso.pregunta);
  }
  const media = (t: string) => tipos[t].reduce((a, b) => a + b, 0) / tipos[t].length;
  for (const t of ['titulo', 'alias', 'relacion']) expect(media(t), fallos.join('\n')).toBe(1);
  expect(media('parafrasis')).toBeGreaterThanOrEqual(17 / 42); // línea de base que el RAG debe superar
});
