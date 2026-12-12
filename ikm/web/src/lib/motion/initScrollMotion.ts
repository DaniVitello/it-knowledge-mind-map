/**
 * Sistema de motion por scroll con GSAP + Lenis, adaptado a React Router.
 *
 * Invariantes (skills gsap-context-lifecycle / motion-progressive-enhancement):
 * - Todo tween/listener/Lenis vive en UN gsap.context con scope en la raíz de
 *   la página; el cleanup (`ctx.revert()` + destroy) corre al desmontar la
 *   ruta — equivalente React de `astro:before-swap`.
 * - Si los gates fallan o falta IntersectionObserver, no se toca nada: el
 *   contenido queda visible tal cual (fallback CSS/estático).
 * - GSAP, ScrollTrigger, SplitText y Lenis se importan dinámicamente: el
 *   chunk no entra al bundle inicial y solo carga en páginas con motion.
 *
 * Knobs re-derivados para ikm (no copiados de PagX): tempo de producto
 * (entradas .7s / y24, stagger .08), scrub sutil en hero, magnético con
 * clamp de 12px solo en CTAs primarias.
 */
import { canAnimate, canUsePointerMotion } from './gates';

export interface ScrollMotionOptions {
  /** Lenis solo en páginas de scroll único (Landing / ejemplo); nunca en el Shell. */
  lenis?: boolean;
}

export interface InitSignal {
  cancelled: boolean;
}

export async function initScrollMotion(
  root: HTMLElement,
  opts: ScrollMotionOptions = {},
  signal?: InitSignal,
): Promise<() => void> {
  const noop = () => {};
  if (!canAnimate() || !('IntersectionObserver' in window)) return noop;

  const gsapMod = await import('gsap');
  const stMod = await import('gsap/ScrollTrigger');
  if (signal?.cancelled) return noop;
  const gsap = gsapMod.default;
  const { ScrollTrigger } = stMod;
  gsap.registerPlugin(ScrollTrigger);

  let lenisCleanup: (() => void) | undefined;
  const splits: Array<{ revert: () => void }> = [];

  try {
    // Lenis: un solo driver de scroll, sincronizado con el ticker de GSAP.
    if (opts.lenis && canUsePointerMotion()) {
      const { default: Lenis } = await import('lenis');
      if (signal?.cancelled) return noop;
      const lenis = new Lenis({ lerp: 0.1, smoothWheel: true });
      const onScroll = () => ScrollTrigger.update();
      const raf = (time: number) => lenis.raf(time * 1000);
      lenis.on('scroll', onScroll);
      gsap.ticker.add(raf);
      gsap.ticker.lagSmoothing(0);
      const anchorHandlers: Array<[HTMLAnchorElement, (e: Event) => void]> = [];
      lenisCleanup = () => {
        gsap.ticker.remove(raf);
        anchorHandlers.forEach(([a, h]) => a.removeEventListener('click', h));
        lenis.destroy();
      };
      // Anclas internas con la misma inercia (offset: header/scroll-margin).
      root.querySelectorAll<HTMLAnchorElement>('a[href^="#"]').forEach((a) => {
        const onClick = (e: Event) => {
          const hash = a.getAttribute('href');
          if (!hash || hash === '#') return;
          const target = root.querySelector(hash);
          if (!target) return;
          e.preventDefault();
          lenis.scrollTo(target as HTMLElement, { offset: -16 });
        };
        a.addEventListener('click', onClick);
        anchorHandlers.push([a, onClick]);
      });
    }

    if (signal?.cancelled) {
      lenisCleanup?.();
      return noop;
    }

    // SplitText (incluido en GSAP ≥3.13): esperar fuentes para medir líneas.
    let SplitTextCtor: (typeof import('gsap/SplitText'))['SplitText'] | undefined;
    try {
      const splitMod = await import('gsap/SplitText');
      if (signal?.cancelled) {
        lenisCleanup?.();
        return noop;
      }
      SplitTextCtor = splitMod.SplitText;
      gsap.registerPlugin(SplitTextCtor);
      if (document.fonts?.ready) {
        await Promise.race([
          document.fonts.ready,
          new Promise((r) => setTimeout(r, 1500)),
        ]);
      }
      if (signal?.cancelled) {
        lenisCleanup?.();
        return noop;
      }
    } catch {
      SplitTextCtor = undefined; // sin split: el resto del sistema sigue
    }

    const ctx = gsap.context(() => {
      // Reveals individuales: entran una vez, y el estado final queda en CSS
      // (.is-visible) con clearProps para devolver el control al layout.
      root.querySelectorAll<HTMLElement>('[data-reveal]').forEach((el) => {
        if (el.parentElement?.hasAttribute('data-stagger-group')) return; // lo anima su grupo
        gsap.fromTo(el, { y: 24, autoAlpha: 0 }, {
          y: 0, autoAlpha: 1, duration: 0.7, ease: 'expo.out', clearProps: 'transform,opacity,visibility',
          scrollTrigger: { trigger: el, start: 'top 88%', once: true },
          onComplete: () => el.classList.add('is-visible'),
        });
      });

      // Grupos con stagger.
      root.querySelectorAll<HTMLElement>('[data-stagger-group]').forEach((group) => {
        const items = group.querySelectorAll<HTMLElement>(':scope > *');
        if (!items.length) return;
        gsap.fromTo(items, { y: 32, autoAlpha: 0 }, {
          y: 0, autoAlpha: 1, duration: 0.7, ease: 'expo.out', stagger: 0.08,
          clearProps: 'transform',
          scrollTrigger: { trigger: group, start: 'top 88%', once: true },
          onComplete: () => items.forEach((i) => i.classList.add('is-visible')),
        });
      });

      // Headings: líneas enmascaradas que suben (yPercent 100 → 0).
      if (SplitTextCtor) {
        root.querySelectorAll<HTMLElement>('[data-split]').forEach((el) => {
          const split = SplitTextCtor.create(el, { type: 'lines', mask: 'lines' });
          splits.push(split);
          gsap.set(el, { opacity: 1 });
          gsap.fromTo(split.lines, { yPercent: 100 }, {
            yPercent: 0, duration: 0.9, ease: 'expo.out', stagger: 0.08,
            clearProps: 'transform',
            scrollTrigger: { trigger: el, start: 'top 88%', once: true },
            onComplete: () => el.classList.add('is-visible'),
          });
        });
      }

      // Parallax por scroll: la posición ES el easing (ease 'none', scrub true).
      root.querySelectorAll<HTMLElement>('[data-float]').forEach((el) => {
        gsap.fromTo(el, { yPercent: 10 }, {
          yPercent: -10, ease: 'none',
          scrollTrigger: { trigger: el, start: 'top bottom', end: 'bottom top', scrub: true },
        });
      });
      root.querySelectorAll<HTMLElement>('[data-hero-drift]').forEach((el) => {
        gsap.to(el, {
          yPercent: -10, autoAlpha: 0.3, ease: 'none',
          scrollTrigger: { trigger: el, start: 'top top', end: 'bottom top', scrub: true },
        });
      });

      // Magnético en CTAs primarias (solo puntero fino, clamp 12px).
      if (canUsePointerMotion()) {
        root.querySelectorAll<HTMLElement>('[data-magnetic]').forEach((el) => {
          const xTo = gsap.quickTo(el, 'x', { duration: 0.5, ease: 'power3.out' });
          const yTo = gsap.quickTo(el, 'y', { duration: 0.5, ease: 'power3.out' });
          const clamp = (v: number) => Math.max(-12, Math.min(12, v));
          el.addEventListener('pointermove', (e) => {
            const r = el.getBoundingClientRect();
            xTo(clamp((e.clientX - (r.left + r.width / 2)) * 0.3));
            yTo(clamp((e.clientY - (r.top + r.height / 2)) * 0.3));
          });
          el.addEventListener('pointerleave', () => { xTo(0); yTo(0); });
        });
      }
    }, root);

    const refresh = () => ScrollTrigger.refresh();
    refresh();
    document.fonts?.ready.then(refresh).catch(() => {});

    let cleaned = false;
    return () => {
      if (cleaned) return;
      cleaned = true;
      splits.forEach((s) => s.revert());
      ctx.revert();
      lenisCleanup?.();
    };
  } catch (err) {
    splits.forEach((s) => s.revert());
    lenisCleanup?.();
    throw err;
  }
}
