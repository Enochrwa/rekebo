# Ubudozi: the Rekebo design rules

**Idea: a good repair is visible and honest.** *Ubudozi* is stitching. Where other products hide the
join, Rekebo shows it: a stitched line, one tight corner, and a line style that says how we know
something. The hills behind it are drawn from a seed, so each shop gets its own landscape.

These rules apply to every web and mobile screen. To break a rule, change the rule first, in the same
pull request, and say why.

## 1. Where it lives

| What | File |
|---|---|
| Colours, theme colours by meaning, space, radius, type, motion | `packages/design-tokens/src/index.ts` |
| Hill geometry shared by web and mobile | `packages/design-tokens/src/hills.ts` |
| Generated CSS (never edit by hand) | `packages/design-tokens/theme.css` |
| Web shapes, line language, fonts, dark overrides | `packages/design-tokens/ubudozi.css` |
| Web components | `frontend/src/components/ui` (`Hills`, `Button`, `TruthLabel`) |
| Mobile theme and brand parts | `mobile/src/ui` (`useTheme`, `mended`, `Hills`, `Seam`, `Card`) |

After editing tokens: `pnpm --filter @rekebo/design-tokens build:css && pnpm --filter @rekebo/design-tokens test`.

## 2. The signature elements

1. **The seam** (stitched raspberry line). Marks one path or one progress: the Home divider, the
   stages of a repair. At most one per screen.
2. **The mended corner.** Three soft corners (18px) and one tight (4px, bottom right). Cards and main
   actions only. Not on inputs, chips or images.
3. **The line is evidence.** These styles are reserved. Never use them as decoration.

   | How we know | Line |
   |---|---|
   | Measured | double |
   | Inspected | solid |
   | Reported | dashed |
   | Manufacturer | dotted |
   | Estimated | wavy |

   The words are always shown. A line or colour never carries meaning alone.
4. **The horizon.** Layered hills and a sun, seeded from a slug or code. Use it as a shop cover or
   avatar when there is no photo, and once on Home. A real photo always wins.
5. **The verified corner.** A gold triangle, only for shops with tier `verified` or `trusted`.
   Never bought, never promotional, never decorative.

### Added in Sprint 31

These build on the five elements above.

6. **The mending path.** A stitched way from the foot of a shop's hills to its sun, drawn from the
   same seed (`hillScene().trail`). It is on the web, mobile and the WhatsApp status picture.
7. **Unpick to compare.** On a story's own screen, before and after share one frame and the seam
   between them can be dragged. Lists and the no-JavaScript shop page use two photos sewn side by
   side. The slider works with touch, arrow keys and a screen reader.
8. **Patches.** Counts sewn onto cards (`.rk-patch`). Only a patch that waits for the person takes
   the fill colour.

Stitches are short raspberry thread on a surface. Never put them under words: under words, a dashed
line means "Reported".

## 3. Colour

Use meaning, not hex. Web: `var(--surface)`, `--card`, `--muted`, `--text`, `--text-muted`,
`--accent` (text), `--fill` and `--on-fill` (buttons), `--border`. Mobile: `useTheme()`.

| Colour | Role |
|---|---|
| Indigo night (the `teal` scale; the name is kept for compatibility) | Text, main actions, night theme |
| Warm paper | Light page background |
| Raspberry (`thread`) | The seam and focus rings. Never a button fill or body text |
| Gold | Verification and the sun. Existing badges and estimates keep their amber tints |
| Leaf green | Renewal, success, WhatsApp |

- Text contrast is at least 4.5:1 in both themes. Token tests check the theme colours.
- On mobile, `primary` is a text colour. Buttons use `fill`.
- Check every screen in light and dark before merge.
- Do not bring in a new raw palette such as `pink-200`. Add any new tint to the tokens, with its dark
  value in `scripts/build-css.ts`.

## 4. Type

- Headings: Bricolage Grotesque 700. Body on web: Figtree 400 and 600. Body on mobile: system font.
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
- [ ] At most one seam.
- [ ] Gold corner only where verification is real.
- [ ] Token tests, web budget and mobile bundle budget pass.

## 10. Not yet done

- Many older screens still style elements by hand; move them to shared components when touched.
- The mobile app uses the system font for body text.
- A few mobile badge colours are still hard-coded in `mobile/src/ui/extra.tsx`.
- The signed-in web navigation still scrolls sideways on phones.
- There is no final logo. The sewn-crack mark (`.rk-mark`) is a working mark.
- Search for existing trademarks before claiming the name or mark publicly.
