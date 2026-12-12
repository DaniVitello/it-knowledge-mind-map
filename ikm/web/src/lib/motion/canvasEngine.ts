/**
 * Canvas generativo del hero (skill canvas-generative-hero): una red de
 * nodos/conexiones a la deriva, en el espíritu del grafo de ikm.
 * - Los colores se leen de los tokens CSS (--c-accent / --c-ink) en runtime:
 *   cambiar el tema repinta solo, vía MutationObserver sobre la clase `dark`.
 * - DPR con cap 2, cantidad de nodos según el área del slot.
 * - Pausa fuera de pantalla (IntersectionObserver) y con la pestaña oculta.
 * - Devuelve el cleanup completo (rAF, observers, listeners).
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

  function seed() {
    // Fondo ambiente de pantalla completa: cantidad por área, tope bajo.
    const count = Math.max(16, Math.min(48, Math.round((w * h) / 26000)));
    pts = Array.from({ length: count }, () => ({
      x: Math.random() * w,
      y: Math.random() * h,
      vx: (Math.random() - 0.5) * 0.4,
      vy: (Math.random() - 0.5) * 0.4,
    }));
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    // Render a resolución reducida: puntos/líneas ambiente toleran el blur
    // y el costo de píxeles baja ~60% (menos área de repintado por frame).
    const scale = Math.min(window.devicePixelRatio || 1, 2) * 0.65;
    w = rect.width;
    h = rect.height;
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
    ctx?.setTransform(scale, 0, 0, scale, 0, 0);
    seed();
  }

  let lastFrame = 0;
  function frame(ts: number) {
    raf = requestAnimationFrame(frame);
    // Ambient canvas a ~30fps: la deriva es imperceptible a mitad de frames
    // y se libera el hilo principal el resto del tiempo.
    if (!running || !inView || !tabVisible || !ctx || ts - lastFrame < 33) return;
    lastFrame = ts;
    ctx.clearRect(0, 0, w, h);
    for (const p of pts) {
      p.x += p.vx;
      p.y += p.vy;
      if (p.x < 0 || p.x > w) p.vx *= -1;
      if (p.y < 0 || p.y > h) p.vy *= -1;
    }
    // Un solo path/stroke para todas las líneas (sin cambios de estado por línea).
    ctx.strokeStyle = ink;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[i].x - pts[j].x;
        const dy = pts[i].y - pts[j].y;
        if (dx * dx + dy * dy < 130 * 130) {
          ctx.moveTo(pts[i].x, pts[i].y);
          ctx.lineTo(pts[j].x, pts[j].y);
        }
      }
    }
    ctx.stroke();
    // Un solo path/fill para todos los puntos.
    ctx.fillStyle = accent;
    ctx.beginPath();
    for (const p of pts) ctx.arc(p.x, p.y, 1.6, 0, Math.PI * 2);
    ctx.fill();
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
