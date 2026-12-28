/** Same golden set as the Python backend (ikm/eval/retrieval.json). */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';
import { BM25, retrieve, type ReleaseData } from '../../api/_lib/retrieval';
import { nearest, parseRag, similarByQuestions, unpack } from '../../api/_lib/semantic';
import { embeddingText, textHash } from '../../scripts/embedding-text.mjs';

const readJson = (p: string) => JSON.parse(readFileSync(resolve(process.cwd(), p), 'utf-8'));

const rag = parseRag(readJson('public/rag/concepts.json'))!;
// Questions already embedded by `npm run embed`: this test needs no network.
const vectors: Record<string, string> = readJson('../eval/retrieval-vectors.json').questions;

it('every concept has a vector of its current text (otherwise: npm run embed)', () => {
  const hashes = new Map(readJson('public/rag/concepts.json').concepts.map((c: any) => [c.uid, c.hash]));
  const outdated = readJson('public/release/release.json').concepts.filter((c: any) =>
    hashes.get(c.uid) !== textHash(embeddingText(readJson(`public/release/concepts/${c.uid}.json`))));
  expect(outdated.map((c: any) => c.title)).toEqual([]);
});

// Lowest accepted recall of the questions that do not name the concept.
it.each([
  ['words only', () => [], 17 / 42],
  ['example questions', (q: string) => similarByQuestions(rag, q, 6), 28 / 42],
  ['embeddings', (q: string) => (vectors[q] ? nearest(rag, unpack(vectors[q]), 6) : []), 41 / 42],
] as const)('the retrieval of the public chat does not drop below what was measured: %s', (_method, similar, minimum) => {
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
    const found = new Set(retrieve(testCase.pregunta, data, similar(testCase.pregunta)).chunks.slice(0, goldenSet.k).map((c) => c.entity_uid));
    const ok = testCase.esperados.filter((e: string | string[]) => [e].flat().some((t) => found.has(uid.get(t)!))).length / testCase.esperados.length;
    (recallByType[testCase.tipo] ??= []).push(ok);
    if (ok < 1) failures.push(testCase.pregunta);
  }
  const average = (t: string) => recallByType[t].reduce((a, b) => a + b, 0) / recallByType[t].length;
  for (const t of ['titulo', 'alias', 'relacion']) expect(average(t), failures.join('\n')).toBe(1);
  expect(average('parafrasis')).toBeGreaterThanOrEqual(minimum);
});
