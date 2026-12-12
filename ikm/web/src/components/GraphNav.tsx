/** Controlador de navegación del grafo (§5.2): overlay inferior derecho con
 * zoom +/- , paneo direccional (hold-to-repeat) y encuadre.
 * Ambos renderers (2D y 3D) exponen la misma interfaz vía forwardRef.
 *
 * Semántica de `pan(dx, dy)`: traslada el contenido dx/dy px en pantalla
 * (igual que arrastrar el fondo), consistente con el teclado de GraphCanvas:
 * "hacia arriba" = pan(0, +paso) — la cámara sube y el contenido baja.
 */
import { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Maximize, Minus, Plus, SlidersHorizontal, X } from 'lucide-react';

export interface GraphNavControls {
  zoomIn: () => void;
  zoomOut: () => void;
  pan: (dx: number, dy: number) => void;
  fit: () => void;
}

export const PAN_STEP = 48;
const HOLD_DELAY_MS = 250;
const HOLD_REPEAT_MS = 60;

interface PanButtonDef {
  key: string;
  label: string;
  icon: typeof ChevronUp;
  dx: number;
  dy: number;
}

const PAN_BUTTONS: PanButtonDef[] = [
  { key: 'up', label: 'Desplazar vista hacia arriba', icon: ChevronUp, dx: 0, dy: PAN_STEP },
  { key: 'left', label: 'Desplazar vista a la izquierda', icon: ChevronLeft, dx: PAN_STEP, dy: 0 },
  { key: 'right', label: 'Desplazar vista a la derecha', icon: ChevronRight, dx: -PAN_STEP, dy: 0 },
  { key: 'down', label: 'Desplazar vista hacia abajo', icon: ChevronDown, dx: 0, dy: -PAN_STEP },
];

export default function GraphNav({ controls, className = '', defaultOpen = true }: { controls: GraphNavControls | null; className?: string; defaultOpen?: boolean }) {
  // Colapsable: en mobile arranca cerrada (GraphPage pasa defaultOpen=false)
  // para no tapar el grafo; el botón «Abrir botonera» la despliega.
  const [open, setOpen] = useState(defaultOpen);
  const holdTimer = useRef<number | null>(null);
  const repeatTimer = useRef<number | null>(null);

  const stopHold = () => {
    if (holdTimer.current !== null) window.clearTimeout(holdTimer.current);
    if (repeatTimer.current !== null) window.clearInterval(repeatTimer.current);
    holdTimer.current = null;
    repeatTimer.current = null;
  };

  useEffect(() => stopHold, []);

  const startHold = (dx: number, dy: number) => {
    stopHold();
    holdTimer.current = window.setTimeout(() => {
      repeatTimer.current = window.setInterval(() => controls?.pan(dx, dy), HOLD_REPEAT_MS);
    }, HOLD_DELAY_MS);
  };

  const btnClass =
    'btn-ghost !p-1.5 !bg-surface/90 backdrop-blur disabled:opacity-40 disabled:cursor-not-allowed';

  if (!open) {
    return (
      <div className={`absolute right-3 bottom-3 z-20 ${className}`}>
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-expanded={false}
          className="btn-ghost !rounded-full !px-3 !py-2 !bg-surface/90 backdrop-blur text-xs font-medium inline-flex items-center gap-1.5"
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden /> Abrir botonera
        </button>
      </div>
    );
  }

  return (
    <div
      className={`absolute right-3 bottom-3 z-20 flex flex-col items-center gap-1 panel !rounded-xl p-1 ${className}`}
      role="group"
      aria-label="Navegación del grafo"
    >
      <button
        type="button"
        onClick={() => { stopHold(); setOpen(false); }}
        aria-expanded={true}
        aria-label="Cerrar botonera"
        className="btn-ghost !px-2 !py-1 !bg-surface/90 backdrop-blur text-[10px] font-medium inline-flex items-center gap-1"
      >
        <X className="h-3.5 w-3.5" aria-hidden /> Cerrar
      </button>
      <button type="button" className={btnClass} disabled={!controls}
        aria-label="Acercar" onClick={() => controls?.zoomIn()}>
        <Plus className="h-4 w-4" aria-hidden />
      </button>
      <button type="button" className={btnClass} disabled={!controls}
        aria-label="Alejar" onClick={() => controls?.zoomOut()}>
        <Minus className="h-4 w-4" aria-hidden />
      </button>

      <div className="grid grid-cols-3 gap-0.5" role="group" aria-label="Desplazar vista">
        <span />
        {PAN_BUTTONS.filter((b) => b.key === 'up').map((b) => (
          <PanButton key={b.key} def={b} className={btnClass} disabled={!controls}
            onClick={() => controls?.pan(b.dx, b.dy)} onHoldStart={() => startHold(b.dx, b.dy)} onHoldStop={stopHold} />
        ))}
        <span />
        {PAN_BUTTONS.filter((b) => b.key === 'left').map((b) => (
          <PanButton key={b.key} def={b} className={btnClass} disabled={!controls}
            onClick={() => controls?.pan(b.dx, b.dy)} onHoldStart={() => startHold(b.dx, b.dy)} onHoldStop={stopHold} />
        ))}
        {PAN_BUTTONS.filter((b) => b.key === 'down').map((b) => (
          <PanButton key={b.key} def={b} className={btnClass} disabled={!controls}
            onClick={() => controls?.pan(b.dx, b.dy)} onHoldStart={() => startHold(b.dx, b.dy)} onHoldStop={stopHold} />
        ))}
        {PAN_BUTTONS.filter((b) => b.key === 'right').map((b) => (
          <PanButton key={b.key} def={b} className={btnClass} disabled={!controls}
            onClick={() => controls?.pan(b.dx, b.dy)} onHoldStart={() => startHold(b.dx, b.dy)} onHoldStop={stopHold} />
        ))}
      </div>

      <button type="button" className={btnClass} disabled={!controls}
        aria-label="Encuadrar grafo" onClick={() => controls?.fit()}>
        <Maximize className="h-4 w-4" aria-hidden />
      </button>
    </div>
  );
}

function PanButton({ def, className, disabled, onClick, onHoldStart, onHoldStop }: {
  def: PanButtonDef;
  className: string;
  disabled: boolean;
  onClick: () => void;
  onHoldStart: () => void;
  onHoldStop: () => void;
}) {
  const Icon = def.icon;
  return (
    <button
      type="button"
      className={className}
      disabled={disabled}
      aria-label={def.label}
      onClick={onClick}
      onPointerDown={onHoldStart}
      onPointerUp={onHoldStop}
      onPointerLeave={onHoldStop}
      onPointerCancel={onHoldStop}
    >
      <Icon className="h-4 w-4" aria-hidden />
    </button>
  );
}
