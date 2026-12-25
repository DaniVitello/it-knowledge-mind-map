import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Journey from '../routes/Journey';

vi.mock('../hooks/useExploration', () => ({ useRecordView: () => {} }));

describe('Interactive Journey', () => {
  it('shows three journeys and navigates step by step', async () => {
    render(
      <MemoryRouter>
        <Journey />
      </MemoryRouter>,
    );

    expect(screen.getAllByRole('tab')).toHaveLength(3);
    expect(screen.getByText('Un vault, no una idea')).toBeInTheDocument();
    expect(screen.getByText('Paso 1 de 6')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Siguiente/ }));
    expect(await screen.findByText('El primer pipeline', {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByText('Paso 2 de 6')).toBeInTheDocument();

    const stepper = screen.getByLabelText(/Journey 1: Del vault al mapa/);
    fireEvent.keyDown(stepper, { key: 'ArrowLeft' });
    expect(await screen.findByText('Un vault, no una idea', {}, { timeout: 2000 })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Journey 3/ }));
    expect(await screen.findByText('Publicar primero', {}, { timeout: 2000 })).toBeInTheDocument();
    expect(screen.getByText('Paso 1 de 6')).toBeInTheDocument();
  });
});
