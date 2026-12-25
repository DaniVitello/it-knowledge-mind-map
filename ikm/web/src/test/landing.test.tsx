import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Landing from '../routes/Landing';

describe('Landing', () => {
  afterEach(cleanup);

  it('renders without the release context (static content)', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'IT Knowledge Map' })).toBeInTheDocument();
  });

  it('offers the CTAs to /concepts and /graph', () => {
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

  it('conversion audit: primary CTA repeated with the same label and target', () => {
    render(
      <MemoryRouter>
        <Landing />
      </MemoryRouter>,
    );
    const primaryLinks = screen.getAllByRole('link', { name: 'Explorar el mapa' });
    expect(primaryLinks.length).toBeGreaterThanOrEqual(2);
    for (const a of primaryLinks) expect(a).toHaveAttribute('href', '/concepts');
    // Microcopy of the conversion unit, repeated verbatim (hero + closing).
    expect(screen.getAllByText('Gratis · Sin cuenta · Sin backend para navegar').length).toBeGreaterThanOrEqual(2);
  });

  it('proof with real numbers and FAQ visible without JS', () => {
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
