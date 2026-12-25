/**
 * Per-element entrance with GSAP (equivalent to an initial `motion.*` of the previous
 * library, enter only): fromTo gated by `canAnimate()` with `ctx.revert()` cleanup
 * scoped to the element.
 *
 * - GSAP is imported dynamically; if the element unmounts before the chunk loads,
 *   the `cancelled` guard + the node identity check avoid animating a dead element
 *   (the useScrollMotion pattern).
 * - When no animation is possible (reduced-motion / static tier) nothing is touched:
 *   the content stays visible without extra JS and without permanent inline styles.
 * - `deps` re-identifies the content (step, pathname, opening): when it changes, the
 *   entrance repeats only on the current element.
 * - `autoAlpha` accompanies y/x/scale by default (0 to 1); pass `autoAlpha: false`
 *   for a movement without fade, or `opacity` for a fade that does not touch
 *   `visibility`.
 */
import { useLayoutEffect, useRef, type DependencyList, type RefObject } from 'react';
import { canAnimate } from '../lib/motion/gates';

export interface GsapEntranceVars {
  y?: number;
  x?: number | string;
  scale?: number;
  opacity?: number;
  autoAlpha?: number | false;
  duration?: number;
  ease?: string;
  delay?: number;
  /** false = do not animate (e.g. persisted messages that were already there on mount). */
  enabled?: boolean;
}

export function useGsapEntrance<T extends HTMLElement = HTMLElement>(
  deps: DependencyList = [],
  vars: GsapEntranceVars = {},
  externalRef?: RefObject<T>,
): RefObject<T> {
  const internalRef = useRef<T>(null);
  const ref = externalRef ?? internalRef;
  const {
    y, x, scale, opacity, autoAlpha,
    duration = 0.35, ease = 'power2.out', delay = 0, enabled = true,
  } = vars;

  useLayoutEffect(() => {
    const el = ref.current;
    if (!enabled || !el || !canAnimate()) return;
    let cancelled = false;
    let ctx: { revert: () => void } | undefined;

    (async () => {
      const gsapMod = await import('gsap');
      if (cancelled) return;
      if (!ref.current || ref.current !== el) return;
      const gsap = gsapMod.default;

      const from: Record<string, unknown> = {};
      const to: Record<string, unknown> = {
        duration, ease, delay, clearProps: 'transform,opacity,visibility',
      };
      if (x !== undefined) { from.x = x; to.x = 0; }
      if (y !== undefined) { from.y = y; to.y = 0; }
      if (scale !== undefined) { from.scale = scale; to.scale = 1; }
      if (opacity !== undefined) {
        from.opacity = opacity; to.opacity = 1;
      } else if (autoAlpha === false) {
        // movement without fade (e.g. drawer: x only)
      } else if (typeof autoAlpha === 'number') {
        from.autoAlpha = autoAlpha; to.autoAlpha = 1;
      } else if (x !== undefined || y !== undefined || scale !== undefined) {
        from.autoAlpha = 0; to.autoAlpha = 1;
      }

      ctx = gsap.context(() => {
        gsap.fromTo(el, from as never, to as never);
      }, el);
    })().catch(() => { /* without GSAP: the content is already visible */ });

    return () => {
      cancelled = true;
      ctx?.revert();
    };
    // vars are primitives: they are listed explicitly to re-run if they change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, y, x, scale, opacity, autoAlpha, duration, ease, delay, ...deps]);

  return ref;
}
