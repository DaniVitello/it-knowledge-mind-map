import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import CompareSlider from './CompareSlider';

describe('CompareSlider', () => {
  afterEach(cleanup);

  it('expone un slider accesible con valor inicial 63', () => {
    render(<CompareSlider />);
    const slider = screen.getByRole('slider', { name: /comparar notas aisladas/i });
    expect(slider).toHaveAttribute('aria-valuemin', '0');
    expect(slider).toHaveAttribute('aria-valuemax', '100');
    expect(slider).toHaveAttribute('aria-valuenow', '63');
  });

  it('las flechas mueven --split y aria-valuenow en el mismo gesto', () => {
    const { container } = render(<CompareSlider />);
    const slider = screen.getByRole('slider');
    const root = container.querySelector('[data-compare]') as HTMLElement;

    fireEvent.keyDown(slider, { key: 'ArrowRight' });
    expect(slider).toHaveAttribute('aria-valuenow', '65');
    expect(root.style.getPropertyValue('--split')).toBe('65%');

    fireEvent.keyDown(slider, { key: 'End' });
    expect(slider).toHaveAttribute('aria-valuenow', '100');
    expect(root.style.getPropertyValue('--split')).toBe('100%');

    fireEvent.keyDown(slider, { key: 'Home' });
    expect(slider).toHaveAttribute('aria-valuenow', '0');
    expect(slider).toHaveAttribute('aria-valuetext', '0% conectadas');
  });
});
