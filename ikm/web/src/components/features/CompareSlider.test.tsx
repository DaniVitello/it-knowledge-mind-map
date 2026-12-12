import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import CompareSlider from './CompareSlider';

describe('CompareSlider', () => {
  afterEach(cleanup);

  it('expone un slider accesible con valor inicial 50', () => {
    render(<CompareSlider />);
    const slider = screen.getByRole('slider', { name: /comparar un nodo aislado/i });
    expect(slider).toHaveAttribute('aria-valuemin', '0');
    expect(slider).toHaveAttribute('aria-valuemax', '100');
    expect(slider).toHaveAttribute('aria-valuenow', '50');
  });

  it('antes: un solo nodo (TCP); los demás conceptos solo existen en la capa conectada', () => {
    const { container } = render(<CompareSlider />);
    const layers = container.querySelectorAll('svg');
    expect(layers).toHaveLength(2);
    const single = layers[0].textContent ?? '';
    const connected = layers[1].textContent ?? '';
    expect(single).toContain('TCP');
    expect(single).not.toContain('HTTP');
    expect(single).not.toContain('DNS');
    expect(connected).toContain('HTTP');
    expect(connected).toContain('DNS');
    expect(connected).toContain('IP');
    expect(connected).toContain('TLS');
  });

  it('las flechas mueven --split y aria-valuenow en el mismo gesto', () => {
    const { container } = render(<CompareSlider />);
    const slider = screen.getByRole('slider');
    const root = container.querySelector('[data-compare]') as HTMLElement;

    fireEvent.keyDown(slider, { key: 'ArrowRight' });
    expect(slider).toHaveAttribute('aria-valuenow', '52');
    expect(root.style.getPropertyValue('--split')).toBe('52%');

    fireEvent.keyDown(slider, { key: 'End' });
    expect(slider).toHaveAttribute('aria-valuenow', '100');
    expect(root.style.getPropertyValue('--split')).toBe('100%');

    fireEvent.keyDown(slider, { key: 'Home' });
    expect(slider).toHaveAttribute('aria-valuenow', '0');
    expect(slider).toHaveAttribute('aria-valuetext', '0% conectado');
  });
});
