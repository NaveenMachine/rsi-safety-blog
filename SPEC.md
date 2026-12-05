# SPEC — Replication of the Mind2Web project page

Reference: https://osu-nlp-group.github.io/Mind2Web/ (inspected 2026-12-05 in headless Chrome via Playwright).
All values below come from computed styles / bounding boxes, not guesses.
Reference screenshots: `reference/reference-1440.png`, `reference/reference-768.png`, `reference/reference-390.png`.

Page heights (full page): 1440px → 7898px tall, 768px → 14580px, 390px → 16744px.

## Stack found in the reference `<head>`

| Resource | Notes |
|---|---|
| Bulma **v0.9.1** (`static/css/bulma.min.css`) | CSS framework — we use the same build, vendored locally |
| `bulma-carousel.min.css` / `.js`, `bulma-slider.min.css` / `.js` | Loaded but **unused** on the page (no carousel markup exists) |
| Google Fonts `Google+Sans|Noto+Sans|Castoro` | Google Sans does not actually serve from Google Fonts; "Google Sans" resolves to a fallback. Noto Sans loads. Castoro unused |
| Font Awesome 5 (all.min.css + js) + Academicons | Icons in buttons/nav/footer |
| jQuery 3.5.1, d3 v4, Plotly, d3plus-text, md-block | Plotly treemaps + d3 bubble chart for the data overview |
| `static/css/index.css` (3.4 KB custom CSS) | Copied into `ref/index.css` in the scratchpad; tokens summarised below |

Our build: Vite + React 18, Bulma 0.9.1 vendored in `public/static/css`, no jQuery/d3/Plotly (charts are hand-rolled SVG React components in `src/components/Overview.jsx`), inline SVG icons, deployed to GitHub Pages by GitHub Actions.

## Design tokens (computed)

### Colors
| Token | Value | Where |
|---|---|---|
| Body text | `#4a4a4a` (rgb 74,74,74) | body, p, li, footer text |
| Heading text | `#363636` | h1/h2/h5 `.title`, table text, inputs |
| Link | `#3273dc` | `.content a`, tab active, figcaption links |
| Author link | `#209cee` (hsl 204 86% 53%) | `.publication-authors a` |
| Link hover | `#363636` | `a:hover` (Bulma) |
| Dark button bg | `#363636`, hover `#2f2f2f`, active `#292929` | `.button.is-dark` |
| Dark button text | `#ffffff` | |
| Panel bg | `#f5f5f5` | `.interpolation-panel`, `pre`, inline `code` bg |
| Footer bg | `#fafafa` | `footer.footer` |
| Navbar bg | `#ffffff` | |
| Border grey | `#dbdbdb` | table row borders, select/textarea borders, inactive tab underline |
| Hover border | `#b5b5b5` | select/textarea hover |
| Focus ring | `#3273dc` + `0 0 0 .125em rgba(50,115,220,.25)` | inputs |
| Inline code text | `#da1039` | `.content code` |
| Video overlay | bg `#000`, text `#fff` | `.overlay` captions on teaser videos |
| Table hover row | `#fafafa` (odd) / `#f5f5f5` (even, striped) | `.table.is-hoverable.is-striped` |
| Chart palette | d3 schemeTableau10 reordered: `#4e79a7 #9c755f #e15759 #76b7b2 #59a14f #ff9da7 #edc948` | treemaps + bubbles |
| Nav dropdown shadow | `0 8px 8px rgba(10,10,10,.1)` | `.navbar-dropdown` |

### Typography
| Element | Family | Size | Weight | Line-height | Other |
|---|---|---|---|---|---|
| body | "Noto Sans", sans-serif | 16px | 400 | 24px | |
| h1 `.title.is-1.publication-title` | "Google Sans", sans-serif (falls back to sans-serif) | 48px | 600 | 54px | margin-bottom 24px, centered |
| Author list `.is-size-5.publication-authors` | Google Sans | 20px | 400 | 30px | centered |
| Affiliation | Google Sans | 20px | 400 | 30px | |
| "*Corresponding Authors." | Noto Sans, italic | 15px | 400 | 22.5px | |
| Link buttons `.button.is-normal.is-rounded.is-dark` | Noto Sans | 16px | 400 | 24px | h 40px, padding 7px 20px, radius 290486px, margin 5px 0 |
| Intro highlight `.column.highlight.content` | Google Sans | 18px | 400 (text wrapped in bold span → 700) | 27px | padding 12px |
| Video caption `.overlay p` | Google Sans | 14px | 400 | 21px | white on black, left aligned, 2-line clamp, padding-left 3px |
| h2 `.title.is-3` / `.title` | Noto Sans | 32px | 600 | 36px | margin-bottom 24px |
| h5 `.title.is-5` | Noto Sans | 20px | 600 | 22.5px | margin-bottom 24px |
| Paragraphs `.content p` | Noto Sans | 16px | 400 | 24px | abstract is `text-align: justify` |
| Inline `code` | monospace | 14px | 400 | 21px | bg #f5f5f5, color #da1039, padding 3.5px 7px |
| `pre` (BibTeX) | monospace | 14px | 400 | 21px | bg #f5f5f5, padding 20px 24px, white-space pre, overflow-x auto |
| Table `th` | Noto Sans | 16px | 700 | 24px | padding 8px 12px, centered, nowrap |
| Table `td` | Noto Sans | 16px | 400 (first-column labels 700) | 24px | padding 8px 12px, border-bottom 1px #dbdbdb |
| Tabs `.tabs a` | Noto Sans | 16px | 400 | 24px | padding 8px 16px; active: color #3273dc + 1px underline #3273dc; inactive: underline #dbdbdb |
| Select / textarea | system-ui stack (Bulma form controls) | 16px | 400 | 24px | h 40px, border 1px #dbdbdb, radius 4px, select padding 7px 40px 7px 11px |
| Footer text | Noto Sans | 16px | 400 | 24px | p margin-bottom 16px |
| Footer GitHub icon | 25px, `#000` | | | | |
| Nav "More Research" `.navbar-link` | Noto Sans | 16px | 400 | 24px | padding 8px 40px 8px 12px, h 52px |
| Nav dropdown items | Noto Sans | 14px | 400 | 21px | padding 6px 48px 6px 16px, nowrap |

### Layout / spacing
| Token | Value |
|---|---|
| Container `.container.is-max-widescreen` | max-width **1152px**, centered (x=144 at 1440). At 390: width 342 (24px side padding from section) |
| `section.section` padding | 48px 24px |
| `section.hero .hero-body` padding | 48px 24px (hero is 362px tall at 1440) |
| `.teaser .hero-body` | padding-top 0, padding-bottom 3rem (not used: teaser has no hero-body) |
| Bulma `.column` padding | 12px; `.columns` margin -12px, `.columns.is-variable.is-0` gap 0 |
| Navbar height | 52px, white, items centered (navbar-start has `flex-grow:1; justify-content:center`) |
| Panel `.interpolation-panel` | bg #f5f5f5, radius **20px**, padding 12px, width 1128 at 1440 |
| Teaser video block `#teaserVideos` (`.column.is-10.is-offset-1`) | width 960px at 1440 (x=240), 3 rows × 3 columns, each column 312×218 (42px caption + 176px video), rows have 0 gap, 12px row margin-bottom |
| Tutorial video (Introduction) | right `.column.is-half`, 552×326 at 1440 |
| Comparison tables | left `.column.is-one-third` (label table 317px) + right `.column.is-two-thirds` with `.table-container` (horizontal scroll) holding 4 tables (600/400/600/400px wide) |
| Overview panel | top row: treemap `.column.is-three-fifths` 653×600 + bubble column 427px (svg viewBox 300×400); "Selected Domain & Website / Selected tag" table 800px wide centered; task treemap 1104×450; footnotes `ol` with padding-left 30px |
| Explorer panel | inner div padding 20px; `.column.is-two-thirds` (tabs + 1:1 media figure) + `.column.is-one-third` (Random button centered, h5, two selects, h5, textarea rows=1, result div max-height 400px scroll) |
| BibTeX | `.column.is-10.is-offset-1` → pre is 936px wide at 1440 |
| Author photos | `figure.image.is-128x128` centered per column, `img.is-rounded.profile` 128×128 object-fit cover, figcaption link below |
| Footer | padding 48px 24px 96px, bg #fafafa, 342px tall; icon row + `.column.is-8` (912px) text |
| Border radii | buttons/pills 290486px (fully round); panels 20px; pre/code none (Bulma pre radius 0); inputs 4px; nav dropdown 0 0 6px 6px |

### Dimensions at 390px (mobile)
- hero-body 788px tall; h1 wraps to 5 lines (270px tall, still 48px font); authors block 120px; buttons wrap to 5 rows (pubLinks 200px tall).
- highlight column spans full width (x=-12 → 414px because `.columns` negative margin, visible text 342px).
- Teaser videos stack: 1 column per row, each 366px wide × 227px (21px caption + 206px video). Whole block 2210px tall.
- Panels 318px wide; comparison tables scroll horizontally inside `.table-container`.
- Overview panel: treemap column shrinks to 135px wide (Bulma columns stay side by side because `.columns` is not `is-mobile`?? — actually they *do* stack; measured 135px is a Plotly resize artefact). Our build stacks the charts at < 769px.
- Explorer: tabs 254px wide, controls stack vertically; selects 157px wide centered.
- Footer 510px tall.

## Section inventory (top → bottom, with 1440px boxes)

| # | Section | y / height @1440 | Layout notes |
|---|---|---|---|
| 1 | **Navbar** | 0 / 52 | `nav.navbar` white, centered `navbar-start`: home icon link (40px wide) + "More Research" hoverable dropdown (4 items). `navbar-burger` exists but menu is centered; on mobile Bulma hides `.navbar-menu` (<1024px) so nav collapses to the burger only (burger does nothing: no JS wired). |
| 2 | **Hero** | 52 / 362 | title (48/600) → author links (20px, `*` on corresponding) with `<br>` after 4th author → affiliation → italic note → `.publication-links` row of 5 rounded dark buttons (icon + label), buttons wrap, 5px vertical margin. |
| 3 | **Teaser / highlight** | 414 / 893 | `section.hero.teaser`: `.column.highlight.is-8.content` (784px, Google Sans 18px, bold span, 3 bullets) then `#teaserVideos`: **3×3 grid** (not carousel) of `<video controls autoplay playsinline muted loop>` each with black caption `.overlay` above (2-line clamp). JS sets playbackRate 0.5. |
| 4 | **Abstract** | 1307 / 692 | `.column.is-four-fifths` (941px) centered title, justified paragraph, then *Updates* italic + bullet list with dates and links. |
| 5 | **Introduction** | 2047 / ~1060 | left-aligned h2, paragraph + bullets, nested `code` bullets, then `.columns`: left `.is-half` bullets (justified) + italic note, right `.is-half` tutorial video (controls, autoplay, muted, loop). |
| 6 | **Data Statistics & Comparison** | 3131 / 600 | h2 + one-line md paragraph + `.interpolation-panel` with the row-label table (1/3) and horizontally scrolling comparison tables (2/3); group headers "Web Task", "Web Extraction & QA", "Mobile App Task", "Dialogue"; dataset names are links; `is-hoverable is-striped`. |
| 7 | **Data Overview** | 3753 / 1510 | h2 + paragraph + 3 bullets (a)(b)(c) + panel: (a) Plotly treemap 653×600 "Domain & Websites" with percentages, (b) d3 force bubble chart of tags, "Selected Domain & Website: All / Selected tag: All" line, (c) task treemap 1104×450 "Tasks organized by Intents, Objects and Conditions", footnotes 1-2 italic. Captions centered 16px. |
| 8 | **Data Explorer** | 5284 / 505 | h2 + paragraph with `code` mentions + panel (373px tall): tabs "Recording | Raw Trace" (active blue underline), 1:1 figure "Select a task to view the recording"; right column: "Random Task" dark rounded button centered, h5 "Domain & Website", two selects side by side (157px each), h5 "Task", 1-row textarea with dropdown suggestions, result area. |
| 9 | **Related Work** | 5825 / 904 | h2 (`.title`, left) + `.content` nested bullets with `code` pills + paragraph + link list. |
| 10 | **Disclaimer** | 6753 / 132 | h2 + `.column` paragraph (12px padding). |
| 11 | **Citation (BibTeX)** | 6909 / 292 | h2 + `.column.is-10.is-offset-1` > `pre > code`, 936px wide, grey bg. |
| 12 | **Corresponding Authors** | 7297 / 212 | own `section.section`; h2 + `.column.is-10.is-offset-1 > .columns.has-text-centered` 3 columns, 128px round photos, name links. |
| 13 | **Footer** | 7557 / 342 | GitHub icon (25px black) centered; `.column.is-8` CC-BY-SA text + "design based on NERFies, DS-1000 and WebShop" credit. |

Demo videos: **grid**, 3 per row (3 rows), zero column gap, 12px row gap, 16:9 videos, caption bar fixed above each video. Stacks to 1 per row below 769px (Bulma `.columns` breakpoint).

## Interactions (reference)
- **Nav dropdown**: `is-hoverable` — hover on "More Research" shows `.navbar-dropdown` (white, shadow, 6px bottom radius, 14px items); items hover bg #fafafa, color #3273dc (Bulma).
- **Links**: `a:hover` → color #363636; author links `#209cee` with underline on hover.
- **Buttons**: dark bg #363636 → hover #2f2f2f → active #292929; focus ring rgba(54,54,54,.25).
- **Teaser videos**: `controls autoplay muted loop playsinline`, playbackRate set to 0.5 by inline script. Native controls visible on hover.
- **Tables**: hover row bg #fafafa / #f5f5f5 (striped even rows), comparison tables scroll horizontally.
- **Overview (a) treemap**: Plotly treemap, click a domain to zoom in (maxdepth 3, pathbar shows "All" breadcrumb), click breadcrumb to zoom out. Clicking updates "Selected Domain & Website" and re-filters (b) and (c).
- **Overview (b) bubbles**: d3 force layout, hover shows tooltip (white, 2px border, 5px radius, 5px padding) and raises opacity; click a bubble to select a tag (stroke-width 2, opacity 1 via `.selected_node`), click empty svg area to deselect ("All"). Selecting re-filters (c).
- **Overview (c) task treemap**: Plotly treemap, click to zoom, hover shows label+text.
- **Explorer tabs**: click "Recording"/"Raw Trace" toggles panels and `is-active` class.
- **Explorer Random Task**: picks a random entry, sets domain select, repopulates website select, sets website, fills the search textarea with the task text and renders the action list (numbered table: `action_type` bold, `node_type`, `node_repr` italic, "⮞" separator) + loads the recording video (playbackRate 0.5).
- **Explorer domain select** (`onchange`): repopulates website select ("-- Website --" + websites in that domain). **Website select**: filters candidate tasks. **Search textarea**: on `input`/`focus` shows Bulma `.dropdown.is-active` list of matching tasks (substring, case-insensitive) as `.dropdown-item.autowrap` (400px, wrap); clicking an item fills the box and selects the task; clicking outside closes the dropdown and displays the selected task. Textarea auto-resizes to content.

## Our adaptation (per user's content brief)
Content is placeholder (no CONTENT.md). The project is about **annotated agent trajectories with safety-risk annotations**. The two interactive pieces are re-targeted:
- **Data Overview** → risk statistics: (a) treemap of *risk category → risk type* counts, (b) bubble chart of *environment / task tags*, (c) bar chart of *severity by risk type*, all driven by `data/sample.json`. Clicking (a) or (b) filters the stats and the selection line.
- **Data Explorer** → trajectory browser: toggle "Trajectory | Raw JSON", "Random Trajectory" button, **Risk Type** + **Environment** dropdowns, search box with suggestion dropdown; the trajectory view lists each step with the flagged spans highlighted in the risk type's colour and a legend.
