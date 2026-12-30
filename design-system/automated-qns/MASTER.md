# Design System — Automated University Question Paper Generation System

**Slug:** `automated-qns`  
**Character:** Calm, authoritative, university-exam academic portal — clean surfaces, high legibility, low distraction, viva-friendly clarity.

## Priority Order
1. **Accessibility** — WCAG AA contrast (≥ 4.5:1 body, ≥ 3:1 UI/focus), `:focus-visible` outlines, semantic landmarks, keyboard navigation, `aria-current="page"`, non-color status badges.
2. **Touch & Interaction** — 48px minimum input/button heights on mobile, `touch-action: manipulation`, clear active/hover/disabled states, inline error summaries, never block valid input pasting.
3. **Performance** — Bootstrap 5 grid + lightweight custom CSS, compositor-only transitions (`transform`, `opacity`), no layout shift.
4. **Consistency** — Inline SVG icons (no emoji UI icons), consistent card radius (`12px`), logical CSS properties, `tabular-nums` for marks, years, and counts.
5. **Responsive** — Tested across 375px / 768px / 1024px / 1440px with `min-h-dvh` and no horizontal overflow.

## Palette
| Token | Light | Dark | Purpose |
|---|---|---|---|
| `--color-primary` | `#1E3A5F` | `#7AA8E0` | Primary actions, active nav, headings |
| `--color-primary-hover` | `#162C49` | `#99BEEC` | Primary hover |
| `--color-primary-soft` | `#EBF1F8` | `#1E2E42` | Subtle active fills |
| `--color-accent` | `#B45309` | `#F59E0B` | Secondary academic accent |
| `--color-bg` | `#F6F8FB` | `#0F172A` | Page background |
| `--color-surface` | `#FFFFFF` | `#172235` | Cards, panels, inputs |
| `--color-border` | `#CBD5E1` | `#334155` | Card/divider borders |
| `--color-border-strong` | `#64748B` | `#94A3B8` | Input borders (high contrast) |
| `--color-text` | `#0F172A` | `#F1F5F9` | Primary body text |
| `--color-text-muted` | `#475569` | `#CBD5E1` | Helper/secondary text |
| `--color-focus` | `#0B57D0` | `#7AB3FF` | High-contrast `:focus-visible` ring |

## Typography
- **Font family:** `"Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif` (zero external font blocking, works offline in PyCharm demos!)
- **Display headings:** `letter-spacing: -0.02em; text-wrap: balance; font-weight: 700;`
- **Body:** `1rem` (16px), `line-height: 1.55`
- **Numbers/marks/years:** `font-variant-numeric: tabular-nums`

## Motion & Materials
- Curve: `cubic-bezier(0.16, 1, 0.3, 1)`
- Header chrome: translucent frosted surface with `backdrop-filter: blur(16px) saturate(160%)` and opaque fallback for `prefers-reduced-transparency: reduce` and `prefers-contrast: more`.
- Full `@media (prefers-reduced-motion: reduce)` override.
