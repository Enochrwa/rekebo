# Ubudozi: the Rekebo style framework

Idea: a good repair is visible and honest.

## Where it lives
- `packages/design-tokens/src/index.ts`: colours, space, radius, type, motion (web and mobile).
- `packages/design-tokens/theme.css`: generated (`pnpm --filter @rekebo/design-tokens build:css`).
- `packages/design-tokens/ubudozi.css`: shapes, line language, fonts, dark mode (web).
- `frontend/public/fonts`: Bricolage Grotesque 700 and Figtree 400/600 (SIL OFL 1.1).

## Five rules
1. The line is evidence: double measured, solid inspected, dashed reported, dotted manufacturer, wavy estimated.
2. One thread per screen: raspberry marks a single path.
3. The mended corner: three soft corners and one tight one, on cards and main actions.
4. Motion answers an action and settles quickly; honour reduced motion.
5. Light on data: no blur, no hero video, no script needed.

## Classes
`rk-card`, `rk-seam`, `rk-mark`, `rk-truth rk-truth-{kind}`.

## Not yet done
Mobile has the colours only (no fonts, lines or mended corner). Many screens still style
elements by hand; move them to shared components as they are touched. Fonts need a budget check
on public shop pages.
