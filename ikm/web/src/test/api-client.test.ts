/** Cliente del chat: lo que ve la persona cuando el servicio está limitado. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sendChat } from '../services/api';

const reply = (body: unknown, status = 200) => vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));
afterEach(() => vi.unstubAllGlobals());

describe('sendChat', () => {
  it('servicio limitado: lo dice, ofrece las fichas y no culpa al desarrollo', async () => {
    reply({ blocks: [], degraded: true, degraded_reason: 'rate_limited', concepts: [{ uid: 'c_1', title: 'TCP', slug: 'tcp' }] });
    const r = await sendChat('tcp', []);
    expect(r.degraded).toBe(true);
    expect(r.text).not.toBe('');
    expect(r.note).toMatch(/límite/i);
    expect(r.note).not.toMatch(/desarrollo/i);
    expect(r.concepts).toEqual([{ uid: 'c_1', title: 'TCP', slug: 'tcp' }]);
  });

  it('respuesta documentada: conserva texto, procedencia y conceptos citados', async () => {
    reply({ blocks: [{ text: 'TCP es…', basis: 'documented', sources: ['c_1#objetivo#0'] }], degraded: false, concepts: [{ uid: 'c_1', title: 'TCP', slug: 'tcp' }] });
    const r = await sendChat('tcp', []);
    expect(r).toMatchObject({ text: 'TCP es…', degraded: false, provenance: [{ kind: 'documented', chunkIds: ['c_1#objetivo#0'] }] });
    expect(r.concepts).toHaveLength(1);
  });

  it('429 informa el límite', async () => {
    reply({ error: 'rate_limited', retry_after: 30 }, 429);
    await expect(sendChat('tcp', [])).rejects.toMatchObject({ code: 'limite' });
  });
});
