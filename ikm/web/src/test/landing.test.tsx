import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Landing from '../routes/Landing';

describe('Landing', () => {
  afterEach(cleanup);

  it('renderiza sin contexto de release (contenido estático)', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'IT Knowledge Map' })).toBeInTheDocument();
  });

  it('ofrece los CTAs a /concepts y /graph', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link', { name: 'Explorar el mapa' })).toHaveAttribute('href', '/concepts');
    expect(screen.getByRole('link', { name: 'Ver el grafo' })).toHaveAttribute('href', '/graph');
  });
});
