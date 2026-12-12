import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import GraphNav, { PAN_STEP, type GraphNavControls } from '../components/GraphNav';

function makeControls(): GraphNavControls {
  return {
    zoomIn: vi.fn(),
    zoomOut: vi.fn(),
    pan: vi.fn(),
    fit: vi.fn(),
  };
}

describe('GraphNav (§5.2)', () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it('cada botón llama a su callback', () => {
    const controls = makeControls();
    render(<GraphNav controls={controls} />);

    fireEvent.click(screen.getByRole('button', { name: 'Acercar' }));
    expect(controls.zoomIn).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Alejar' }));
    expect(controls.zoomOut).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Encuadrar grafo' }));
    expect(controls.fit).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Desplazar vista hacia arriba' }));
    expect(controls.pan).toHaveBeenCalledWith(0, PAN_STEP);
  });

  it('mantener presionado el paneo repite tras ~250 ms y para al soltar', () => {
    vi.useFakeTimers();
    const controls = makeControls();
    render(<GraphNav controls={controls} />);

    const btn = screen.getByRole('button', { name: 'Desplazar vista a la derecha' });
    fireEvent.pointerDown(btn);
    expect(controls.pan).not.toHaveBeenCalled();

    vi.advanceTimersByTime(250);
    vi.advanceTimersByTime(60 * 3);
    const during = vi.mocked(controls.pan).mock.calls.length;
    expect(during).toBeGreaterThanOrEqual(3);
    expect(controls.pan).toHaveBeenCalledWith(-PAN_STEP, 0);

    fireEvent.pointerUp(btn);
    vi.advanceTimersByTime(600);
    expect(vi.mocked(controls.pan).mock.calls.length).toBe(during);
  });

  it('con defaultOpen=false arranca cerrada: «Abrir botonera» la despliega y «Cerrar botonera» la vuelve a cerrar', () => {
    render(<GraphNav controls={makeControls()} defaultOpen={false} />);
    expect(screen.queryByRole('button', { name: 'Acercar' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Abrir botonera' }));
    expect(screen.getByRole('button', { name: 'Acercar' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Cerrar botonera' }));
    expect(screen.queryByRole('button', { name: 'Acercar' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Abrir botonera' })).toBeInTheDocument();
  });

  it('sin controles, los botones quedan deshabilitados', () => {
    render(<GraphNav controls={null} />);
    expect(screen.getByRole('button', { name: 'Acercar' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Desplazar vista hacia arriba' })).toBeDisabled();
  });
});
