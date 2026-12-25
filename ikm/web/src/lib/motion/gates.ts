/**
 * Capability gates for animation (skill motion-progressive-enhancement).
 * No GSAP/Lenis/canvas is created if the tier is static or reduced-motion is on.
 * The tier is set by an inline script in index.html (`data-tier` on <html>);
 * if it is missing, it is computed here from the same signals.
 */

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

export function isFinePointer(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(hover: hover) and (pointer: fine)').matches
  );
}

interface NavConnection {
  saveData?: boolean;
  effectiveType?: string;
}

export function isStaticTier(): boolean {
  if (typeof document !== 'undefined' && document.documentElement.dataset.tier === 'static') {
    return true;
  }
  if (typeof navigator === 'undefined') return false;
  const conn = (navigator as Navigator & { connection?: NavConnection }).connection;
  if (conn?.saveData) return true;
  if (conn?.effectiveType && /(^|-)2g$/.test(conn.effectiveType)) return true;
  return prefersReducedMotion();
}

/** Decorative animation allowed (reveals, splits, scrubs, canvas). */
export function canAnimate(): boolean {
  return !isStaticTier() && !prefersReducedMotion();
}

/** Extra: fine pointer with hover (magnetic and Lenis). */
export function canUsePointerMotion(): boolean {
  return canAnimate() && isFinePointer();
}
