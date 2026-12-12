/**
 * Comparador antes/después con el estado en UNA variable CSS (skill
 * css-var-as-component-state): JS escribe --split, el CSS renderiza
 * (clip-path + posición del handle) y ARIA espeja el mismo valor.
 * Adaptación ikm del slider de PagX: notas aisladas ↔ conectadas.
 */
import { useCallback, useRef } from 'react';

const NODES = [
  { id: 'HTTP', x: 70, y: 55 },
  { id: 'TCP', x: 165, y: 95 },
  { id: 'DNS', x: 265, y: 55 },
  { id: 'IP', x: 120, y: 150 },
  { id: 'TLS', x: 245, y: 150 },
];
const LINKS: Array<[number, number]> = [[0, 1], [1, 2], [1, 3], [1, 4], [0, 3]];

function Scene({ connected }: { connected: boolean }) {
  return (
    <svg viewBox="0 0 340 200" className="w-full h-full" role="img" aria-label={connected ? 'Conceptos conectados por relaciones' : 'Conceptos aislados, sin conexiones'}>
      {connected && LINKS.map(([a, b], i) => (
        <line key={i} x1={NODES[a].x} y1={NODES[a].y} x2={NODES[b].x} y2={NODES[b].y}
          stroke="currentColor" strokeWidth="1.5" className={i % 2 ? 'text-accent' : ''} />
      ))}
      {!connected && LINKS.map(([a, b], i) => (
        <line key={i} x1={NODES[a].x} y1={NODES[a].y} x2={NODES[b].x} y2={NODES[b].y}
          stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" opacity="0.25" />
      ))}
      {NODES.map((n, i) => (
        <g key={n.id}>
          <circle cx={n.x} cy={n.y} r={i === 1 ? 30 : 24} fill="none" stroke="currentColor" strokeWidth="1.5"
            className={i === 1 ? 'text-accent' : ''} />
          <text x={n.x} y={n.y + 4} textAnchor="middle" fontSize="12" fill="currentColor">{n.id}</text>
        </g>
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
    handle.setAttribute('aria-valuetext', `${Math.round(clamped)}% conectadas`);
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
        {/* Antes (aisladas) */}
        <div className="absolute inset-0 p-4 text-muted"><Scene connected={false} /></div>
        {/* Después (conectadas): recortado por --split */}
        <div className="compare-after absolute inset-0 p-4 text-ink"><Scene connected={true} /></div>
        <span aria-hidden className="absolute left-3 top-3 text-[11px] font-bold uppercase tracking-wider text-faint">Aisladas</span>
        <span aria-hidden className="absolute right-3 top-3 text-[11px] font-bold uppercase tracking-wider text-accent-ink">Conectadas</span>
        <button
          ref={handleRef}
          type="button"
          role="slider"
          aria-label="Comparar notas aisladas y conectadas"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={63}
          aria-valuetext="63% conectadas"
          onKeyDown={onKeyDown}
          className="compare-handle absolute top-0 bottom-0 w-8 -translate-x-1/2 cursor-ew-resize bg-transparent focus-visible:outline-none"
          style={{ left: 'var(--split, 63%)' }}
        >
          <span aria-hidden className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 bg-accent" />
          <span aria-hidden className="absolute top-1/2 left-1/2 flex h-8 w-8 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-accent text-on-accent shadow-glow text-sm font-bold">⇔</span>
        </button>
      </div>
      <p className="text-center text-xs text-faint mt-2">Arrastrá o usá las flechas del teclado. Cada línea es una relación documentada en el vault.</p>
    </div>
  );
}
