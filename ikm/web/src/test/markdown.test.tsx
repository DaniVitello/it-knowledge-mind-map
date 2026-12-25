import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
vi.mock('../lib/release', () => {
  const concepts = [
    { uid: 'c_pm', slug: 'requirements', title: 'Requirements', area_uid: 'product-management' },
    { uid: 'c_pj', slug: 'requirements', title: 'Requirements', area_uid: 'project-management' },
  ];
  const data = { bootstrap: { concepts }, areas: [{ uid: 'product-management', name: 'Product Management' }, { uid: 'project-management', name: 'Project Management' }] };
  return { useRelease: () => data };
});
import Markdown from '../components/ui/Markdown';
const show = (text: string) => render(<MemoryRouter><Markdown text={text} /></MemoryRouter>);

describe('Markdown', () => {
  afterEach(cleanup);
  it('un wikilink abre el concepto del área que nombra, aunque el título se repita', () => {
    show('[[10 - Project Management/12 - Requirements|Requisitos]]');
    expect(screen.getByRole('link', { name: 'Requisitos' })).toHaveAttribute('href', '/kb/c/c_pj/requirements');
  });
  it('un wikilink sin destino no parece un link', () => {
    show('[[No Existe]]');
    expect(screen.queryByRole('link')).toBeNull();
  });
  it('sigue descartando esquemas peligrosos y conserva los links normales', () => {
    show('[malo](javascript:alert(1)) [bueno](https://example.com)');
    expect(screen.getByText('malo').getAttribute('href')).toBeFalsy();
    expect(screen.getByRole('link', { name: 'bueno' })).toHaveAttribute('href', 'https://example.com');
  });
});
