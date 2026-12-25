import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

/** WCAG contrast of the text tokens over the panel backgrounds.
 * C6 regression: --c-faint did not meet AA (4.5:1) over --c-raised. */
function rgbTriples(css: string, blockStart: RegExp): Map<string, [number, number, number]> {
  const start = css.search(blockStart);
  const block = css.slice(start, css.indexOf('}', start));
  const out = new Map<string, [number, number, number]>();
  for (const m of block.matchAll(/--c-(\w+):\s*(\d+)\s+(\d+)\s+(\d+)/g)) {
    out.set(m[1], [Number(m[2]), Number(m[3]), Number(m[4])]);
  }
  return out;
}

function luminance([r, g, b]: [number, number, number]): number {
  const f = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}

function contrast(a: [number, number, number], b: [number, number, number]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const css = readFileSync(join(process.cwd(), 'src/styles/tokens.css'), 'utf-8');

describe('text tokens (AA contrast over panels)', () => {
  it.each([
    ['claro', /:root\s*\{/],
    ['oscuro', /\.dark\s*\{/],
  ])('theme %s: faint and muted ≥ 4.5:1 over raised/base/surface', (_name, blockStart) => {
    const tokens = rgbTriples(css, blockStart as RegExp);
    for (const textToken of ['faint', 'muted']) {
      for (const bgToken of ['raised', 'base', 'surface']) {
        const fg = tokens.get(textToken)!;
        const bg = tokens.get(bgToken)!;
        expect(contrast(fg, bg), `${textToken} sobre ${bgToken}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });
});
