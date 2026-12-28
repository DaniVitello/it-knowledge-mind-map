/** React side of the drawings of the landing (lib/motion/threads.ts and conceptMap.ts).
 * Decorative: what they show is also written on the page. */
import { useEffect, useRef, type RefObject } from 'react';
import { canAnimate } from '../../lib/motion/gates';
import { createConceptMap } from '../../lib/motion/conceptMap';
import { createThreads } from '../../lib/motion/threads';

interface Drawing { choose(uids: string[]): void; destroy(): void }

function useDrawing(create: (canvas: HTMLCanvasElement) => Drawing | null, concepts: string[]) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef<Drawing | null>(null);
  const make = useRef(create);

  useEffect(() => {
    drawing.current = canvas.current && make.current(canvas.current);
    return () => { drawing.current?.destroy(); drawing.current = null; };
  }, []);
  useEffect(() => { drawing.current?.choose(concepts); }, [concepts]);
  return canvas;
}

interface ThreadsProps {
  zone: RefObject<HTMLElement>;
  /** Concepts of the chosen project, in the order of the plan. */
  concepts: string[];
}

export function ThreadsCanvas({ zone, concepts }: ThreadsProps) {
  const canvas = useDrawing((c) => zone.current && createThreads(c, zone.current, canAnimate()), concepts);
  return <canvas ref={canvas} aria-hidden className="pointer-events-none absolute inset-0 h-full w-full" />;
}

export function ConceptMapCanvas({ zone, route, concepts }: ThreadsProps & { route: RefObject<HTMLElement> }) {
  const canvas = useDrawing((c) => zone.current && route.current && createConceptMap(c, zone.current, route.current, canAnimate()), concepts);
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      <canvas ref={canvas} className="sticky top-0 block h-screen w-full" />
    </div>
  );
}
