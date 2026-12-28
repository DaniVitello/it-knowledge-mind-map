import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Privacy from '../routes/Privacy';
import NotFound from '../routes/NotFound';
import JourneyRecord from '../routes/JourneyRecord';

describe('static views without the release context', () => {
  it('Privacy renders the key sections', () => {
    render(<MemoryRouter><Privacy /></MemoryRouter>);
    expect(screen.getByText('Sin cuentas, sin tracking')).toBeInTheDocument();
    expect(screen.getByText(/IndexedDB/)).toBeInTheDocument();
    // Visitors must know who receives what they write (project-planner.md, S13).
    expect(document.body).toHaveTextContent(/Groq.*Google/);
  });

  it('NotFound offers going back home', () => {
    render(<MemoryRouter><NotFound /></MemoryRouter>);
    expect(screen.getByText('Esta ruta no existe')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Volver al inicio' })).toHaveAttribute('href', '/');
  });

  it('JourneyRecord does not make up content for a nonexistent uid', () => {
    render(
      <MemoryRouter initialEntries={['/journey/r/j_x/nope']}>
        <JourneyRecord />
      </MemoryRouter>,
    );
    expect(screen.getByText('Registro no disponible')).toBeInTheDocument();
  });
});