import { beforeEach, describe, expect, it } from 'vitest';
import { applyReview, dueUids, emptyProgress, knownUids, loadProgress, setKnown, updateProgress } from './progress';

const DAY = 86_400_000;

describe('progreso', () => {
  beforeEach(() => localStorage.clear());

  it('un buen repaso lo da por sabido y espacia el siguiente cada vez más', () => {
    let p = applyReview(emptyProgress(), 'c_1', 1, 0);
    expect(p.concepts.c_1).toMatchObject({ status: 'known', due: 3 * DAY });
    p = applyReview(p, 'c_1', 0.9, 0);
    expect(p.concepts.c_1.due).toBe(7 * DAY);
  });
  it('un repaso flojo vuelve a "en curso" y toca mañana', () => {
    const p = applyReview(applyReview(emptyProgress(), 'c_1', 1, 0), 'c_1', 0.4, 0);
    expect(p.concepts.c_1).toMatchObject({ status: 'learning', box: 0, due: DAY });
    expect(knownUids(p).size).toBe(0);
  });
  it('lista lo vencido, primero lo más atrasado', () => {
    let p = applyReview(emptyProgress(), 'c_1', 1, DAY);
    p = applyReview(p, 'c_2', 0, 0);
    expect(dueUids(p, 2 * DAY)).toEqual(['c_2']);
    expect(dueUids(p, 9 * DAY)).toEqual(['c_2', 'c_1']);
  });
  it('marcar y desmarcar a mano', () => {
    const p = setKnown(emptyProgress(), 'c_1', true, 0);
    expect([...knownUids(p)]).toEqual(['c_1']);
    expect(setKnown(p, 'c_1', false, 0).concepts).toEqual({});
  });
  it('persiste, y un dato corrupto no rompe el sitio', () => {
    updateProgress((p) => setKnown(p, 'c_1', true, 0));
    expect(knownUids(loadProgress()).has('c_1')).toBe(true);
    localStorage.setItem('ikm-progress', '{roto');
    expect(loadProgress()).toEqual(emptyProgress());
    localStorage.setItem('ikm-progress', JSON.stringify({ version: 1, concepts: { c_1: 'x', c_2: { status: 'known', box: 1, due: 5, at: 1 } } }));
    expect(Object.keys(loadProgress().concepts)).toEqual(['c_2']);
  });
});
