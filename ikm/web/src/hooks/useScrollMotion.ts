/**
 * Monta el sistema de motion GSAP/Lenis de una página y lo desmonta limpio.
 * Equivalente React del par setup/teardown de gsap-context-lifecycle:
 * cleanup de efecto = antes del swap de ruta; revertir restaura el DOM.
 *
 * - Agrega `js-motion` a <html> ANTES del import dinámico: el CSS solo oculta
 *   [data-reveal]/[data-split] bajo esa clase (sin JS, todo visible).
 * - Si el import falla o el usuario activa reduced-motion a mitad de sesión,
 *   se quita la clase y el contenido vuelve a su estado final visible.
 */
import { useLayoutEffect, useRef } from 'react';
import { canAnimate } from '../lib/motion/gates';
import { initScrollMotion, type ScrollMotionOptions } from '../lib/motion/initScrollMotion';

export function useScrollMotion(opts: ScrollMotionOptions = {}) {
  const ref = useRef<HTMLDivElement>(null);
  const lenis = opts.lenis;

  useLayoutEffect(() => {
    const root = ref.current;
    if (!root || !canAnimate()) return;
    document.documentElement.classList.add('js-motion');

    const signal = { cancelled: false };
    let cleanup: (() => void) | undefined;
    let tornDown = false;
    const teardown = () => {
      if (tornDown) return;
      tornDown = true;
      signal.cancelled = true;
      cleanup?.();
      cleanup = undefined;
      document.documentElement.classList.remove('js-motion');
    };

    initScrollMotion(root, { lenis }, signal)
      .then((fn) => {
        if (tornDown) fn();
        else cleanup = fn;
      })
      .catch(() => teardown());

    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const onMotionChange = (e: MediaQueryListEvent) => { if (e.matches) teardown(); };
    mq?.addEventListener?.('change', onMotionChange);

    return () => {
      mq?.removeEventListener?.('change', onMotionChange);
      teardown();
    };
  }, [lenis]);

  return ref;
}
