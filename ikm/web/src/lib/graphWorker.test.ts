import { describe, expect, it } from 'vitest';
import { decodeTick } from './graphWorker';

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
