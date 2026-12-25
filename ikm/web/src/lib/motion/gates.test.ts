import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { canAnimate, canUsePointerMotion, isFinePointer, isStaticTier, prefersReducedMotion } from './gates';

function mockMatchMedia(map: Record<string, boolean>) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: !!map[query],
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

describe('motion gates', () => {
  beforeEach(() => {
    delete document.documentElement.dataset.tier;
    vi.restoreAllMocks();
  });
  afterEach(() => {
    delete document.documentElement.dataset.tier;
  });

  it('with a fine pointer and no reduced-motion, it animates and allows the pointer', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    expect(prefersReducedMotion()).toBe(false);
    expect(isFinePointer()).toBe(true);
    expect(isStaticTier()).toBe(false);
    expect(canAnimate()).toBe(true);
    expect(canUsePointerMotion()).toBe(true);
  });

  it('reduced-motion forces the static tier and blocks everything', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': true });
    expect(isStaticTier()).toBe(true);
    expect(canAnimate()).toBe(false);
    expect(canUsePointerMotion()).toBe(false);
  });

  it('data-tier=static (index.html script) wins over the rest', () => {
    document.documentElement.dataset.tier = 'static';
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    expect(canAnimate()).toBe(false);
  });

  it('saveData forces static even if the pointer is fine', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    Object.defineProperty(navigator, 'connection', { configurable: true, value: { saveData: true } });
    expect(isStaticTier()).toBe(true);
    Object.defineProperty(navigator, 'connection', { configurable: true, value: undefined });
  });

  it('without hover (touch), it animates reveals but not magnetic/Lenis', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': false, '(prefers-reduced-motion: reduce)': false });
    expect(canAnimate()).toBe(true);
    expect(canUsePointerMotion()).toBe(false);
  });
});
