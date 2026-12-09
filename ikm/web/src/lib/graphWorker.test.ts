import { describe, expect, it } from 'vitest';
import { decodeRawTick, decodeTick } from './graphWorker';

describe('decodeTick', () => {
  it('mapea los pares x,y en el orden de ids', () => {
    const buffer = new Float32Array([1, 2, 3, 4]).buffer;
    const pos = decodeTick({ ids: ['a', 'b'], buffer });
    expect(pos.get('a')).toEqual({ x: 1, y: 2 });
    expect(pos.get('b')).toEqual({ x: 3, y: 4 });
  });

  it('reusa el Map previo y conserva nodos ausentes en el tick', () => {
    const prev = new Map([['a', { x: 9, y: 9 }]]);
    const buffer = new Float32Array([1, 2]).buffer;
    const pos = decodeTick({ ids: ['b'], buffer }, prev);
    expect(pos).toBe(prev);
    expect(pos.get('a')).toEqual({ x: 9, y: 9 });
    expect(pos.get('b')).toEqual({ x: 1, y: 2 });
  });

  it('acepta SharedArrayBuffer', () => {
    const sab = new SharedArrayBuffer(8);
    new Float32Array(sab).set([5, 6]);
    const pos = decodeTick({ ids: ['n'], buffer: sab });
    expect(pos.get('n')).toEqual({ x: 5, y: 6 });
  });
});

describe('decodeRawTick (mensaje crudo de sim.js)', () => {
  it('lee el campo `id` (singular) que manda sim.js, con su `v`', () => {
    // Forma exacta del postMessage del worker: { id, buffer, v }.
    const buffer = new Float32Array([10, 20, -3, 4]).buffer;
    const pos = decodeRawTick({ id: ['a', 'b'], buffer, v: 7 });
    expect(pos.get('a')).toEqual({ x: 10, y: 20 });
    expect(pos.get('b')).toEqual({ x: -3, y: 4 });
  });

  it('un mensaje con la forma equivocada (`ids`) no lanza y no toca el mapa', () => {
    // Regresión del bug: el handler leía msg.ids -> undefined -> TypeError
    // en cada tick y el grafo quedaba congelado en las semillas.
    const prev = new Map([['a', { x: 1, y: 2 }]]);
    const buffer = new Float32Array([9, 9]).buffer;
    const pos = decodeRawTick({ ids: ['a'], buffer } as never, prev);
    expect(pos).toBe(prev);
    expect(pos.get('a')).toEqual({ x: 1, y: 2 });
    expect(() => decodeRawTick({} as never)).not.toThrow();
    expect(() => decodeRawTick({ id: ['x'] } as never)).not.toThrow();
  });
});
