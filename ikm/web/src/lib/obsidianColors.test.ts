import { describe, expect, it } from 'vitest';
import { normalizeObsidianColors } from './obsidianColors';

describe('normalizeObsidianColors', () => {
  it('migra un estado guardado viejo (solo mono/areas) con defaults de jerarquia', () => {
    const c = normalizeObsidianColors({ mono: '#ff0000', areas: { backend: '#00ff00' } });
    expect(c.mono).toBe('#ff0000');
    expect(c.areas).toEqual({ backend: '#00ff00' });
    expect(c.root).toBe('#f97316');
    expect(c.boss).toBe('#38bdf8');
  });

  it('conserva root/boss guardados y descarta valores invalidos', () => {
    expect(normalizeObsidianColors({ root: '#111111', boss: '#222222' }).root).toBe('#111111');
    expect(normalizeObsidianColors({ root: 42, boss: null }).boss).toBe('#38bdf8');
    expect(normalizeObsidianColors(null).mono).toBe('#94a3b8');
    expect(normalizeObsidianColors({ areas: 'nope' }).areas).toEqual({});
  });
});
