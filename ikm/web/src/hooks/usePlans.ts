import { useSyncExternalStore } from 'react';
import { loadPlans, subscribePlans } from '../state/plans';

export function usePlans() {
  return useSyncExternalStore(subscribePlans, loadPlans);
}
