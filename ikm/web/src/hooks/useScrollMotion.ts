/**
 * Mounts a page's GSAP/Lenis motion system and unmounts it cleanly.
 * React equivalent of the setup/teardown pair of gsap-context-lifecycle:
 * effect cleanup = before the route swap; reverting restores the DOM.
 *
 * - Adds `js-motion` to <html> BEFORE the dynamic import: the CSS only hides
 *   [data-reveal]/[data-split] under that class (without JS, everything is visible).
 * - If the import fails or the user turns on reduced-motion mid-session, the class
 *   is removed and the content returns to its final visible state.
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
