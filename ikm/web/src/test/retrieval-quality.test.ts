/** Same golden set as the Python backend (ikm/eval/retrieval.json). */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';
import { BM25, retrieve, type ReleaseData } from '../../api/_lib/retrieval';

const readJson = (p: string) => JSON.parse(readFileSync(resolve(process.cwd(), p), 'utf-8'));

it('the retrieval of the public chat does not drop below what was measured', () => {
  const [chunks, bootstrap, rels, areas] = ['chunks', 'release', 'relations', 'areas'].map((f) => readJson(`public/release/${f}.json`));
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
  const goldenSet = readJson('../eval/retrieval.json');
  const recallByType: Record<string, number[]> = {};
  const failures: string[] = [];
  for (const testCase of goldenSet.casos) {
    const found = new Set(retrieve(testCase.pregunta, data).chunks.slice(0, goldenSet.k).map((c) => c.entity_uid));
    const ok = testCase.esperados.filter((e: string | string[]) => [e].flat().some((t) => found.has(uid.get(t)!))).length / testCase.esperados.length;
    (recallByType[testCase.tipo] ??= []).push(ok);
    if (ok < 1) failures.push(testCase.pregunta);
  }
  const average = (t: string) => recallByType[t].reduce((a, b) => a + b, 0) / recallByType[t].length;
  for (const t of ['titulo', 'alias', 'relacion']) expect(average(t), failures.join('\n')).toBe(1);
  expect(average('parafrasis')).toBeGreaterThanOrEqual(17 / 42); // baseline that RAG must beat
});
