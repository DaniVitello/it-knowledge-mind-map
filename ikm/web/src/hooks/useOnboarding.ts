/** Onboarding de primera visita (§3.2): visible solo si la clave
 * `ikm-onboarding-v1` no está en localStorage; al cerrar se escribe
 * `dismissed` y no vuelve a aparecer. */
import { useCallback, useState } from 'react';

export const ONBOARDING_KEY = 'ikm-onboarding-v1';

export function useOnboarding() {
  const [visible, setVisible] = useState<boolean>(() => {
    try {
      return localStorage.getItem(ONBOARDING_KEY) === null;
    } catch {
      return false;
    }
  });

  const dismiss = useCallback(() => {
    try {
      localStorage.setItem(ONBOARDING_KEY, 'dismissed');
    } catch {
      // Sin storage escribible: igual se cierra en esta sesión.
    }
    setVisible(false);
  }, []);

  return { visible, dismiss };
}
