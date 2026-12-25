import { readFileSync } from 'node:fs';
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
    expect(screen.getAllByRole('link', { name: 'Explorar el mapa' })[0]).toHaveAttribute('href', '/concepts');
    for (const a of screen.getAllByRole('link', { name: /grafo/ })) {
      expect(a).toHaveAttribute('href', '/graph');
    }
  });

  it('auditoría de conversión: CTA primaria repetida con misma etiqueta y destino', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    const primarios = screen.getAllByRole('link', { name: 'Explorar el mapa' });
    expect(primarios.length).toBeGreaterThanOrEqual(2);
    for (const a of primarios) expect(a).toHaveAttribute('href', '/concepts');
    // Microcopy de la unidad de conversión, repetida verbatim (hero + cierre).
    expect(screen.getAllByText('Gratis · Sin cuenta · Sin backend para navegar').length).toBeGreaterThanOrEqual(2);
  });

  it('prueba con números reales y FAQ visible sin JS', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    const { counts } = JSON.parse(readFileSync('public/release/manifest.json', 'utf-8'));
    expect(screen.getByText(String(counts.relations))).toBeInTheDocument();
    expect(document.body.textContent).toContain(`${counts.concepts} conceptos · ${counts.relations} relaciones · ${counts.areas} áreas`);
    expect(screen.getByText('¿El chat inventa respuestas?')).toBeInTheDocument();
    expect(screen.getByText(/responde desde las notas/)).toBeInTheDocument();
  });
});
