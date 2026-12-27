/** Onboarding dialog (3 steps, first visit to an app route).
 * Esc or `Saltar` close it; any closing persists in localStorage.
 * Focus enters the dialog on open and returns to the previous element on close. */
import { useEffect, useRef, useState } from 'react';
import { ListChecks, MessageSquare, Network } from 'lucide-react';
import { useOnboarding } from '../../hooks/useOnboarding';
import { useGsapEntrance } from '../../hooks/useGsapEntrance';

const STEPS = [
  {
    icon: ListChecks,
    title: 'De un proyecto a un plan',
    text: 'En «Mi plan» se describe un proyecto y el mapa responde con tareas en orden y los conceptos que pide cada una.',
  },
  {
    icon: Network,
    title: 'Seguir las conexiones',
    text: 'El grafo muestra por qué se relacionan los conceptos.',
  },
  {
    icon: MessageSquare,
    title: 'Preguntar al chat',
    text: 'El chat responde desde las notas del vault y muestra de dónde sale cada respuesta.',
  },
];

export default function Onboarding() {
  const { visible, dismiss } = useOnboarding();
  const [step, setStep] = useState(0);
  const dialogRef = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef<HTMLElement | null>(null);
  const backdropRef = useGsapEntrance<HTMLDivElement>([visible], { autoAlpha: 0, duration: 0.15, enabled: visible });
  useGsapEntrance<HTMLDivElement>([visible], { y: 8, duration: 0.18, enabled: visible }, dialogRef);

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
    <div className="fixed inset-0 z-[70] flex items-center justify-center px-4">
      <div ref={backdropRef} className="absolute inset-0 bg-black/50" aria-hidden />
      <div
        ref={dialogRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-title"
        className="relative w-full max-w-sm panel shadow-panel p-6 outline-none"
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
      </div>
    </div>
  );
}
