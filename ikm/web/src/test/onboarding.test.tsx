import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import Onboarding from '../components/features/Onboarding';
import { ONBOARDING_KEY } from '../hooks/useOnboarding';

// jsdom without a URL does not expose localStorage: in-memory stub only for this file.
function memoryStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, String(v)),
    removeItem: (k: string) => void data.delete(k),
    clear: () => data.clear(),
    key: (i: number) => [...data.keys()][i] ?? null,
    get length() { return data.size; },
  };
}

describe('Onboarding', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage());
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('is shown when the storage is empty', () => {
    render(<Onboarding />);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText('De un proyecto a un plan')).toBeInTheDocument();
  });

  it('is not shown when the key is already saved', () => {
    localStorage.setItem(ONBOARDING_KEY, 'dismissed');
    render(<Onboarding />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Saltar writes the key and closes the dialog', () => {
    render(<Onboarding />);
    fireEvent.click(screen.getByRole('button', { name: 'Saltar' }));
    expect(localStorage.getItem(ONBOARDING_KEY)).toBe('dismissed');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Esc also closes and writes the key', () => {
    render(<Onboarding />);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(localStorage.getItem(ONBOARDING_KEY)).toBe('dismissed');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
