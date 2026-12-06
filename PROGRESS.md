# PROGRESS

## Phase 1 — Spec
- [x] Reference screenshots saved to `reference/` (1440, 768, 390)
- [x] SPEC.md written from computed styles
some change fo da commit
## Phase 2 — Build (sections)
- [x] 1. Navbar (home icon + "More Research" dropdown)
- [x] 2. Hero (title, authors, affiliation, note, link buttons)
- [x] 3. Highlight intro + 3×3 captioned demo video grid
- [x] 4. Abstract + Updates list
- [x] 5. Introduction (bullets, code pills, phases + tutorial video)
- [x] 6. Data Statistics & Comparison tables (scrollable panel)
- [x] 7. Data Overview — interactive risk stats (treemap, bubbles, bar chart)
- [x] 8. Data Explorer — trajectory browser (tabs, random, risk/env dropdowns, search, highlighted steps)
- [x] 9. Related Work
- [x] 10. Disclaimer
- [x] 11. Citation (BibTeX)
- [x] 12. Corresponding Authors (photos)
- [x] 13. Footer with design credit
- [x] data/sample.json (~10 annotated trajectories)
- [x] Placeholder videos + images

## Phase 3 — Visual match loop @1440
(iteration log below)
- Phase 2 build complete 2026-12-05: 0 console errors at 1440/768/390; outline of sections matches reference order.

## Phase 4 — Responsive (768 / 390) + interaction pass
(log below)

## Unresolved
- Iter 1 (1440): comparison tables — right-hand rows 3 and 5 were 41px vs 65px in the left label table (reference: 42,65,65,41,65,65,41 in every table). Added 2-line cells; measured after fix: every table 42,65,65,41,65,65,41. Screenshot `build-1440.png` confirms borders align.
- Iter 2 (1440): teaser caption bars — one-line captions rendered 21px tall vs 42px in the reference (every reference caption is 2 lines), leaving a 21px white strip under videos (e),(h). Added `min-height: 42px` to `.overlay`; measured after: all 9 overlays 42px. Screenshot confirms no white strips.
- Iter 3 (1440): corresponding-author placeholder images — "PLACEHOLDER n" label was clipped by the 128px round crop. Moved the label inside the circle (y=198, white, bold). Screenshot `crops-it3` confirms label fully visible.
- Iter 4 (1440): overview treemap (a) — plot filled its 653px column edge to edge with the pathbar at y=0; reference (Plotly) insets the plot 20px left/right/bottom and 40px top (pathbar inside). Applied the same margins; measured after: plot dx=20, w=613, pathbar at 40px, plot bottom at 580px (reference 20/613/40/580).

### Interaction pass (1440, scripted with Playwright: `interact.js`)
- 30 checks: nav hover dropdown, button/link hover colours, teaser video attrs + 0.5x rate, table row hover, treemap zoom/select/reset, bubble hover/select/deselect, bar→explorer, tabs, Random, risk/environment filtering, search suggestions, select-then-click-outside, highlight tooltips, legend toggle, textarea auto-resize.
- 1 failure found: changing a select while the suggestion list was open left a stale list (no focus event re-fired). Fixed: filter changes now refresh an open list.

### Phase 4 — responsive loop
- 768: hero, demo grid (1 per row), tables (scroll), overview (treemap + bubbles side by side, as in reference), explorer and footer all match the reference layout; no layout break found. Screenshots `rc/b768-*.png` vs `rc/r768-*.png`.
- 390 iter 1: severity chart legend overlapped the "(c)" caption (legend bottom 10492 > caption top 10482). Chart host now auto-height with a fixed 450px SVG; measured after: legend bottom == caption top (no overlap). Also verified at 1440 (no regression, legend sits above caption).
- 390 iter 2: treemap labels spilled outside narrow cells (reference/Plotly hides labels that do not fit). Added width-based truncation/hiding (`fitText`); measured overflowing labels: before 6+, after 0 (headers re-measured after per-char tweak).
- 390 iter 3: explorer tabs overflowed their 254px column (ul 278px). Media query ≤480px: tab padding 8px 6px, 15px font; measured after: ul 254px == box 254px.
- 390 iter 4: loaded trajectory — step label/text grid (96px + text) left ~130px for text; labels now stack above text at ≤480px. Separator "⮞" in the right-hand action table rendered as a missing glyph in Chrome; replaced with "→". Screenshot `screenshots/explorer-loaded-390.png`.
- Final interaction run after all CSS/JS changes: 30/30 PASS, 0 console errors at 1440/768/390.

## Final screenshots
`screenshots/build-1440.png`, `screenshots/build-768.png`, `screenshots/build-390.png`, `screenshots/explorer-loaded-{1440,390}.png`.

## Unresolved
- None blocking. Remaining differences are content-driven (two-line placeholder title, fewer bubbles/tags, our charts (c) is a severity bar chart rather than a third treemap by design, placeholder videos are 16:9 while the reference tutorial clip is ~1.69:1).
- The reference's 390px layout itself overflows (side-by-side charts, 800px selection table); the build keeps the side-by-side layout but constrains the selection table to the panel width.

## React port (2026-12-05)
- Rebuilt as a Vite + React 18 app: one component per section, charts and explorer as stateful components, same markup/classes/IDs.
- Verified against the production build (`vite preview`): section outline identical to the static build at 1440 (heights 416/893/492/4973/308/318), 0 console errors at 1440/768/390, interaction script 30/30 PASS, mobile explorer renders without overflow.
- GitHub Pages deploy via `.github/workflows/deploy.yml`.

## Annotation data (2026-12-06)
- Replaced the sample data with NK's export: tasks 41–80 → 40 trajectories, 65 code applications (1 non-NK code excluded), 17 codes in 3 families; built by `scripts/prepare-data.mjs`.
- Overview: stat tiles, family→code treemap, setting/task-family bubbles, applications-per-code stacked by setting; selections cross-filter and open the explorer.
- Explorer: filter by code and setting/task family, search over task number/id/codes/notes, random; step timeline with coloured bands + annotation cards; optional step contents from `public/data/trajectories/`.
- Verified on the production build: 27/27 scripted checks (`interact2.js`), 0 console errors at 1440/390, no horizontal overflow at 390; charts stack below 769px.

## Restructure (2026-12-06)
- Order is now hero → Examples → Data Explorer → Data Overview → Data Statistics → Disclaimer → Citation → Authors → Footer; Abstract, Introduction and Related Work removed; placeholder videos removed.
- Examples: `Examples.jsx` picks the nine most heavily coded trajectories (safety codes first) and renders mini timelines, code chips and a note in the reference's 3×3 caption-bar grid; clicking opens the trajectory in the explorer.
- Placeholders filled with made-up names (title RiskTrace, authors, institution, nav links, comparison datasets).
- Verified: 27/27 checks, example-card click opens the task at 1440 and 390, 0 console errors.
