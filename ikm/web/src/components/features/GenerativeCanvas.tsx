/**
 * Slot of the generative canvas: mounted lazily (IntersectionObserver + dynamic
 * import) only if the gates allow it. Without JS or in the static tier, the
 * parent container's gradient background remains.
 */
import { useEffect, useRef } from 'react';
import { canAnimate } from '../../lib/motion/gates';

export default function GenerativeCanvas({ className }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || !canAnimate() || !('IntersectionObserver' in window)) return;
    let kill: (() => void) | undefined;
    let cancelled = false;
    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        io.disconnect();
        import('../../lib/motion/canvasEngine').then(({ mountGenerativeCanvas }) => {
          if (cancelled) return;
          kill = mountGenerativeCanvas(canvas);
        }).catch(() => {});
      },
      { rootMargin: '200px' },
    );
    io.observe(canvas);
    return () => {
      cancelled = true;
      io.disconnect();
      kill?.();
    };
  }, []);

  return <canvas ref={ref} data-generative aria-hidden className={className} />;
}
