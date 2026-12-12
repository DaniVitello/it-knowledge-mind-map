/**
 * Entrada por elemento con GSAP (equivalente a un `motion.*` inicial de la libreria anterior, solo enter): fromTo gateado por `canAnimate()` con cleanup
 * `ctx.revert()` scopeado al elemento.
 *
 * - GSAP se importa dinámicamente; si el elemento se desmonta antes de que
 *   cargue el chunk, la guarda `cancelled` + la comprobación de identidad del
 *   nodo evitan animar un elemento muerto (patrón de useScrollMotion).
 * - Sin animación posible (reduced-motion / tier static) no se toca nada:
 *   el contenido queda visible sin JS extra y sin estilos inline permanentes.
 * - `deps` re-identifica el contenido (paso, pathname, apertura): al cambiar,
 *   la entrada se repite solo sobre el elemento actual.
 * - `autoAlpha` por defecto acompaña a y/x/scale (0 a 1); pasá
 *   `autoAlpha: false` para un desplazamiento sin fade, u `opacity` para un
 *   fade que no toque `visibility`.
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
  /** false = no animar (p. ej. mensajes persistidos que ya estaban al montar). */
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
        // desplazamiento sin fade (p. ej. drawer: solo x)
      } else if (typeof autoAlpha === 'number') {
        from.autoAlpha = autoAlpha; to.autoAlpha = 1;
      } else if (x !== undefined || y !== undefined || scale !== undefined) {
        from.autoAlpha = 0; to.autoAlpha = 1;
      }

      ctx = gsap.context(() => {
        gsap.fromTo(el, from as never, to as never);
      }, el);
    })().catch(() => { /* sin GSAP: el contenido ya es visible */ });

    return () => {
      cancelled = true;
      ctx?.revert();
    };
    // vars son primitivos: se listan explicitos para re-correr si cambian.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, y, x, scale, opacity, autoAlpha, duration, ease, delay, ...deps]);

  return ref;
}
