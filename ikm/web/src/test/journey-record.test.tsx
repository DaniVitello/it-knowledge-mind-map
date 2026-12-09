import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import JourneyRecord, { JourneyRecordView } from '../routes/JourneyRecord';
import { journeyRecordFixture } from './fixtures/journey-record';

describe('JourneyRecordView', () => {
  it('muestra los campos del registro fixture', () => {
    render(
      <MemoryRouter>
        <JourneyRecordView record={journeyRecordFixture} />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: 'Registro fixture de prueba' })).toBeInTheDocument();
    expect(screen.getByText('Proyecto')).toBeInTheDocument();
    expect(screen.getByText(/2026-01-15/)).toBeInTheDocument();
    expect(screen.getByText(/documentado/)).toBeInTheDocument();
    expect(screen.getByText('Descripción del registro fixture.')).toBeInTheDocument();
    expect(screen.getByText('Decisión fixture uno')).toBeInTheDocument();
    expect(screen.getByText('Resultado fixture')).toBeInTheDocument();
    expect(screen.getByText('TypeScript')).toBeInTheDocument();
    // Evidencia: placeholder con el uid, sin enlace inventado.
    expect(screen.getByText('e_FIXTURE001')).toBeInTheDocument();
    // Conceptos enlazados: link a la ficha (el slug se canonicaliza al abrir).
    expect(screen.getByRole('link', { name: /c_FIXTURE001/ })).toHaveAttribute(
      'href', '/kb/c/c_FIXTURE001/c_FIXTURE001',
    );
  });
});

describe('JourneyRecord (ruta)', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('sin records.json (404) mantiene el estado vacío honesto', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: false, status: 404, json: async () => ({}),
    })));
    render(
      <MemoryRouter initialEntries={['/journey/r/j_nope/nope']}>
        <JourneyRecord />
      </MemoryRouter>,
    );
    expect(await screen.findByText('Registro no disponible')).toBeInTheDocument();
  });
});
