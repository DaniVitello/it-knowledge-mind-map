/** First-visit onboarding (§3.2): visible only if the key `ikm-onboarding-v1` is
 * not in localStorage; on close `dismissed` is written and it does not appear
 * again. */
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
      // Without writable storage: it still closes for this session.
    }
    setVisible(false);
  }, []);

  return { visible, dismiss };
}
