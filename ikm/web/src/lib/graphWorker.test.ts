import { describe, expect, it } from 'vitest';
import { decodeRawTick, decodeTick } from './graphWorker';

describe('decodeTick', () => {
  it('maps the x,y pairs in the order of ids', () => {
    const buffer = new Float32Array([1, 2, 3, 4]).buffer;
    const pos = decodeTick({ ids: ['a', 'b'], buffer });
    expect(pos.get('a')).toEqual({ x: 1, y: 2 });
    expect(pos.get('b')).toEqual({ x: 3, y: 4 });
  });

  it('reuses the previous Map and keeps nodes missing from the tick', () => {
    const prev = new Map([['a', { x: 9, y: 9 }]]);
    const buffer = new Float32Array([1, 2]).buffer;
    const pos = decodeTick({ ids: ['b'], buffer }, prev);
    expect(pos).toBe(prev);
    expect(pos.get('a')).toEqual({ x: 9, y: 9 });
    expect(pos.get('b')).toEqual({ x: 1, y: 2 });
  });

  it('accepts SharedArrayBuffer', () => {
    const sab = new SharedArrayBuffer(8);
    new Float32Array(sab).set([5, 6]);
    const pos = decodeTick({ ids: ['n'], buffer: sab });
    expect(pos.get('n')).toEqual({ x: 5, y: 6 });
  });
});

describe('decodeRawTick (raw sim.js message)', () => {
  it('reads the `id` field (singular) that sim.js sends, with its `v`', () => {
    // Exact shape of the worker's postMessage: { id, buffer, v }.
    const buffer = new Float32Array([10, 20, -3, 4]).buffer;
    const pos = decodeRawTick({ id: ['a', 'b'], buffer, v: 7 });
    expect(pos.get('a')).toEqual({ x: 10, y: 20 });
    expect(pos.get('b')).toEqual({ x: -3, y: 4 });
  });

  it('a message with the wrong shape (`ids`) does not throw and does not touch the map', () => {
    // Bug regression: the handler read msg.ids -> undefined -> TypeError on
    // every tick, and the graph stayed frozen on the seeds.
    const prev = new Map([['a', { x: 1, y: 2 }]]);
    const buffer = new Float32Array([9, 9]).buffer;
    const pos = decodeRawTick({ ids: ['a'], buffer } as never, prev);
    expect(pos).toBe(prev);
    expect(pos.get('a')).toEqual({ x: 1, y: 2 });
    expect(() => decodeRawTick({} as never)).not.toThrow();
    expect(() => decodeRawTick({ id: ['x'] } as never)).not.toThrow();
  });
});
