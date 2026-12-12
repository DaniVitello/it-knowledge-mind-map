/**
 * Slot del canvas generativo: lo monta perezosamente (IntersectionObserver
 * + import dinámico) solo si los gates lo permiten. Sin JS o en tier static
 * queda el fondo degradado del contenedor padre.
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
