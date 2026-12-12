/**
 * Gates de capacidad para animación (skill motion-progressive-enhancement).
 * Nada de GSAP/Lenis/canvas se crea si el tier es static o hay reduced-motion.
 * El tier lo fija un script inline en index.html (`data-tier` en <html>);
 * si falta, se calcula acá con las mismas señales.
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

/** Animación decorativa permitida (reveals, splits, scrubs, canvas). */
export function canAnimate(): boolean {
  return !isStaticTier() && !prefersReducedMotion();
}

/** Extra: puntero fino con hover (magnético y Lenis). */
export function canUsePointerMotion(): boolean {
  return canAnimate() && isFinePointer();
}
