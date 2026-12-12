/**
 * Comparador antes/después con el estado en UNA variable CSS (skill
 * css-var-as-component-state): JS escribe --split, el CSS renderiza
 * (clip-path + posición del handle) y ARIA espeja el mismo valor.
 *
 * Adaptación ikm: antes = UN solo nodo (TCP) aislado; después = ese nodo
 * conectado con HTTP, DNS, IP y TLS. Al arrastrar, el clip revela los
 * nodos y las líneas a medida que la conexión "llega" a cada uno.
 */
import { useCallback, useRef } from 'react';

const NODES = [
  { id: 'HTTP', x: 70, y: 55, r: 24 },
  { id: 'TCP', x: 165, y: 95, r: 30 },
  { id: 'DNS', x: 265, y: 55, r: 24 },
  { id: 'IP', x: 120, y: 150, r: 24 },
  { id: 'TLS', x: 245, y: 150, r: 24 },
];
const LINKS: Array<[number, number]> = [[0, 1], [1, 2], [1, 3], [1, 4], [0, 3]];

type NodeDef = (typeof NODES)[number];

/** Puntos borde a borde: la línea nace y muere en el perímetro del nodo
 * (con un puerto visible), nunca cruza el interior, la etiqueta ni el punto. */
function edgePoints(a: NodeDef, b: NodeDef) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const d = Math.hypot(dx, dy) || 1;
  const ux = dx / d;
  const uy = dy / d;
  const gap = 3;
  return {
    x1: a.x + ux * (a.r + gap),
    y1: a.y + uy * (a.r + gap),
    x2: b.x - ux * (b.r + gap),
    y2: b.y - uy * (b.r + gap),
  };
}

function Node({ n, hero }: { n: NodeDef; hero?: boolean }) {
  return (
    <g>
      <circle cx={n.x} cy={n.y} r={n.r} fill="none" stroke="currentColor" strokeWidth="1.5"
        className={hero ? 'text-accent' : ''} />
      <text x={n.x} y={n.y + 4} textAnchor="middle" fontSize="12" fill="currentColor">{n.id}</text>
    </g>
  );
}

function Scene({ mode }: { mode: 'single' | 'connected' }) {
  const tcp = NODES[1];
  if (mode === 'single') {
    return (
      <svg viewBox="0 0 340 200" className="w-full h-full" role="img" aria-label="Un solo concepto, TCP, sin conexiones">
        <Node n={tcp} hero />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 340 200" className="w-full h-full" role="img" aria-label="TCP conectado con HTTP, DNS, IP y TLS">
      {LINKS.map(([ai, bi], i) => {
        const p = edgePoints(NODES[ai], NODES[bi]);
        const accent = i % 2 === 1;
        return (
          <g key={i}>
            <line x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2}
              stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className={accent ? 'text-accent' : ''} />
            <circle cx={p.x1} cy={p.y1} r="2.5" fill="currentColor" className={accent ? 'text-accent' : ''} />
            <circle cx={p.x2} cy={p.y2} r="2.5" fill="currentColor" className={accent ? 'text-accent' : ''} />
          </g>
        );
      })}
      {NODES.map((n, i) => (
        <Node key={n.id} n={n} hero={i === 1} />
      ))}
    </svg>
  );
}

export default function CompareSlider() {
  const rootRef = useRef<HTMLDivElement>(null);
  const handleRef = useRef<HTMLButtonElement>(null);

  const setSplit = useCallback((pct: number) => {
    const root = rootRef.current;
    const handle = handleRef.current;
    if (!root || !handle) return;
    const clamped = Math.max(0, Math.min(100, pct)); // clamp en el único sitio de escritura
    root.style.setProperty('--split', `${clamped}%`);
    handle.setAttribute('aria-valuenow', String(Math.round(clamped)));
    handle.setAttribute('aria-valuetext', `${Math.round(clamped)}% conectado`);
  }, []);

  const pctFromClientX = useCallback((clientX: number) => {
    const root = rootRef.current;
    if (!root) return 50;
    const r = root.getBoundingClientRect();
    return ((clientX - r.left) / r.width) * 100;
  }, []);

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    setSplit(pctFromClientX(e.clientX));
  };
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.buttons !== 1) return;
    setSplit(pctFromClientX(e.clientX));
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const current = Number(handleRef.current?.getAttribute('aria-valuenow') ?? 50);
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { e.preventDefault(); setSplit(current + 2); }
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { e.preventDefault(); setSplit(current - 2); }
    else if (e.key === 'PageUp') { e.preventDefault(); setSplit(current + 10); }
    else if (e.key === 'PageDown') { e.preventDefault(); setSplit(current - 10); }
    else if (e.key === 'Home') { e.preventDefault(); setSplit(0); }
    else if (e.key === 'End') { e.preventDefault(); setSplit(100); }
  };

  return (
    <div>
      <div
        ref={rootRef}
        data-compare
        className="relative aspect-[17/10] overflow-hidden rounded-xl border border-line/60 bg-surface/80 select-none touch-none"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
      >
        {/* Antes: un solo nodo aislado */}
        <div className="absolute inset-0 p-4 text-muted"><Scene mode="single" /></div>
        {/* Después: conectado — recortado por --split, revela nodo a nodo */}
        <div className="compare-after absolute inset-0 p-4 text-ink"><Scene mode="connected" /></div>
        <span aria-hidden className="absolute left-3 top-3 text-[11px] font-bold uppercase tracking-wider text-faint">Un nodo solo</span>
        <span aria-hidden className="absolute right-3 top-3 text-[11px] font-bold uppercase tracking-wider text-accent-ink">Conectado a 4</span>
        <button
          ref={handleRef}
          type="button"
          role="slider"
          aria-label="Comparar un nodo aislado con el mismo nodo conectado a otros cuatro conceptos"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={50}
          aria-valuetext="50% conectado"
          onKeyDown={onKeyDown}
          className="compare-handle absolute top-0 bottom-0 w-8 -translate-x-1/2 cursor-ew-resize bg-transparent focus-visible:outline-none"
          style={{ left: 'var(--split, 50%)' }}
        >
          <span aria-hidden className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 bg-accent" />
          <span aria-hidden className="absolute top-1/2 left-1/2 flex h-8 w-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-accent text-on-accent shadow-glow text-sm font-bold">⇔</span>
        </button>
      </div>
      <p className="text-center text-xs text-faint mt-2">Arrastrá o usá las flechas del teclado. Cada línea es una relación documentada en el vault.</p>
    </div>
  );
}
