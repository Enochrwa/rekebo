# Imigongo: the Rekebo design rules

**Idea: a good repair stands out and can be checked.** *Imigongo* is the raised geometric wall art of
eastern Rwanda. Rekebo takes its habits: hard ridges, bold repeated diamonds, black, plaster white,
red ochre and yellow ochre. Shapes stand out from the page with a hard edge, never a blurred shadow.
It replaces Ubudozi (stitches and hills).

These rules apply to every web and mobile screen. To break a rule, change the rule first, in the same
pull request, and say why.

## 1. Where it lives

| What | File |
|---|---|
| Colours, theme colours by meaning, space, radius, type, motion | `packages/design-tokens/src/index.ts` |
| Pattern geometry shared by web and mobile | `packages/design-tokens/src/imigongo.ts` |
| Generated CSS (never edit by hand) | `packages/design-tokens/theme.css` |
| Web shapes, shared classes, line language, fonts, dark overrides | `packages/design-tokens/imigongo.css` |
| Web components | `frontend/src/components/ui` (`Pattern`, `Button`, `Card`, `TruthLabel`) |
| Mobile theme and brand parts | `mobile/src/ui` (`useTheme`, `relief`, `Pattern`, `Seam`, `Card`) |

After editing tokens: `pnpm --filter @rekebo/design-tokens build:css && pnpm --filter @rekebo/design-tokens test`.

## 2. The signature elements

1. **The ridge** (a row of red triangles). Marks one path or one progress: the Home divider, the
   stages of a repair. At most one per screen.
2. **The relief.** Sharp corners (4px), an ink edge and a hard offset shadow (red in dark). Cards and
   main actions only. Buttons press down into it.
3. **The line is evidence.** These styles are reserved. Never use them as decoration.

   | How we know | Line |
   |---|---|
   | Measured | double |
   | Inspected | solid |
   | Reported | dashed |
   | Manufacturer | dotted |
   | Estimated | wavy |

   The words are always shown. A line or colour never carries meaning alone.
4. **The pattern.** Mirrored nested diamonds drawn from a seed (a shop slug, a device code), so each
   shop has its own cover or avatar without a photo. A real photo always wins.
5. **The verified corner.** A gold triangle, only for shops with tier `verified` or `trusted`.
   Never bought, never promotional, never decorative.
6. **Before and after.** Two equal photos in a red frame, each named on the picture (`.rk-pair`).

## 3. Colour

Use meaning, not hex. Web: `var(--surface)`, `--card`, `--muted`, `--text`, `--text-muted`,
`--accent` (text), `--fill` and `--on-fill` (buttons), `--border`. Mobile: `useTheme()`.

| Colour | Role |
|---|---|
| Ridge black (the `teal` scale; the name is kept for compatibility) | Text, main actions in light |
| Lime plaster | Light page background |
| Red ochre (`thread`) | Ridges, focus rings, link text, and main actions in dark |
| Yellow ochre (`gold`) | Verification, the pattern, the one action on the dark home band |
| Leaf green | Renewal, success, WhatsApp |

- Text contrast is at least 4.5:1 in both themes. Token tests check the theme colours.
- On mobile, `primary` is a text colour. Buttons use `fill`.
- Check every screen in light and dark before merge.
- Do not bring in a new raw palette such as `pink-200`. Add any new tint to the tokens, with its dark
  value in `scripts/build-css.ts`.

## 4. Type

- Headings: Unbounded 600, wrapping freely. Body on web: Figtree 400 and 600. Body on mobile: system font.
- Body text is 16px; nothing below 12px. Screens must survive 200% text size.
- One page heading per screen. Sentence case. No all-capitals.
- Kinyarwanda and French often run longer than English: let text wrap.

## 5. Layout and touch

- 4-point spacing grid. Touch targets at least 48px.
- One filled main action per view. Contact rows (Call, WhatsApp) are the exception.
- Design for a 360px-wide phone first.

## 6. Motion

Motion answers an action and settles within 200ms. Honour reduced motion. No looping animation,
parallax or autoplay.

## 7. Data and performance

- No blur, gradient, hero video or decorative raster image. A test checks blur and gradients.
- Public shop pages stay free of client JavaScript and within 150KB on first load.
- Brand parts are CSS, SVG or plain views. A new font or image states its size in the pull request.

## 8. Writing

Plain, short and honest. Say how a number is known. All copy goes through `@rekebo/i18n` in
Kinyarwanda, English and French.

## 9. Pull request checklist

- [ ] Uses tokens and shared components; no new hex values in screens.
- [ ] Looked at in light and dark, at 360px wide.
- [ ] At most one ridge.
- [ ] Gold corner only where verification is real.
- [ ] Token tests, web budget and mobile bundle budget pass.

## 10. Not yet done

- Many older screens still style elements by hand; move them to shared components when touched.
- The mobile app uses the system font for body text.
- A few mobile badge colours are still hard-coded in `mobile/src/ui/extra.tsx`.
- There is no final logo. The nested-diamond mark (`.rk-mark`) is a working mark.
- Search for existing trademarks before claiming the name or mark publicly.
