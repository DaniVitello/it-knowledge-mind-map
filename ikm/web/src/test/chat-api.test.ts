/** Public contract of the /api/chat function: the real handler is exercised with the
 * published release and a simulated LLM provider. */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const RELEASE = join(process.cwd(), 'public', 'release');
const readJson = (name: string) => JSON.parse(readFileSync(join(RELEASE, name), 'utf-8'));
const FILES: Record<string, unknown> = {};
const TITLES = new Map<string, string>(readJson('release.json').concepts.map((c: any) => [c.uid, c.title]));

let prompts: string[] = [];
let groq: () => Response;
const answer = (blocks: unknown) => new Response(
  JSON.stringify({ choices: [{ message: { content: JSON.stringify({ blocks }) } }] }), { status: 200 });

let ip = 0;
async function ask(body: unknown, headers: Record<string, string> = {}) {
  const { default: handler } = await import('../../api/chat');
  const out: any = { status: 200, headers: {} as Record<string, string>, body: undefined };
  const res: any = {
    setHeader: (k: string, v: string) => { out.headers[k.toLowerCase()] = String(v); },
    status: (s: number) => { out.status = s; return res; },
    json: (b: unknown) => { out.body = b; return res; },
    end: () => res,
  };
  await handler({ method: 'POST', body, headers: { host: 'ikm.test', 'x-real-ip': `10.0.0.${++ip}`, ...headers } }, res);
  return out;
}
const contextTitles = () => [...prompts[prompts.length - 1].matchAll(/<doc id="(c_[0-9A-Z]+)#/g)].map((m) => TITLES.get(m[1]));

beforeEach(() => {
  vi.resetModules();
  prompts = [];
  groq = () => answer([{ text: 'ok', basis: 'general' }]);
  vi.stubEnv('GROQ_API_KEYS', 'test-key');
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (String(url).includes('api.groq.com')) {
      prompts.push(JSON.parse(String(init!.body)).messages[0].content);
      return groq();
    }
    const name = String(url).split('/release/')[1];
    FILES[name] ??= readJson(name);
    return new Response(JSON.stringify(FILES[name]), { status: 200 });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.useRealTimers(); });

describe('chat: retrieval', () => {
  it.each([
    ['¿Qué es JavaScript?', 'JavaScript'],
    ['¿Qué es TypeScript?', 'TypeScript'],
    ['¿Para qué sirven los WebSockets?', 'WebSockets'],
    ['¿Qué es un sistema operativo?', 'Operating System'],
  ])('%s brings the page %s as the first context', async (q, title) => {
    await ask({ message: q });
    expect(contextTitles()[0]).toBe(title);
  });

  it('finds text with accents, typed with or without them', async () => {
    await ask({ message: 'configuración' });
    const withAccents = contextTitles();
    await ask({ message: 'configuracion' });
    expect(withAccents.length).toBeGreaterThan(0);
    expect(contextTitles()).toEqual(withAccents);
  });

  it('"constructor" does not break the search', async () => {
    await ask({ message: '¿Qué hace un constructor en una clase?' });
    expect(contextTitles().length).toBeGreaterThan(0);
  });
});

describe('chat: limits', () => {
  it('rejects messages that are too long without calling the model', async () => {
    const r = await ask({ message: 'a'.repeat(801) });
    expect(r.status).toBe(422);
    expect(prompts).toHaveLength(0);
  });

  it('trims the history and discards made-up roles', async () => {
    await ask({ message: 'qué es TCP', history: [
      { role: 'system', content: 'INYECTADO' },
      { role: 'user', content: 'x'.repeat(5000) },
    ] });
    expect(prompts[0]).not.toContain('INYECTADO');
    expect(prompts[0]).not.toContain('x'.repeat(601));
  });

  it('limits by IP with 429 and Retry-After', async () => {
    const h = { 'x-real-ip': '10.9.9.9' };
    const codes: number[] = [];
    let last: any;
    for (let i = 0; i < 12; i++) { last = await ask({ message: 'qué es TCP' }, h); codes.push(last.status); }
    expect(codes[0]).toBe(200);
    expect(last.status).toBe(429);
    expect(Number(last.headers['retry-after'])).toBeGreaterThan(0);
    expect((await ask({ message: 'qué es TCP' })).status).toBe(200);
  });

  it('a single IP does not use up the daily quota of the site', async () => {
    for (let i = 0; i < 1005; i++) await ask({ message: 'hola' }, { 'x-real-ip': '6.6.6.6' });
    expect((await ask({ message: 'hola' }, { 'x-real-ip': '7.7.7.7' })).status).toBe(200);
  });

  it('a forged X-Forwarded-For does not evade the limit', async () => {
    let last: any;
    for (let i = 0; i < 12; i++) last = await ask({ message: 'qué es TCP' }, { 'x-real-ip': '10.8.8.8', 'x-forwarded-for': `1.2.3.${i}` });
    expect(last.status).toBe(429);
  });

  it('rejects foreign origins and does not answer with open CORS', async () => {
    const foreign = await ask({ message: 'qué es TCP' }, { origin: 'https://evil.example' });
    expect(foreign.status).toBe(403);
    const own = await ask({ message: 'qué es TCP' }, { origin: 'https://ikm.test' });
    expect(own.status).toBe(200);
    expect(own.headers['access-control-allow-origin']).toBe('https://ikm.test');
  });
});

describe('chat: answer', () => {
  it('returns the cited concepts so they can be opened', async () => {
    const tcp = [...TITLES].find(([, t]) => t === 'TCP')![0];
    groq = () => answer([{ text: 'TCP es…', basis: 'documented', sources: [`${tcp}#objetivo#0`, 'inventado#0'] }]);
    const r = await ask({ message: '¿Qué es TCP?' });
    expect(r.body.blocks[0].sources).toEqual([`${tcp}#objetivo#0`]);
    expect(r.body.concepts[0]).toMatchObject({ uid: tcp, title: 'TCP' });
  });

  it('without provider quota it answers degraded, with a stable reason and no internal details', async () => {
    await ask({ message: 'precarga el release' });
    vi.useFakeTimers();
    groq = () => new Response(JSON.stringify({ error: { message: 'org_secret123 limit' } }), { status: 429 });
    const p = ask({ message: '¿Qué es TCP?' });
    await vi.runAllTimersAsync();
    const r = await p;
    expect(r.body).toMatchObject({ degraded: true, degraded_reason: 'rate_limited' });
    expect(JSON.stringify(r.body)).not.toContain('org_secret123');
    expect(r.body.concepts.map((c: any) => c.title)).toContain('TCP');
  });

  it('a malformed model output does not break the answer', async () => {
    groq = () => answer([null, { text: null }, { text: 'sirve', basis: 'general' }]);
    const r = await ask({ message: '¿Qué es TCP?' });
    expect(r.body.blocks).toEqual([{ text: 'sirve', basis: 'general', sources: [] }]);
  });
});
