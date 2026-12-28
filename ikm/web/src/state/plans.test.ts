import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Plan } from '../lib/plan';
import { addPlan, loadPlans, removePlan, subscribePlans, updatePlan } from './plans';

const plan = (id: string): Plan => ({
  id, goal: `goal ${id}`, createdAt: 1, gaps: [],
  tasks: [{ id: 't1', title: 'one', doneWhen: 'works', why: '', concepts: ['c1'], needs: [], status: 'todo' }],
});

describe('saved plans', () => {
  beforeEach(() => localStorage.clear());

  it('a new plan is added first and never replaces the saved ones', () => {
    addPlan(plan('a'));
    addPlan(plan('b'));
    addPlan({ ...plan('a'), goal: 'another' });
    expect(loadPlans().map((p) => [p.id, p.goal])).toEqual([['b', 'goal b'], ['a', 'goal a']]);
  });

  it('updates and removes only the chosen plan', () => {
    addPlan(plan('a'));
    addPlan(plan('b'));
    updatePlan('a', (p) => ({ ...p, goal: 'changed' }));
    removePlan('b');
    expect(loadPlans().map((p) => p.goal)).toEqual(['changed']);
    expect(JSON.parse(localStorage.getItem('ikm-plans')!).plans).toHaveLength(1);
  });

  it('ignores damaged plans and keeps the healthy ones', () => {
    localStorage.setItem('ikm-plans', JSON.stringify({ version: 1, plans: [{ id: 'x' }, plan('a'), { ...plan('y'), tasks: [{ id: 1 }] }] }));
    expect(loadPlans().map((p) => p.id)).toEqual(['a']);
    localStorage.setItem('ikm-plans', '{broken');
    expect(loadPlans()).toEqual([]);
  });

  it('notifies changes and returns the same reference while nothing changes', () => {
    const listener = vi.fn();
    const stop = subscribePlans(listener);
    addPlan(plan('a'));
    expect(listener).toHaveBeenCalledTimes(1);
    expect(loadPlans()).toBe(loadPlans());
    stop();
    removePlan('a');
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
