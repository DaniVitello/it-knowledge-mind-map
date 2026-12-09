import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import Onboarding from '../components/features/Onboarding';
import { ONBOARDING_KEY } from '../hooks/useOnboarding';

// jsdom sin URL no expone localStorage: stub en memoria solo para este archivo.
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

  it('se muestra cuando el storage está vacío', () => {
    render(<Onboarding />);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText('Explore by area')).toBeInTheDocument();
  });

  it('no se muestra cuando la clave ya está guardada', () => {
    localStorage.setItem(ONBOARDING_KEY, 'dismissed');
    render(<Onboarding />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Saltar escribe la clave y cierra el diálogo', () => {
    render(<Onboarding />);
    fireEvent.click(screen.getByRole('button', { name: 'Saltar' }));
    expect(localStorage.getItem(ONBOARDING_KEY)).toBe('dismissed');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Esc también cierra y escribe la clave', () => {
    render(<Onboarding />);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(localStorage.getItem(ONBOARDING_KEY)).toBe('dismissed');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
