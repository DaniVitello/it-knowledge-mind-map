/**
 * Generative canvas of the hero (skill canvas-generative-hero): a drifting network
 * of nodes/connections, in the spirit of ikm's graph.
 * - Colors are read from the CSS tokens (--c-accent / --c-ink) at runtime:
 *   changing the theme repaints on its own, via MutationObserver on the `dark` class.
 * - DPR capped at 2, number of nodes according to the slot's area.
 * - Pauses off screen (IntersectionObserver) and with the tab hidden.
 * - Returns the complete cleanup (rAF, observers, listeners).
 */

interface Pt { x: number; y: number; vx: number; vy: number }

function readToken(name: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

function rgbaFromTriplet(triplet: string, alpha: number): string {
  const parts = triplet.split(/\s+/).map((n) => Number(n));
  if (parts.length !== 3 || parts.some(Number.isNaN)) return `rgba(230, 92, 0, ${alpha})`;
  return `rgba(${parts[0]}, ${parts[1]}, ${parts[2]}, ${alpha})`;
}

export function mountGenerativeCanvas(canvas: HTMLCanvasElement): () => void {
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};

  let accent = rgbaFromTriplet(readToken('--c-accent', '230 92 0'), 0.55);
  let ink = rgbaFromTriplet(readToken('--c-ink', '10 10 10'), 0.35);

  let pts: Pt[] = [];
  let w = 0;
  let h = 0;
  let raf = 0;
  let running = false;
  let inView = true;
  let tabVisible = !document.hidden;
  let resizeTimer: ReturnType<typeof setTimeout> | undefined;

  // Density and link reach relative to the slot: on tall, narrow screens
  // (mobile) the fixed divisor left ~16 points with almost no threads.
  let linkDist = 130;

  function seed() {
    const count = Math.max(28, Math.min(56, Math.round((w * h) / 14000)));
    pts = Array.from({ length: count }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      vx: (Math.random() - 0.5) * 0.22,
      vy: (Math.random() - 0.5) * 0.22,
    }));
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = rect.width;
    h = rect.height;
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(h * dpr));
    ctx?.setTransform(dpr, 0, 0, dpr, 0, 0);
    linkDist = Math.max(105, Math.min(130, Math.min(w, h) * 0.32));
    seed();
  }

  function frame() {
    if (!running || !inView || !tabVisible || !ctx) return;
    ctx.clearRect(0, 0, w, h);
    for (const p of pts) {
      p.x += p.vx;
      p.y += p.vy;
      if (p.x < 0 || p.x > w) p.vx *= -1;
      if (p.y < 0 || p.y > h) p.vy *= -1;
    }
    ctx.lineWidth = 1;
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[i].x - pts[j].x;
        const dy = pts[i].y - pts[j].y;
        const d2 = dx * dx + dy * dy;
        if (d2 < linkDist * linkDist) {
          ctx.strokeStyle = ink;
          ctx.globalAlpha = 1 - Math.sqrt(d2) / linkDist;
          ctx.beginPath();
          ctx.moveTo(pts[i].x, pts[i].y);
          ctx.lineTo(pts[j].x, pts[j].y);
          ctx.stroke();
        }
      }
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = accent;
    for (const p of pts) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 1.6, 0, Math.PI * 2);
      ctx.fill();
    }
    raf = requestAnimationFrame(frame);
  }

  function start() {
    if (running) return;
    running = true;
    raf = requestAnimationFrame(frame);
  }

  function stop() {
    running = false;
    cancelAnimationFrame(raf);
  }

  resize();
  start();

  const io = new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    if (inView) start(); else stop();
  });
  io.observe(canvas);

  const onVisibility = () => {
    tabVisible = !document.hidden;
    if (tabVisible) start(); else stop();
  };
  document.addEventListener('visibilitychange', onVisibility);

  const onResize = () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(resize, 150);
  };
  window.addEventListener('resize', onResize);

  const themeObserver = new MutationObserver(() => {
    accent = rgbaFromTriplet(readToken('--c-accent', '230 92 0'), 0.55);
    ink = rgbaFromTriplet(readToken('--c-ink', '10 10 10'), 0.35);
  });
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });

  return () => {
    stop();
    io.disconnect();
    themeObserver.disconnect();
    document.removeEventListener('visibilitychange', onVisibility);
    window.removeEventListener('resize', onResize);
    clearTimeout(resizeTimer);
  };
}
