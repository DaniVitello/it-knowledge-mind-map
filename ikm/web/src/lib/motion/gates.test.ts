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

  it('con puntero fino y sin reduced-motion, anima y permite puntero', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    expect(prefersReducedMotion()).toBe(false);
    expect(isFinePointer()).toBe(true);
    expect(isStaticTier()).toBe(false);
    expect(canAnimate()).toBe(true);
    expect(canUsePointerMotion()).toBe(true);
  });

  it('reduced-motion fuerza tier static y bloquea todo', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': true });
    expect(isStaticTier()).toBe(true);
    expect(canAnimate()).toBe(false);
    expect(canUsePointerMotion()).toBe(false);
  });

  it('data-tier=static (script de index.html) manda sobre el resto', () => {
    document.documentElement.dataset.tier = 'static';
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    expect(canAnimate()).toBe(false);
  });

  it('saveData fuerza static aunque el puntero sea fino', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': true, '(prefers-reduced-motion: reduce)': false });
    Object.defineProperty(navigator, 'connection', { configurable: true, value: { saveData: true } });
    expect(isStaticTier()).toBe(true);
    Object.defineProperty(navigator, 'connection', { configurable: true, value: undefined });
  });

  it('sin hover (táctil), anima reveals pero no magnético/Lenis', () => {
    mockMatchMedia({ '(hover: hover) and (pointer: fine)': false, '(prefers-reduced-motion: reduce)': false });
    expect(canAnimate()).toBe(true);
    expect(canUsePointerMotion()).toBe(false);
  });
});
