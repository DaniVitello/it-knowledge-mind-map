/** Finds concepts by meaning, for questions that do not name them. The vectors are
 * published in /rag/concepts.json. If Gemini fails or has no key, the example
 * questions of each concept are searched instead, without any external call. */
import { BM25, type Chunk } from './retrieval.js';

const MODEL = 'gemini-embedding-2';
const EMBED_URL = `https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:batchEmbedContents`;
const EMBED_TIMEOUT_MS = 4_000;

export type SearchMethod = 'embeddings' | 'questions' | 'none';
export interface Similar { uids: string[]; method: SearchMethod }
export interface SimilarLists { lists: string[][]; method: SearchMethod }

export interface RagIndex {
  dim: number;
  vectors: Array<{ uid: string; values: Int8Array; norm: number }>;
  questions: BM25;
}

const length = (v: ArrayLike<number>) => Math.sqrt(Array.from(v).reduce((n, x) => n + x * x, 0));

export function unpack(text: string): Int8Array {
  return Int8Array.from(Buffer.from(text, 'base64'), (byte) => (byte > 127 ? byte - 256 : byte));
}

/** Vectors of another model cannot be compared with the question: they are ignored. */
export function parseRag(raw: any): RagIndex | null {
  if (raw?.model !== MODEL || !Array.isArray(raw.concepts)) return null;
  const vectors = raw.concepts.map((c: any) => {
    const values = unpack(c.vector);
    return { uid: c.uid, values, norm: length(values) };
  });
  const questions = raw.concepts.flatMap((c: any): Chunk[] => (c.questions ?? []).map((text: string, i: number) => (
    { chunk_id: `${c.uid}#pregunta#${i}`, entity_uid: c.uid, section: 'pregunta', text })));
  return { dim: raw.dim, vectors, questions: new BM25(questions) };
}

export function nearest(index: RagIndex, query: ArrayLike<number>, limit: number): string[] {
  const size = length(query) || 1;
  return index.vectors
    .map((v) => ({ uid: v.uid, score: v.values.reduce((n, x, i) => n + x * query[i], 0) / (v.norm * size) }))
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((x) => x.uid);
}

/** One vector per text, or null if the service does not answer in time. */
async function embedQueries(texts: string[], dim: number): Promise<number[][] | null> {
  const key = process.env.GEMINI_API_KEY;
  if (!key) return null;
  try {
    const res = await fetch(EMBED_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key },
      body: JSON.stringify({
        requests: texts.map((text) => ({
          model: `models/${MODEL}`,
          // This model takes the task as a prefix, not as a field.
          content: { parts: [{ text: `task: search result | query: ${text}` }] },
          outputDimensionality: dim,
        })),
      }),
      signal: AbortSignal.timeout(EMBED_TIMEOUT_MS),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const vectors = ((await res.json())?.embeddings ?? []).map((e: any) => e?.values);
    if (vectors.length !== texts.length || vectors.some((v: any) => v?.length !== dim)) throw new Error('unexpected shape');
    return vectors;
  } catch (e: any) {
    console.error('embedding_unavailable', e?.message ?? e);
    return null;
  }
}

export function similarByQuestions(index: RagIndex, text: string, limit: number): string[] {
  return [...new Set(index.questions.search(text, limit * 4).map((c) => c.entity_uid))].slice(0, limit);
}

/** One ranking per text, with a single external call for all of them. */
export async function findSimilarEach(texts: string[], index: RagIndex | null, limit: number): Promise<SimilarLists> {
  if (!index || !texts.length) return { lists: texts.map(() => []), method: 'none' };
  const vectors = await embedQueries(texts, index.dim);
  if (vectors) return { lists: vectors.map((v) => nearest(index, v, limit)), method: 'embeddings' };
  return { lists: texts.map((t) => similarByQuestions(index, t, limit)), method: 'questions' };
}

export async function findSimilar(text: string, index: RagIndex | null, limit = 6): Promise<Similar> {
  const { lists, method } = await findSimilarEach([text], index, limit);
  return { uids: lists[0], method };
}
