import { describe, expect, it } from 'vitest';
import { buildPrereqs, learningPath } from './learning';
import { addHelpTask, buildPlan, conceptsToLearn, finishTask, nextTasks, startTask, taskState, type DraftTask, type Plan } from './plan';
import type { GraphData } from './types';

const graph = (ids: string[], edges: [string, string][]): GraphData => ({
  nodes: ids.map((uid) => ({ uid, title: uid, slug: uid, area_uid: null, grado: 0, x: 0, y: 0 })),
  edges: edges.map(([source, target]) => ({ uid: source + target, source, target, type: 'prerequisite', cross_area: false, has_explanation: true })),
});
const rank = (ids: string[]) => new Map(ids.map((u, i) => [u, i]));
const IDS = ['net', 'http', 'api', 'sql', 'ml', 'ui'];
const prereqs = buildPrereqs(graph(IDS, [['net', 'http'], ['http', 'api'], ['sql', 'ml']]), rank(IDS));
const draft = (title: string, ...concepts: string[]): DraftTask => ({ title, doneWhen: `${title} works`, why: '', concepts });
const plan = (...drafts: DraftTask[]): Plan => buildPlan({ id: 'p', goal: 'g', drafts, gaps: [], prereqs, now: 1 });
const task = (p: Plan, title: string) => p.tasks.find((t) => t.title === title)!;
const titles = (p: Plan) => p.tasks.map((t) => t.title);

describe('order', () => {
  it('puts first the task whose concepts are prerequisites, even across several levels', () => {
    const p = plan(draft('api', 'api'), draft('net', 'net'));
    expect(titles(p)).toEqual(['net', 'api']);
    expect(task(p, 'api').needs).toEqual([task(p, 'net').id]);
  });

  it('keeps the proposed order, without locks, when no prerequisite links the tasks', () => {
    const p = plan(draft('ui', 'ui'), draft('sql', 'sql'));
    expect(titles(p)).toEqual(['ui', 'sql']);
    expect(p.tasks.map((t) => t.needs)).toEqual([[], []]);
  });

  it('never locks a plan completely when tasks need each other', () => {
    const p = plan(draft('a', 'http', 'ml'), draft('b', 'sql', 'api'), draft('c', 'net'));
    let current = p;
    for (let i = 0; i < p.tasks.length; i++) {
      const next = nextTasks(current)[0];
      expect(next).toBeDefined();
      current = finishTask(startTask(current, next.id), next.id, 'https://example.com/demo');
    }
    expect(current.tasks.every((t) => t.status === 'done')).toBe(true);
  });

  it('a path to several concepts keeps every prerequisite before what it unlocks', () => {
    expect(learningPath(prereqs, ['api', 'http', 'ml'])).toEqual(['net', 'http', 'api', 'sql', 'ml']);
  });

  it('what is already known is not listed as pending', () => {
    const p = plan(draft('api', 'api'));
    expect(conceptsToLearn(p.tasks[0], prereqs, new Set(['http']))).toEqual(['api']);
    expect(conceptsToLearn(p.tasks[0], prereqs, new Set())).toEqual(['http', 'api']);
  });
});

describe('gate', () => {
  const p = plan(draft('net', 'net'), draft('api', 'api'), draft('ui', 'ui'));

  it('a locked task cannot be started and does not appear as next', () => {
    const locked = task(p, 'api');
    expect(taskState(p, locked)).toBe('locked');
    expect(startTask(p, locked.id)).toBe(p);
    expect(nextTasks(p).map((t) => t.title)).toEqual(['net', 'ui']);
  });

  it('only one task is active: starting another one pauses the first', () => {
    const q = startTask(startTask(p, task(p, 'net').id), task(p, 'ui').id);
    expect(q.tasks.filter((t) => t.status === 'doing').map((t) => t.title)).toEqual(['ui']);
    expect(taskState(q, task(q, 'net'))).toBe('ready');
  });

  it('finishing needs an active task and evidence, and unlocks what depended on it', () => {
    const net = task(p, 'net').id;
    expect(finishTask(p, net, 'https://example.com/demo')).toBe(p);
    const started = startTask(p, net);
    expect(finishTask(started, net, '  ok ')).toBe(started);
    const done = finishTask(started, net, ' https://example.com/demo ');
    expect(task(done, 'net')).toMatchObject({ status: 'done', evidence: 'https://example.com/demo' });
    expect(taskState(done, task(done, 'api'))).toBe('ready');
    expect(startTask(done, net)).toBe(done);
  });
});

describe('I am stuck', () => {
  const help = { title: 'Understand http', doneWhen: 'explained', why: '', concepts: ['http'] };
  const base = plan(draft('ui', 'ui'), draft('api', 'api'));
  const started = startTask(base, task(base, 'api').id);

  it('puts a smaller active task in front, and the original waits for it', () => {
    const p = addHelpTask(started, task(started, 'api').id, help);
    expect(titles(p)).toEqual(['ui', 'Understand http', 'api']);
    expect(taskState(p, task(p, 'Understand http'))).toBe('doing');
    expect(taskState(p, task(p, 'api'))).toBe('locked');
    const id = task(p, 'Understand http').id;
    expect(taskState(finishTask(p, id, 'my own explanation'), task(p, 'api'))).toBe('ready');
  });

  it('asking twice for the same concept does not repeat the task', () => {
    const once = addHelpTask(started, task(started, 'api').id, help);
    expect(addHelpTask(once, task(once, 'api').id, help).tasks).toHaveLength(3);
  });

  it('only the active task can ask for help', () => {
    expect(addHelpTask(base, task(base, 'api').id, help)).toBe(base);
  });
});
