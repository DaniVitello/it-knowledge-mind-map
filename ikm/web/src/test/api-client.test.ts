/** Chat client: what the person sees when the service is limited. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { sendChat } from '../services/api';

const reply = (body: unknown, status = 200) => vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));
afterEach(() => vi.unstubAllGlobals());

describe('sendChat', () => {
  it('limited service: says so, offers the concept pages and does not blame development', async () => {
    reply({ blocks: [], degraded: true, degraded_reason: 'rate_limited', concepts: [{ uid: 'c_1', title: 'TCP', slug: 'tcp' }] });
    const r = await sendChat('tcp', []);
    expect(r.degraded).toBe(true);
    expect(r.text).not.toBe('');
    expect(r.note).toMatch(/límite/i);
    expect(r.note).not.toMatch(/desarrollo/i);
    expect(r.concepts).toEqual([{ uid: 'c_1', title: 'TCP', slug: 'tcp' }]);
  });

  it('documented answer: keeps text, provenance and cited concepts', async () => {
    reply({ blocks: [{ text: 'TCP es…', basis: 'documented', sources: ['c_1#objetivo#0'] }], degraded: false, concepts: [{ uid: 'c_1', title: 'TCP', slug: 'tcp' }] });
    const r = await sendChat('tcp', []);
    expect(r).toMatchObject({ text: 'TCP es…', degraded: false, provenance: [{ kind: 'documented', chunkIds: ['c_1#objetivo#0'] }] });
    expect(r.concepts).toHaveLength(1);
  });

  it('429 reports the limit', async () => {
    reply({ error: 'rate_limited', retry_after: 30 }, 429);
    await expect(sendChat('tcp', [])).rejects.toMatchObject({ code: 'limite' });
  });
});
