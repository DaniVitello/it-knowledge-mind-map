import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { findSimilar, findSimilarEach, parseRag } from '../../api/_lib/semantic';

const pack = (...values: number[]) => Buffer.from(Int8Array.from(values).buffer).toString('base64');
const RAW = {
  model: 'gemini-embedding-2', dim: 2,
  concepts: [
    { uid: 'c_a', vector: pack(127, 0), questions: ['ordenar entregas de camiones'] },
    { uid: 'c_b', vector: pack(0, 127), questions: ['guardar contraseñas de usuarios'] },
    { uid: 'c_c', vector: pack(-127, 0), questions: [] },
  ],
};
const gemini = (make: () => Response | Promise<Response>) => vi.stubGlobal('fetch', vi.fn(async () => make()));
const vectors = (...list: number[][]) => () => new Response(JSON.stringify({ embeddings: list.map((values) => ({ values })) }), { status: 200 });

describe('search by meaning', () => {
  beforeEach(() => { vi.stubEnv('GEMINI_API_KEY', 'test-key'); vi.spyOn(console, 'error').mockImplementation(() => {}); });
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.restoreAllMocks(); });

  it('orders the concepts by closeness to the question', async () => {
    gemini(vectors([0.2, 0.9]));
    expect(await findSimilar('x', parseRag(RAW), 3)).toEqual({ uids: ['c_b', 'c_a', 'c_c'], method: 'embeddings' });
  });

  it('several searches use a single call to Gemini', async () => {
    gemini(vectors([1, 0], [0, 1]));
    expect((await findSimilarEach(['x', 'y'], parseRag(RAW), 1)).lists).toEqual([['c_a'], ['c_b']]);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it.each([
    ['quota used up', () => new Response('{}', { status: 429 })],
    ['network down', () => { throw new Error('offline'); }],
    ['another shape', vectors([1])],
  ])('if Gemini fails (%s) it searches the example questions', async (_, make) => {
    gemini(make);
    expect(await findSimilar('entregas con camiones', parseRag(RAW))).toEqual({ uids: ['c_a'], method: 'questions' });
  });

  it('without a key it never calls Gemini', async () => {
    vi.stubEnv('GEMINI_API_KEY', '');
    gemini(vectors([1, 0]));
    expect((await findSimilar('contraseñas', parseRag(RAW))).uids).toEqual(['c_b']);
    expect(fetch).not.toHaveBeenCalled();
  });

  it('without published vectors, or with those of another model, it returns nothing', async () => {
    expect(parseRag({ ...RAW, model: 'other' })).toBeNull();
    expect(await findSimilar('x', null)).toEqual({ uids: [], method: 'none' });
  });
});
