/** Diálogo de onboarding (3 pasos, primera visita a una ruta de la app).
 * Esc o `Saltar` cierran; cualquier cierre persiste en localStorage.
 * El foco entra al diálogo al abrir y vuelve al elemento previo al cerrar. */
import { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { FolderTree, MessageSquare, Network } from 'lucide-react';
import { useOnboarding } from '../../hooks/useOnboarding';

const STEPS = [
  {
    icon: FolderTree,
    title: 'Explore by area',
    text: 'El árbol lateral agrupa los conceptos en 10 áreas: empezá por la tuya.',
  },
  {
    icon: Network,
    title: 'Follow the connections',
    text: 'El grafo muestra por qué los conceptos se relacionan, no solo que se relacionan.',
  },
  {
    icon: MessageSquare,
    title: 'Ask the chat',
    text: 'El chat responde desde las notas del vault y muestra la procedencia de cada respuesta.',
  },
];

export default function Onboarding() {
  const { visible, dismiss } = useOnboarding();
  const [step, setStep] = useState(0);
  const dialogRef = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef<HTMLElement | null>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    if (!visible) return;
    restoreFocus.current = document.activeElement as HTMLElement | null;
    dialogRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') dismiss();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      restoreFocus.current?.focus?.();
    };
  }, [visible, dismiss]);

  if (!visible) return null;

  const { icon: Icon, title, text } = STEPS[step];
  const last = step === STEPS.length - 1;

  return (
    <motion.div
      className="fixed inset-0 z-[70] flex items-center justify-center px-4"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: reducedMotion ? 0 : 0.15 }}
    >
      <div className="absolute inset-0 bg-black/50" aria-hidden />
      <motion.div
        ref={dialogRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-title"
        className="relative w-full max-w-sm panel shadow-panel p-6 outline-none"
        initial={reducedMotion ? false : { opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: reducedMotion ? 0 : 0.18, ease: 'easeOut' }}
      >
        <Icon className="h-8 w-8 text-accent-ink mb-3" aria-hidden />
        <h2 id="onboarding-title" className="font-semibold text-lg mb-1.5">{title}</h2>
        <p className="text-sm text-muted leading-relaxed mb-5">{text}</p>

        <p className="text-[11px] text-faint mb-4" aria-label={`Paso ${step + 1} de ${STEPS.length}`}>
          {step + 1} de {STEPS.length}
        </p>

        <div className="flex items-center gap-2">
          <button className="btn-ghost" onClick={dismiss}>
            Saltar
          </button>
          <span className="flex-1" />
          {last ? (
            <button className="btn-primary" onClick={dismiss}>
              Empezar
            </button>
          ) : (
            <button className="btn-primary" onClick={() => setStep((s) => s + 1)}>
              Siguiente
            </button>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
