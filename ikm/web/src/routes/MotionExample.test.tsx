import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import MotionExample from './MotionExample';

describe('MotionExample', () => {
  afterEach(cleanup);

  it('renderiza el hero, las secciones y el comparador sin contexto de release', () => {
    render(
      <MemoryRouter>
        <MotionExample />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/tus notas, conectadas/i)).toBeInTheDocument();
    expect(screen.getByRole('slider')).toBeInTheDocument();
    expect(screen.getByText(/gates de tu dispositivo/i)).toBeInTheDocument();
  });
});
