# Motion GSAP + Lenis — adaptación REA (pagxstudio.com + fibery.com)

> Rama `v2/motion-gsap-lenis`. Sistema de motion por scroll con GSAP 3.15.1 +
> Lenis 1.3.30, aplicado a la Landing y —tras la unificación— a todo el Shell
> (reveals/entradas con GSAP; Lenis sigue solo en páginas de scroll único).
>
> **Estado actual (unificación):** la página ejemplo `/motion-example` se
> borró (decisión del usuario): su comparador se mudó a la sección del
> problema de la Landing con conexiones borde a borde, y todas las entradas
> que vivían en Framer Motion pasaron al sistema GSAP (`useScrollMotion` +
> hook de entrada por elemento). Framer Motion salió del proyecto.

## Evidencia REA (observaciones)

Capturas nuevas con `capture_browser_scenario` (Chrome 158, 1440×900, settle 6s,
`detail: summary`), método de la skill `rea-motion-audit`:

- **pagxstudio.com** — evidencia padre `ev_e8299bb2…714f8eacdb2197`. DOM +
  accesibilidad capturados; sección `events` ausente; cuerpos de red vía API de
  Playwright (no byte-verificados contra el wire).
- **fibery.com** — evidencia padre `ev_9b5fc99c…a09f751e`. 21 eventos descartados
  por presupuesto; cobertura de red incompleta tras el req-190.

Los valores de implementación salen de las skills ya destiladas de las auditorías
2026-12 (`motion-progressive-enhancement`, `gsap-context-lifecycle`,
`smooth-scroll-lenis`, `splittext-masked-reveals`, `stagger-entrance-choreography`,
`scroll-scrub-parallax`, `magnetic-pointer-follow`, `canvas-generative-hero`,
`css-var-as-component-state`, `view-transitions-routing`, `surface-elevation-glass`,
`design-token-architecture`), **re-derivados** para ikm — nunca literales de PagX/Fibery.

**Limitaciones:** no se re-paginó cada byte de CSS/JS en esta corrida; no se
capturaron estados de hover ni scroll profundo en los sitios de referencia.

## Arquitectura

| Archivo | Rol |
|---|---|
| `web/src/lib/motion/gates.ts` | Gates puros: `prefersReducedMotion`, `isFinePointer`, `isStaticTier`, `canAnimate`, `canUsePointerMotion` |
| `web/src/lib/motion/initScrollMotion.ts` | Import dinámico de GSAP/ScrollTrigger/SplitText/Lenis; un `gsap.context` por página; cleanup simétrico |
| `web/src/lib/motion/canvasEngine.ts` | Red de nodos a la deriva; colores desde tokens `--c-accent/--c-ink`; DPR≤2; pausa fuera de pantalla/pestaña |
| `web/src/hooks/useScrollMotion.ts` | Monta/desmonta el sistema por ruta; clase `js-motion`; teardown si aparece reduced-motion |
| `web/src/components/features/GenerativeCanvas.tsx` | Slot lazy (IO + import dinámico); sin gates no monta nada |
| `web/src/components/features/CompareSlider.tsx` | `--split` como único estado: JS escribe, CSS recorta/mueve, ARIA espeja. Vive en la sección del problema de la Landing; conexiones borde a borde con puertos (sin cruzar etiquetas ni nodos) |
| `web/src/hooks/useGsapEntrance.ts` | Entrada por elemento para contenido dinámico (mensajes, pasos, palette): import dinámico + context scopeado + cleanup |
| `web/index.html` | Script pre-paint: clase `js` + `data-tier=static` (saveData/2G/reduced-motion) |

## Adaptaciones (decisiones y por qué)

- **Lenis solo en la Landing.** La skill lo excluye de dashboards/contenedores
  internos: el Shell tiene scroll interno (chat, grafo, sidebar). Un solo
  driver (ticker de GSAP), `lenis.destroy()` en cleanup. El resto del Shell
  usa el mismo sistema GSAP sin Lenis (reveals por scroll y entradas por
  elemento gateadas por `canAnimate()`).
- **Sin View Transitions API.** React Router 6 no la trae nativa; la transición
  de ruta del Shell es una entrada GSAP corta ease-out al cambiar de ruta
  (la salida animada de `AnimatePresence` se perdió en la migración a GSAP,
  sin impacto perceptible).
- **SplitText solo en líneas de H2** (atributo `data-split`). El H1 de la Landing
  lleva un SVG de subrayado anidado: queda intacto. SplitText pone el
  `aria-label` en el contenedor: verificado en Chromium, los headings se leen enteros.
- **Knobs re-derivados al tempo ikm:** reveals y≈24px/0.7s `expo.out`, stagger
  0.08 (cascada total <1s en grupos de ≤4), scrub hero `yPercent:-10` →
  `autoAlpha:0.3` (fantasma, no desaparición), floats ±10, magnético en CTAs
  primarias con clamp ±12px y fuerza 0.3.
- **Tier static sin `no-hover`:** un teléfono táctil sigue recibiendo reveals;
  lo que se gatea por puntero fino es magnético/Lenis/canvas. SaveData y 2G sí
  fuerzan static (contenido en estado final, sin importar chunks).
- **Canvas:** cantidad por área (`clamp(area/22000, 16, 56)`), colores leídos de
  tokens en runtime; el tema se detecta con `MutationObserver` sobre la clase
  `dark` de `<html>` (así alterna `useTheme`).
- **Tokens (Fibery):** un solo `--shadow-m` por tema, teñido desde la tinta,
  aplicado a `.panel`; `--ease-out: cubic-bezier(.22,1,.36,1)` como token de
  motion. Glass con fallback opaco bajo `prefers-reduced-transparency`.
- **`--split` con `@property inherits:true`:** con `false` las capas hijas
  (clip-path y handle) no verían el valor escrito por JS en el contenedor.

## Verificación

- `npm test`: **105 passed** (97 previos + 5 gates + 2 slider + 1 página ejemplo).
- `npm run build`: verde. Inicial **136.92 KB gz** (< presupuesto 250 KB);
  chunks lazy solo-Landing/ejemplo: gsap 28.10 + ScrollTrigger 18.29 +
  SplitText 3.58 + lenis 6.51 + canvasEngine 1.07 KB gz.
- Smoke en Chromium real (REA sobre `vite preview`): `/` y `/motion-example`
  con headings y slider accesibles intactos tras las animaciones. HTTP 200 en ambas.
- **No ejecutado:** Playwright e2e (requiere aprobación explícita, charter A.3) —
  pendiente si se quiere verificar navegación A→B→A sin leaks de listeners.

## Iteración 2 (feedback del usuario + investigación de performance)

- **Before/after con UN solo nodo:** la capa "antes" del comparador muestra
  únicamente a TCP; HTTP/DNS/IP/TLS existen solo en la capa conectada y el
  clip de `--split` los revela a medida que la conexión llega. Default 50%.
  La escena de la Landing aplica la misma idea (`.scene-hero` visible desde el
  inicio; el resto opacity 0 hasta `.is-visible`).
- **Canvas a pantalla completa:** `fixed inset-0` detrás de todo el contenido
  (wrapper `relative z-10`) en Landing y `/motion-example`, no solo en el hero.
  En esas páginas `.has-generative-bg .panel` apaga el `backdrop-blur` (re-difuminar
  un fondo animado cada frame es de lo más caro que hay).
- **Optimizaciones aplicadas** (web.dev *stick to compositor-only*, GSAP
  *performance skill*, foro GSAP 2025 — minimizar el área de repintado):
  canvas con paths batched (un solo stroke/fill por frame), throttle ambiente
  a ~30fps, render al 65% de resolución (DPR×0.65), tope de 48 nodos por área;
  aurora solo-`transform` (la opacidad animada repintaba el degradado) y sin
  `will-change` permanente; magnético con rect cacheado en `pointerenter`
  (cero lecturas de layout por `pointermove`); `ScrollTrigger.config({
  ignoreMobileResize: true })`; SplitText con re-split debounced ante resize
  (sin repetir la animación en headings ya revelados).

- **Iteración 3/4 (fondo, a pedido del usuario):** el primer intento de
  pantalla completa se veía mal (render 0.65× borroso + líneas uniformes +
  paneles sin blur con puntos detrás del texto). Versión final: **solo la
  Landing** lleva el fondo fijo a pantalla completa, con el motor restaurado
  de `304baad` (fade por distancia, DPR completo cap 2, 60fps), opacidad 40%
  y panels **con** su blur. Aurora restaurada. Se conservan: comparador de un
  solo nodo (luego promovido a la Landing, ver Estado actual) y las
  optimizaciones GSAP que no son del fondo (`ignoreMobileResize`, rect
  cacheado en magnético, re-split ante resize). La escena SVG de la Landing
  (`.scene-hero`) fue reemplazada por ese comparador interactivo.

## Pendiente / notas

- Commit local `304baad` en `v2/motion-gsap-lenis` (a pedido del usuario); push nunca automático. Iteración 2 commiteada encima, mismo criterio.
- El `install-scripts` de esbuild quedó en warn durante `npm install` (allowScripts):
  el build funcionó porque el binario ya existía en `node_modules`.
