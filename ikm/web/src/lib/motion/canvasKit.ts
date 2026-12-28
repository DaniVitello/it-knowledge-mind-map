/** Shared by the drawings of the landing: colours of the theme, size and labels. */
const FONT = "500 14px 'Overpass Variable', Inter, system-ui, sans-serif";

export const clamp = (v: number) => Math.min(1, Math.max(0, v));
export const easeOut = (t: number) => 1 - (1 - t) ** 3;
export const easeInOut = (t: number) => t * t * (3 - 2 * t);

/** Theme colours as "r,g,b", ready for rgba(). */
export function themeColors(areaUids: string[]) {
  const css = getComputedStyle(document.documentElement);
  const read = (name: string) => css.getPropertyValue(name).trim().replace(/\s+/g, ',') || '148,163,184';
  return { areas: areaUids.map((a) => read(`--area-${a}`)), ink: read('--c-ink'), base: read('--c-base') };
}

export function fitCanvas(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D) {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { width, height };
}

export interface Box { left: number; right: number; top: number; bottom: number }

/** Writes the name next to its point, on the first side that is free. Without room, it is left out. */
export function drawLabel(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, alpha: number,
  colors: { ink: string; base: string }, taken: Box[], bounds: Box) {
  ctx.font = FONT;
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  const w = ctx.measureText(text).width;
  for (const [side, dy] of [[1, 0], [-1, 0], [1, 18], [1, -18], [-1, 18], [-1, -18]] as const) {
    const left = side > 0 ? x + 12 : x - 12 - w;
    const box = { left, right: left + w, top: y + dy - 10, bottom: y + dy + 10 };
    if (box.left < bounds.left || box.right > bounds.right || box.top < bounds.top || box.bottom > bounds.bottom) continue;
    if (taken.some((t) => box.left < t.right + 6 && box.right + 6 > t.left && box.top < t.bottom && box.bottom > t.top)) continue;
    taken.push(box);
    ctx.lineWidth = 5;
    ctx.strokeStyle = `rgba(${colors.base},${alpha * 0.85})`;
    ctx.strokeText(text, left, y + dy);
    ctx.fillStyle = `rgba(${colors.ink},${alpha})`;
    ctx.fillText(text, left, y + dy);
    return;
  }
}
