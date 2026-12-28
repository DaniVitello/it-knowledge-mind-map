/**
 * Hero of the landing: one very fine thread per concept of the map, together by area,
 * that come in wide and gather into one. The threads of the chosen project light up.
 *
 * The threads sway when they appear, when the project changes and when the pointer goes
 * by, and then they come to rest: nothing moves on its own for more than a few seconds,
 * and nothing is drawn off screen. With `animate: false` it is a still picture.
 */
import map from '../../data/landing-map.json';
import { clamp, drawLabel, easeInOut, easeOut, fitCanvas, themeColors, type Box } from './canvasKit';

const INTRO_MS = 1800;
const LIGHT_MS = 1500;
const REST_MS = 1500;
const SWAY_PX = 26;
const HOVER_PX = 14;

interface Thread { uid: string; title: string; area: number; /** Place in the ribbon, 0 to 1. */ u: number }
const THREADS: Thread[] = map.nodes
  .map(([uid, title, area]) => ({ uid, title, area }) as Omit<Thread, 'u'>)
  .sort((a, b) => a.area - b.area)
  .map((t, i, all) => ({ ...t, u: i / (all.length - 1) }));

type Curve = [x0: number, y0: number, x1: number, y1: number, x2: number, y2: number, x3: number, y3: number];

/** Shape of a thread inside a box of `w` by `h`: it enters by the right, opens, and gathers below. */
export function threadCurve(u: number, w: number, h: number, sway = 0, phase = 0): Curve {
  const wave = Math.sin(phase + u * 7) * sway;
  // Uneven on purpose: equal gaps look like a printed pattern, not like threads.
  const loose = Math.sin(u * 997) + Math.sin(u * 311);
  return [
    w * 1.04, h * (-0.3 + 1.02 * u) + loose * 9,
    w * (0.42 - 0.95 * Math.sin(u * Math.PI * 0.8)) + wave + loose * 16, h * (-0.06 + 0.66 * u) + wave * 0.7,
    w * (1.02 - 1.02 * u) - wave + loose * 10, h * (0.5 + 0.22 * u) + wave * 0.4,
    w * (0.4 + 0.07 * u), h * 1.03,
  ];
}

function pointAt(c: Curve, t: number): [number, number] {
  const k = 1 - t;
  const at = (a: number, b: number, d: number, e: number) => k * k * k * a + 3 * k * k * t * b + 3 * k * t * t * d + t * t * t * e;
  return [at(c[0], c[2], c[4], c[6]), at(c[1], c[3], c[5], c[7])];
}

export interface Threads { choose(uids: string[]): void; destroy(): void }

export function createThreads(canvas: HTMLCanvasElement, zone: HTMLElement, animate: boolean): Threads | null {
  const context = canvas.getContext('2d');
  if (!context) return null;
  const ctx = context;
  const colors = themeColors(map.areas);
  let size = { width: 0, height: 0 };
  let chosen: number[] = [];
  let before: number[] = [];
  let chosenAt = 0;
  let energy = animate ? 1 : 0;
  let phase = 0;
  let last = performance.now();
  const bornAt = last;
  let hover = -1;
  let frame = 0;
  let curves: Curve[] = [];
  let origin = { x: 0, y: 0 };

  const request = () => { if (!frame) frame = requestAnimationFrame(draw); };
  const trace = (c: Curve) => { ctx.moveTo(c[0], c[1]); ctx.bezierCurveTo(c[2], c[3], c[4], c[5], c[6], c[7]); };

  function draw(now: number) {
    frame = 0;
    const box = canvas.getBoundingClientRect();
    const elapsed = Math.min(50, now - last);
    last = now;
    if (box.bottom < 0) return;
    const area = zone.getBoundingClientRect();
    origin = { x: area.left - box.left, y: area.top - box.top };
    const w = area.width;
    const h = area.height;
    const intro = animate ? easeOut(clamp((now - bornAt) / INTRO_MS)) : 1;
    energy = energy < 0.01 ? 0 : energy * Math.exp(-elapsed / REST_MS);
    phase += elapsed * 0.0011;
    curves = THREADS.map((t) => threadCurve(t.u, w, h, SWAY_PX * energy + 60 * (1 - intro), phase));

    ctx.clearRect(0, 0, size.width, size.height);
    ctx.save();
    ctx.translate(origin.x, origin.y);

    ctx.lineWidth = 0.8;
    map.areas.forEach((_, a) => {
      const fade = ctx.createLinearGradient(w, 0, w * 0.35, h);
      fade.addColorStop(0, `rgba(${colors.areas[a]},${0.03 * intro})`);
      fade.addColorStop(0.55, `rgba(${colors.areas[a]},${0.36 * intro})`);
      fade.addColorStop(1, `rgba(${colors.areas[a]},0)`);
      ctx.strokeStyle = fade;
      ctx.beginPath();
      THREADS.forEach((t, i) => { if (t.area === a) trace(curves[i]); });
      ctx.stroke();
    });

    const light = (i: number, amount: number, reach: number) => {
      const rgb = colors.areas[THREADS[i].area];
      // The light goes down the thread with a soft end.
      const tip = h * reach;
      const shine = ctx.createLinearGradient(0, tip - h * 0.3, 0, tip);
      shine.addColorStop(0, `rgba(${rgb},1)`);
      shine.addColorStop(1, `rgba(${rgb},0)`);
      ctx.strokeStyle = shine;
      for (const [lineWidth, alpha] of [[7, 0.1], [1.4, 1]]) {
        ctx.globalAlpha = alpha * amount;
        ctx.lineWidth = lineWidth;
        ctx.beginPath();
        trace(curves[i]);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };
    const reach = animate ? easeInOut(clamp((now - chosenAt) / LIGHT_MS)) : 1;
    const leaving = animate ? 1 - clamp((now - chosenAt) / 500) : 0;
    if (leaving > 0) before.forEach((i) => light(i, leaving, 1));
    chosen.forEach((i) => light(i, 1, reach));
    if (hover >= 0) light(hover, 0.8, 1);

    // They come out of nothing at the top, where the menu and, on a phone, the text are.
    const veil = ctx.createLinearGradient(0, 0, 0, Math.min(170, h * 0.3));
    veil.addColorStop(0, 'rgba(0,0,0,0)');
    veil.addColorStop(1, 'rgba(0,0,0,1)');
    ctx.globalCompositeOperation = 'destination-in';
    ctx.fillStyle = veil;
    ctx.fillRect(-origin.x, -origin.y, size.width, size.height);
    ctx.globalCompositeOperation = 'source-over';

    const taken: Box[] = [];
    const bounds = { left: 0, right: size.width - origin.x - 12, top: 84 - origin.y, bottom: h - 8 };
    // Each name at a different height of its thread, so that they do not pile up.
    const spot = (order: number) => 0.24 + 0.44 * ((order * 0.618) % 1);
    const name = (i: number, at: number, alpha: number) => {
      const [x, y] = pointAt(curves[i], at);
      ctx.beginPath();
      ctx.arc(x, y, 2.6, 0, 7);
      ctx.fillStyle = `rgba(${colors.areas[THREADS[i].area]},${alpha})`;
      ctx.fill();
      drawLabel(ctx, THREADS[i].title, x, y, alpha, colors, taken, bounds);
    };
    if (hover >= 0) name(hover, 0.45, 1);
    chosen.forEach((i, order) => {
      const [, y] = pointAt(curves[i], spot(order));
      const alpha = clamp((reach * h - y) / (h * 0.2));
      if (alpha > 0.02 && i !== hover) name(i, spot(order), alpha);
    });
    ctx.restore();
    if (intro < 1 || reach < 1 || energy > 0) request();
  }

  function onPointer(e: PointerEvent) {
    const box = canvas.getBoundingClientRect();
    const x = e.clientX - box.left - origin.x;
    const y = e.clientY - box.top - origin.y;
    let best = -1;
    let bestDistance = HOVER_PX ** 2;
    curves.forEach((c, i) => {
      for (let t = 0.1; t < 0.9; t += 0.04) {
        const [cx, cy] = pointAt(c, t);
        const d = (cx - x) ** 2 + (cy - y) ** 2;
        if (d < bestDistance) { best = i; bestDistance = d; }
      }
    });
    hover = best;
    if (animate) energy = Math.min(0.6, energy + 0.02);
    request();
  }
  const onLeave = () => { hover = -1; request(); };
  const resize = () => { size = fitCanvas(canvas, ctx); request(); };

  const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize);
  observer?.observe(canvas);
  window.addEventListener('scroll', request, { passive: true });
  zone.addEventListener('pointermove', onPointer);
  zone.addEventListener('pointerleave', onLeave);
  document.fonts?.ready.then(request);
  resize();

  return {
    choose(uids) {
      const next = uids.map((u) => THREADS.findIndex((t) => t.uid === u)).filter((i) => i >= 0);
      const now = performance.now();
      before = chosen;
      chosen = next;
      chosenAt = Math.max(now, bornAt + INTRO_MS * 0.4);
      if (before.length && animate) energy = Math.max(energy, 0.5);
      request();
    },
    destroy() {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      window.removeEventListener('scroll', request);
      zone.removeEventListener('pointermove', onPointer);
      zone.removeEventListener('pointerleave', onLeave);
    },
  };
}
