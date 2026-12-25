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
  it('a wikilink opens the concept of the area it names, even if the title repeats', () => {
    show('[[10 - Project Management/12 - Requirements|Requisitos]]');
    expect(screen.getByRole('link', { name: 'Requisitos' })).toHaveAttribute('href', '/kb/c/c_pj/requirements');
  });
  it('a wikilink without a target does not look like a link', () => {
    show('[[No Existe]]');
    expect(screen.queryByRole('link')).toBeNull();
  });
  it('still discards dangerous schemes and keeps normal links', () => {
    show('[malo](javascript:alert(1)) [bueno](https://example.com)');
    expect(screen.getByText('malo').getAttribute('href')).toBeFalsy();
    expect(screen.getByRole('link', { name: 'bueno' })).toHaveAttribute('href', 'https://example.com');
  });
});
