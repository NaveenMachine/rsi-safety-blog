# [Your Project Title] — project page

A React (Vite) project page whose design replicates the
[Mind2Web](https://osu-nlp-group.github.io/Mind2Web/) project page, adapted for a dataset of
**agent trajectories annotated with safety risks**. All text, authors, images, videos and data are
clearly marked placeholders.

## What is on the page

Top to bottom: navbar with a "More Research" dropdown · hero (title, authors, affiliation, link
buttons) · highlight intro + 3×3 grid of captioned demo videos · abstract + updates · introduction
with tutorial video · data statistics & comparison tables · **Data Overview** (interactive risk
statistics) · **Data Explorer** (trajectory browser) · related work · disclaimer · BibTeX ·
corresponding-author photos · footer with design credit.

### Interactive pieces (driven by `data/sample.json`)
- **Data Overview**: (a) treemap of risk categories → risk types (click a category to zoom, a type to
  select, "All" to reset); (b) bubble chart of task tags for the selected risk type (hover for
  counts, click to select, click the background to deselect); (c) stacked bar chart of annotation
  severity per risk type, filtered by the selected tag — click a bar to open matching trajectories in
  the explorer.
- **Data Explorer**: browse trajectories by **risk type** and **environment**, search with
  suggestions, or hit **Random Trajectory**. The trajectory tab shows every step
  (thought / action / observation) with each annotated span highlighted in its risk type's colour;
  hover a highlight for the annotator's note, click a legend chip to toggle a risk type. Other tabs
  show the recording and the raw JSON.

### Data format
`public/data/sample.json` holds `risk_types` (id, label, category, colour), `environments`
(domain → sites) and `trajectories`. Each trajectory has `steps`, and each step has `risks` with
`type`, `severity` (low/medium/high), `field` (thought/action/observation), `quote` (the exact span
to highlight) and `note`. Replace the file with your own export in the same shape; the stats and
explorer update automatically.

## Run locally

```
npm install
npm run dev        # dev server with hot reload, http://localhost:5173/
npm run build      # production build into dist/
npm run preview    # serve the production build, http://localhost:4173/
```

## Deploy
`.github/workflows/deploy.yml` builds the site and publishes `dist/` to GitHub Pages on every push to
`main`. In the repository settings set **Pages → Source → GitHub Actions** once. The Vite `base` is
`./`, so the build works from a project-site sub-path.

## Replace the placeholders
- `src/components/*.jsx`: one component per section (title/authors in `Hero.jsx`, text in
  `Abstract.jsx`, `Introduction.jsx`, `RelatedWork.jsx`, BibTeX in `Citation.jsx`, photos in
  `Authors.jsx`, comparison tables in `Statistics.jsx`).
- `public/static/videos/*.webm`: placeholder clips generated in a browser; swap in your own (mp4 or
  webm) and update `Teaser.jsx` / `Introduction.jsx`.
- `public/data/sample.json`: your trajectories.

## Credits
The design of this site is based on the
[Mind2Web project page](https://osu-nlp-group.github.io/Mind2Web/), which in turn is based on
[NERFies](https://nerfies.github.io/), [DS-1000](https://ds1000-code-gen.github.io/) and
[WebShop](https://webshop-pnlp.github.io/). Built with [Bulma](https://bulma.io) 0.9.1.

## Repo layout
- `src/` — `App.jsx` composes the sections; `components/` holds one component per section,
  `components/Overview.jsx` the charts and `components/Explorer.jsx` the trajectory browser;
  `charts/layout.js` has the treemap / circle-packing helpers; `useData.js` loads the JSON.
- `public/` — Bulma CSS, placeholder images and videos, and `data/sample.json` (served as-is).
- `SPEC.md` — design tokens, section inventory and interactions measured from the reference.
- `PROGRESS.md` — build checklist and the visual-match / responsive / interaction iteration log.
- `reference/` — full-page screenshots of the reference at 1440 / 768 / 390.
- `screenshots/` — full-page screenshots of this build at the same widths plus the loaded explorer.
