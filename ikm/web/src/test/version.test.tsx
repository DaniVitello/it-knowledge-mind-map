import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import pkg from '../../package.json';
import Shell from '../components/layout/Shell';
import Landing from '../routes/Landing';

const { release } = vi.hoisted(() => ({ release: { areas: [], bootstrap: { concepts: [] } } }));
vi.mock('../lib/release', () => ({ useRelease: () => release }));
vi.mock('../components/features/CommandPalette', () => ({ default: () => null }));
vi.mock('../components/features/Onboarding', () => ({ default: () => null }));

const label = `v ${pkg.version}`;
afterEach(cleanup);

it('the landing shows the version of the package in its footer', () => {
  render(<MemoryRouter><Landing /></MemoryRouter>);
  expect(within(screen.getByRole('contentinfo')).getByText(label)).toBeInTheDocument();
});

it('the sidebar of the app shows the same version', () => {
  render(<MemoryRouter><Shell /></MemoryRouter>);
  expect(within(screen.getByRole('complementary')).getByText(label)).toBeInTheDocument();
});
