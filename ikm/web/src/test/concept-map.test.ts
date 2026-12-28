import { describe, expect, it } from 'vitest';
import { travel } from '../lib/motion/conceptMap';
import { threadCurve } from '../lib/motion/threads';

describe('travel of a concept from the map to its stop', () => {
  it('waits on the map until its stop is near, and stays on the stop after that', () => {
    expect(travel(1400, 800)).toBe(0);
    expect(travel(550, 800)).toBe(1);
    expect(travel(-500, 800)).toBe(1);
  });

  it('moves forward as the stop goes up', () => {
    const steps = [1000, 900, 800, 700, 600].map((y) => travel(y, 800));
    expect(steps).toEqual([...steps].sort((a, b) => a - b));
    expect(new Set(steps).size).toBe(steps.length);
  });
});

describe('threads of the hero', () => {
  it('come in wide by the right edge and gather at one place below', () => {
    const [first, last] = [threadCurve(0, 600, 700), threadCurve(1, 600, 700)];
    for (const c of [first, last]) { expect(c[0]).toBeGreaterThan(600); expect(c[7]).toBeGreaterThan(700); }
    expect(last[1] - first[1]).toBeGreaterThan(500);
    expect(Math.abs(last[6] - first[6])).toBeLessThan(60);
  });
});
