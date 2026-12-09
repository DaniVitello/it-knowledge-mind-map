# Design palette — high-contrast black/white + orange

> **Status:** authoritative for the IKM web UI. Implemented in
> `ikm/web/src/styles/tokens.css`.
> **Source:** palette specified by the author (2026-12-09), superseding the
> earlier "Midnight Iris" direction.
> **Rule:** the UI consumes semantic tokens (`--c-*`), never raw hex values in
> components.

---

## 1. The palette as specified

### Dark theme (high contrast, black-priority)

| Role | Value |
|---|---|
| Background | `#0A0A0A` |
| Surface / cards | `#141414` |
| Primary orange | `#FF6B00` |
| Accent / hover orange | `#FF8C33` |
| Text primary | `#FFFFFF` |
| Text secondary | `#E0E0E0` |
| Borders / dividers | `#2A2A2A` |
| Muted / disabled | `#666666` |

### Light theme (high contrast, white-priority)

| Role | Value |
|---|---|
| Background | `#FFFFFF` |
| Surface / cards | `#F8F8F8` |
| Primary orange | `#E65C00` |
| Accent / hover orange | `#FF7A1A` |
| Text primary | `#0A0A0A` |
| Text secondary | `#333333` |
| Borders / dividers | `#E5E5E5` |
| Muted / disabled | `#999999` |

---

## 2. Token mapping

| Spec role | Token | Dark | Light | Notes |
|---|---|---|---|---|
| Background | `--c-base` | `#0A0A0A` | `#FFFFFF` | exact |
| Surface / cards | `--c-surface` | `#141414` | `#F8F8F8` | exact |
| (elevated inputs/panels) | `--c-raised` | `#1C1C1C` | `#F0F0F0` | derived: one step between surface and border |
| Borders / dividers | `--c-line` | `#2A2A2A` | `#E5E5E5` | exact |
| Text primary | `--c-ink` | `#FFFFFF` | `#0A0A0A` | exact |
| Text secondary | `--c-muted` | `#E0E0E0` | `#333333` | exact |
| Muted / disabled | `--c-disabled` | `#666666` | `#999999` | exact, available for disabled states |
| (tertiary text) | `--c-faint` | `#8F8F8F` | `#696969` | **adapted for AA** (see §3) |
| Primary orange | `--c-accent` | `#FF6B00` | `#E65C00` | exact (fills, borders, rings) |
| Accent / hover orange | `--c-accent-hover` | `#FF8C33` | `#FF7A1A` | exact |
| Orange text (links, chips) | `--c-accent-ink` | `#FF6B00` | `#9A3412` | light-mode text needs AA: `#E65C00` is ≈3.6:1 on white and ≈3.2:1 on its 12% tint |
| Text on orange | `--c-on-accent` | `#0A0A0A` | `#0A0A0A` | chosen for contrast |

Tailwind exposes them as `bg-canvas`, `text-ink`, `bg-accent`, `text-accent-ink`,
`text-on-accent`, `hover:bg-accent-hover`, `text-disabled`, etc. The color key
is `canvas` (not `base`) on purpose: a color named `base` would collide with
Tailwind's `text-base` font-size utility and silently turn text white.

The 10 **area colors** (`--area-*`) are data colors used by the graph, badges
and concept pages. They are not part of the brand chrome and were kept: each
area has a dark-theme (luminous) and light-theme (deep) scale.

---

## 3. Accessibility: where the spec is adjusted and why

The `--c-faint` token is used for real, small text (metadata, hints,
placeholders), so WCAG AA (4.5:1) applies. The specified muted values do not
reach it as text:

| Pair | Spec value | Contrast | Verdict |
|---|---|---|---|
| `#666666` on `#141414` (dark) | 3.3:1 | fails AA for normal text | disabled-only |
| `#999999` on `#FFFFFF` (light) | 2.8:1 | fails AA for normal text | disabled-only |

So:

- `--c-disabled` keeps the exact specified values for genuinely disabled
  controls (WCAG exempts disabled text).
- `--c-faint` uses the nearest AA-compliant grays: `#8F8F8F` (dark, 5.3:1 on
  raised) and `#696969` (light, 4.8:1 on raised).

Every text token over `base`/`surface`/`raised` is verified by
`ikm/web/src/test/a11y-tokens.test.ts` (≥ 4.5:1 in both themes).

**Known caveat:** the light-theme orange `#E65C00` reaches ≈3.6:1 on white,
which is acceptable for large text and non-text UI (3:1) but not for small
text. Text usages therefore use `--c-accent-ink` (`#9A3412` in the light
theme, ≈6.3:1 on white and on the 12% orange tint); fills, borders and rings
keep the bright `#E65C00`.

---

## 4. Usage rules

- **Orange is the action color:** primary buttons, active nav, focus rings,
  selection highlights, key links. Use it sparingly; it is loud by design.
- **Never encode meaning with orange alone.** Pair it with an icon, label or
  shape (e.g. the active nav item also has a background tint).
- **Area colors are data.** Do not reuse them for UI chrome.
- **Status colors remain semantic:** amber for verification marks, emerald for
  documented provenance, sky for general, red for errors.
- **Text on orange** always uses `--c-on-accent` (near-black), never white:
  white on `#FF6B00` is ≈2.9:1.
- **Disabled** controls use `--c-disabled` plus reduced opacity, and must not
  look clickable.

---

## 5. Where it lives

| File | Role |
|---|---|
| `ikm/web/src/styles/tokens.css` | The token values (single source of truth) |
| `ikm/web/tailwind.config.ts` | Token → utility class mapping |
| `ikm/web/src/styles/index.css` | Component recipes (`.btn-primary`, `.panel`, ...) |
| `ikm/web/src/test/a11y-tokens.test.ts` | Contrast regression test |
| `ikm/web/src/lib/format.ts` | Area color helpers (`areaColor`, `areaColorAlpha`) |
