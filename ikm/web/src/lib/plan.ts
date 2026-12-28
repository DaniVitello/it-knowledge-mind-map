/** Project plan: ordered tasks with their concepts. Pure rules, without storage or
 * network. A lock is always calculated from the tasks, never saved, so it cannot
 * disagree with them. */
import { learningPath, type Prereqs } from './learning';

export interface DraftTask {
  title: string;
  /** Observable result that shows the task is finished. */
  doneWhen: string;
  /** Why this project needs it. */
  why: string;
  concepts: string[];
}

export interface PlanTask extends DraftTask {
  id: string;
  /** Tasks that must be done before this one. */
  needs: string[];
  status: 'todo' | 'doing' | 'done';
  evidence?: string;
}

/** How the plan was made, to show it. It decides nothing. */
export interface PlanTrace { needs: string[]; method: string; candidates: number; dropped: number }

export interface Plan {
  id: string;
  goal: string;
  createdAt: number;
  tasks: PlanTask[];
  /** What the goal needs and the map does not cover. */
  gaps: string[];
  trace?: PlanTrace;
}

export type TaskState = 'done' | 'doing' | 'ready' | 'locked';

/** Shortest text accepted as evidence: a link or one sentence, not "ok". */
export const MIN_EVIDENCE = 10;

function ancestors(p: Prereqs, uid: string): Set<string> {
  return new Set(learningPath(p, uid).filter((u) => u !== uid));
}

/** `before[j]` holds the tasks that go before `j`: those with more concepts that `j`
 * builds on than the other way round. A tie does not order anything. */
function precedence(drafts: DraftTask[], prereqs: Prereqs): Set<number>[] {
  const above = drafts.map((d) => d.concepts.map((c) => ancestors(prereqs, c)));
  const links = (i: number, j: number) =>
    drafts[i].concepts.reduce((n, c) => n + above[j].filter((set) => set.has(c)).length, 0);
  return drafts.map((_, j) => new Set(drafts.flatMap((__, i) => (i !== j && links(i, j) > links(j, i) ? [i] : []))));
}

export function buildPlan(input: {
  id: string; goal: string; drafts: DraftTask[]; gaps: string[]; prereqs: Prereqs; now: number;
}): Plan {
  const { drafts } = input;
  const before = precedence(drafts, input.prereqs);
  const pending = drafts.map((_, i) => i);
  const order: number[] = [];
  while (pending.length) {
    const free = pending.findIndex((i) => [...before[i]].every((b) => order.includes(b)));
    // Tasks that need each other in a circle: the proposed order decides.
    order.push(...pending.splice(Math.max(free, 0), 1));
  }
  const idOf = (i: number) => `t${i + 1}`;
  return {
    id: input.id, goal: input.goal, createdAt: input.now, gaps: input.gaps,
    tasks: order.map((i, position) => ({
      ...drafts[i], id: idOf(i), status: 'todo',
      // Only what was placed earlier can lock, so a plan never blocks itself.
      needs: order.slice(0, position).filter((b) => before[i].has(b)).map(idOf),
    })),
  };
}

export function taskState(plan: Plan, task: PlanTask): TaskState {
  if (task.status === 'done') return 'done';
  const open = task.needs.some((id) => plan.tasks.find((t) => t.id === id)?.status !== 'done');
  if (open) return 'locked';
  return task.status === 'doing' ? 'doing' : 'ready';
}

/** The next tasks that can be started, in order. */
export function nextTasks(plan: Plan, limit = 2): PlanTask[] {
  return plan.tasks.filter((t) => taskState(plan, t) === 'ready').slice(0, limit);
}

export function activeTask(plan: Plan): PlanTask | undefined {
  return plan.tasks.find((t) => taskState(plan, t) === 'doing');
}

const find = (plan: Plan, id: string) => plan.tasks.find((t) => t.id === id);

/** Makes a task the only active one. A locked or finished task leaves the plan as it was. */
export function startTask(plan: Plan, id: string): Plan {
  const task = find(plan, id);
  if (!task || taskState(plan, task) !== 'ready') return plan;
  return {
    ...plan,
    tasks: plan.tasks.map((t) => {
      if (t.id === id) return { ...t, status: 'doing' };
      return t.status === 'doing' ? { ...t, status: 'todo' } : t;
    }),
  };
}

export function finishTask(plan: Plan, id: string, evidence: string): Plan {
  const task = find(plan, id);
  const text = evidence.trim();
  if (!task || taskState(plan, task) !== 'doing' || text.length < MIN_EVIDENCE) return plan;
  return { ...plan, tasks: plan.tasks.map((t) => (t.id === id ? { ...t, status: 'done', evidence: text } : t)) };
}

/** Puts a smaller task in front of the active one, which waits until it is done. */
export function addHelpTask(plan: Plan, id: string, help: DraftTask): Plan {
  const task = find(plan, id);
  if (!task || taskState(plan, task) !== 'doing') return plan;
  const helpId = `${id}-h${plan.tasks.filter((t) => t.id.startsWith(`${id}-h`)).length + 1}`;
  return {
    ...plan,
    tasks: plan.tasks.flatMap((t): PlanTask[] => (t.id !== id ? [t] : [
      { ...help, id: helpId, needs: [], status: 'doing' },
      { ...t, status: 'todo', needs: [...t.needs, helpId] },
    ])),
  };
}

/** Concepts of a task and what comes right before them, without what is already known. */
export function conceptsToLearn(task: Pick<PlanTask, 'concepts'>, prereqs: Prereqs, known: Set<string>): string[] {
  return learningPath(prereqs, task.concepts, 1).filter((u) => !known.has(u));
}
