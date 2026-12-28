/**
 * "How the connections give the steps": the real map of concepts, where the concepts of
 * the chosen project light up with their connections and, with the scroll, leave the map
 * and land in order on the stops of the plan.
 *
 * - One canvas, as tall as the window, stays in place while its section passes by.
 * - The places come from the page: `zone` is where the map goes, and every element with
 *   `data-stop="<uid>"` inside `route` is the place where that concept lands.
 * - It starts when the visitor gets there, and it only draws when something changes.
 * - With `animate: false` the map is a still picture and the plan is already complete.
 */
import map from '../../data/landing-map.json';
import { clamp, drawLabel, easeInOut, easeOut, fitCanvas, themeColors, type Box } from './canvasKit';

type MapNode = [uid: string, title: string, area: number, x: number, y: number];
const NODES = map.nodes as MapNode[];
const EDGES = map.edges as [number, number][];

const INTRO_MS = 1400;
const LIGHT_MS = 900;
const LIGHT_STEP_MS = 140;
/** Heights of the window (0 top, 1 bottom) between which a concept travels to its stop. */
const TRAVEL_FROM = 1.35;
const TRAVEL_TO = 0.7;
/** How long a concept takes to catch up with the scroll. */
const FOLLOW_MS = 140;
const HOVER_PX = 22;

/** How far a concept is on its way (0 on the map, 1 on its stop), from the height of the stop. */
export function travel(stopY: number, windowHeight: number): number {
  return easeInOut(clamp((TRAVEL_FROM - stopY / windowHeight) / (TRAVEL_FROM - TRAVEL_TO)));
}

export interface ConceptMap {
  /** Concepts of the chosen project, in the order of the plan. */
  choose(uids: string[]): void;
  destroy(): void;
}

export function createConceptMap(canvas: HTMLCanvasElement, zone: HTMLElement, route: HTMLElement, animate: boolean): ConceptMap | null {
  const context = canvas.getContext('2d');
  if (!context) return null;
  const ctx = context;
  const colors = themeColors(map.areas);
  const indexOf = new Map(NODES.map((n, i) => [n[0], i]));
  const px = new Float32Array(NODES.length);
  const py = new Float32Array(NODES.length);
  const way = new Float32Array(NODES.length);
  let size = { width: 0, height: 0 };
  let chosen: number[] = [];
  let stops: (HTMLElement | null)[] = [];
  /** 0 until the visitor sees it. */
  let bornAt = 0;
  let chosenAt = 0;
  let last = performance.now();
  let hover = -1;
  let frame = 0;

  const request = () => { if (!frame) frame = requestAnimationFrame(draw); };

  function draw(now: number) {
    frame = 0;
    const elapsed = Math.min(50, now - last);
    last = now;
    const canvasBox = canvas.getBoundingClientRect();
    const box = zone.getBoundingClientRect();
    if (canvasBox.bottom < 0 || canvasBox.top > window.innerHeight) return;
    if (!bornAt && (!animate || box.top < window.innerHeight * 0.7)) {
      bornAt = now;
      chosenAt = now + INTRO_MS * 0.5;
    }
    ctx.clearRect(0, 0, size.width, size.height);
    if (!bornAt) return;

    const left = box.left - canvasBox.left;
    const top = box.top - canvasBox.top;
    const intro = animate ? easeOut(clamp((now - bornAt) / INTRO_MS)) : 1;
    // The map stays a little behind the page, so that the concepts can be seen leaving it.
    const passed = Math.max(0, -box.top);
    const leaving = animate ? easeInOut(clamp(passed / (box.height * 0.8))) : 0;
    const veil = intro * (1 - leaving);
    const scale = Math.min(box.width, box.height) * 0.47 * (0.86 + 0.14 * intro);
    const cx = left + box.width / 2;
    const cy = top + box.height / 2 + (animate ? passed * 0.4 : 0);
    NODES.forEach((n, i) => { px[i] = cx + n[3] * scale; py[i] = cy + n[4] * scale; });

    let busy = intro < 1;
    const points = chosen.map((i, order) => {
      const on = animate ? easeInOut(clamp((now - chosenAt - order * LIGHT_STEP_MS) / LIGHT_MS)) : 1;
      const stop = stops[order];
      const at = stop?.getBoundingClientRect();
      const goal = animate && at ? travel(at.top + at.height / 2, window.innerHeight) : 0;
      way[i] += (goal - way[i]) * (1 - Math.exp(-elapsed / FOLLOW_MS));
      if (Math.abs(goal - way[i]) < 0.002) way[i] = goal; else busy = true;
      if (on < 1) busy = true;
      const t = way[i];
      if (stop && animate) stop.style.opacity = t >= 1 ? '1' : '0';
      return {
        i, on, t,
        x: at ? px[i] + (at.left + at.width / 2 - canvasBox.left - px[i]) * t : px[i],
        y: at ? py[i] + (at.top + at.height / 2 - canvasBox.top - py[i]) * t : py[i],
        rgb: colors.areas[NODES[i][2]],
      };
    });

    if (veil > 0.01) {
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      for (const [a, b] of EDGES) { ctx.moveTo(px[a], py[a]); ctx.lineTo(px[b], py[b]); }
      ctx.strokeStyle = `rgba(${colors.ink},${0.04 * veil})`;
      ctx.stroke();
      // Connections of the concepts of the project, and of the one under the pointer.
      const shown = [...points.map((p) => [p.i, 0.3 * p.on] as const), ...(hover >= 0 ? [[hover, 0.7] as const] : [])];
      for (const [i, alpha] of shown) {
        ctx.beginPath();
        for (const [a, b] of EDGES) if (a === i || b === i) { ctx.moveTo(px[a], py[a]); ctx.lineTo(px[b], py[b]); }
        ctx.strokeStyle = `rgba(${colors.areas[NODES[i][2]]},${alpha * veil})`;
        ctx.stroke();
      }
      NODES.forEach((n, i) => {
        ctx.beginPath();
        ctx.arc(px[i], py[i], i === hover ? 4.5 : 2.2, 0, 7);
        ctx.fillStyle = `rgba(${colors.areas[n[2]]},${(i === hover ? 1 : 0.5) * veil})`;
        ctx.fill();
      });
    }

    // The way between the steps: a loose curve on the map that gets straight on arrival.
    ctx.lineCap = 'round';
    for (let k = 1; k < points.length; k++) {
      const a = points[k - 1];
      const b = points[k];
      if (b.on <= 0) continue;
      const bend = 0.22 * (1 - Math.min(a.t, b.t)) * (k % 2 ? 1 : -1);
      const mx = (a.x + b.x) / 2 - (b.y - a.y) * bend;
      const my = (a.y + b.y) / 2 + (b.x - a.x) * bend;
      const r = b.on;
      const qx = a.x + (mx - a.x) * r;
      const qy = a.y + (my - a.y) * r;
      const ex = qx + (mx + (b.x - mx) * r - qx) * r;
      const ey = qy + (my + (b.y - my) * r - qy) * r;
      const blend = ctx.createLinearGradient(a.x, a.y, b.x, b.y);
      blend.addColorStop(0, `rgb(${a.rgb})`);
      blend.addColorStop(1, `rgb(${b.rgb})`);
      ctx.strokeStyle = blend;
      for (const [lineWidth, alpha] of [[6, 0.08], [1.3, 0.8]]) {
        ctx.globalAlpha = alpha;
        ctx.lineWidth = lineWidth;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.quadraticCurveTo(qx, qy, ex, ey);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    for (const p of points) {
      for (const [radius, alpha] of [[13, 0.13], [5, 1]]) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius * (0.4 + 0.6 * p.on), 0, 7);
        ctx.fillStyle = `rgba(${p.rgb},${alpha * p.on})`;
        ctx.fill();
      }
    }

    const taken: Box[] = points.map((p) => ({ left: p.x - 8, right: p.x + 8, top: p.y - 8, bottom: p.y + 8 }));
    const bounds = { left: Math.max(8, left - 40), right: size.width - 8, top: -1e4, bottom: 1e4 };
    if (hover >= 0 && veil > 0.5 && !chosen.includes(hover)) drawLabel(ctx, NODES[hover][1], px[hover], py[hover], veil, colors, taken, bounds);
    for (const p of points) {
      const alpha = p.on * (1 - clamp(p.t * 4)) * veil;
      if (alpha > 0.02) drawLabel(ctx, NODES[p.i][1], p.x, p.y, alpha, colors, taken, bounds);
    }
    if (busy) request();
  }

  function onPointer(e: PointerEvent) {
    const canvasBox = canvas.getBoundingClientRect();
    const x = e.clientX - canvasBox.left;
    const y = e.clientY - canvasBox.top;
    let best = -1;
    let bestDistance = HOVER_PX ** 2;
    NODES.forEach((_, i) => {
      const d = (px[i] - x) ** 2 + (py[i] - y) ** 2;
      if (d < bestDistance) { best = i; bestDistance = d; }
    });
    if (best !== hover) { hover = best; request(); }
  }
  const onLeave = () => { hover = -1; request(); };
  const resize = () => { size = fitCanvas(canvas, ctx); request(); };

  const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize);
  observer?.observe(canvas);
  observer?.observe(route);
  window.addEventListener('scroll', request, { passive: true });
  zone.addEventListener('pointermove', onPointer);
  zone.addEventListener('pointerleave', onLeave);
  document.fonts?.ready.then(request);
  // The page hides its own line: the drawing brings it.
  if (animate) route.dataset.drawn = '';
  resize();

  return {
    choose(uids) {
      chosen = uids.flatMap((u) => indexOf.get(u) ?? []);
      stops = uids.map((u) => route.querySelector<HTMLElement>(`[data-stop="${u}"]`));
      way.fill(0);
      chosenAt = performance.now();
      request();
    },
    destroy() {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      window.removeEventListener('scroll', request);
      zone.removeEventListener('pointermove', onPointer);
      zone.removeEventListener('pointerleave', onLeave);
      delete route.dataset.drawn;
      stops.forEach((s) => { if (s) s.style.opacity = ''; });
    },
  };
}
