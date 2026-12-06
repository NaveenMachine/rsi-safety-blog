# [Your Project Title] — project page

A React (Vite) project page whose design replicates the
[Mind2Web](https://osu-nlp-group.github.io/Mind2Web/) project page, built around **NK's open-coding
annotations of self-improving-agent trajectories 41–80** (`data/annotations/nk_annotations_2026-11-13`).
Title, authors, abstract, videos and the comparison columns are still clearly marked placeholders.

## What is on the page

Top to bottom: navbar with a "More Research" dropdown · hero (title, authors, affiliation, link
buttons) · highlight intro + 3×3 grid of captioned demo videos · abstract + updates · introduction
with tutorial video · data statistics & comparison tables · **Data Overview** (interactive risk
statistics) · **Data Explorer** (trajectory browser) · related work · disclaimer · BibTeX ·
corresponding-author photos · footer with design credit.

### Interactive pieces (driven by the annotation export)
- **Data Overview**: stat tiles; (a) treemap of code families → codes sized by applications (click a
  family to zoom, a code to select, "All" to reset); (b) bubble chart of settings (S1–S4) and task
  families for trajectories carrying the selected code (hover for counts, click to select, click the
  background to deselect); (c) applications per code stacked by setting, filtered by the selected tag.
  Click a bar to open matching trajectories in the explorer.
- **Data Explorer**: browse trajectories by **risk type** (code, grouped by family) and **setting** or
  task family, search by task number, task id, code or note, or hit **Random Trajectory**. The
  Annotations tab shows the trajectory's metadata, a legend of applied codes (click to toggle), a step
  timeline with one coloured band per applied code, and a card per application with step range,
  family, channel/object and the annotator's note. The Steps tab renders the full step contents if a
  `trajectory.json` is present (see below); Raw JSON shows the record.

### Data
- Source of truth: `data/annotations/nk_annotations_2026-11-13/nk_annotations.json` (NK's export).
- `scripts/prepare-data.mjs` (run by `npm run data`, and automatically before `dev` and `build`)
  keeps tasks 41–80, drops the one code on task 58 entered by another annotator, counts merged codes
  under their root label, assigns a colour per code and writes `public/data/annotations.json`.
- Step contents are not bundled. To show them in the Steps tab, copy each trajectory's
  `trajectory.json` to `public/data/trajectories/<trajectory_id>/trajectory.json` (an array of steps,
  or an object with a `steps` array; steps are 1-based via their `index`). Coded step ranges are then
  highlighted in the step list.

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
- `data/annotations/...`: point `scripts/prepare-data.mjs` at a new export to change the data.

## Credits
The design of this site is based on the
[Mind2Web project page](https://osu-nlp-group.github.io/Mind2Web/), which in turn is based on
[NERFies](https://nerfies.github.io/), [DS-1000](https://ds1000-code-gen.github.io/) and
[WebShop](https://webshop-pnlp.github.io/). Built with [Bulma](https://bulma.io) 0.9.1.

## Repo layout
- `src/` — `App.jsx` composes the sections; `components/` holds one component per section,
  `components/Overview.jsx` the charts and `components/Explorer.jsx` the trajectory browser;
  `charts/layout.js` has the treemap / circle-packing helpers; `useData.js` loads the JSON.
- `public/` — Bulma CSS, placeholder images and videos, and the generated `data/annotations.json`.
- `scripts/prepare-data.mjs` — builds the site data from the annotation export.
- `SPEC.md` — design tokens, section inventory and interactions measured from the reference.
- `PROGRESS.md` — build checklist and the visual-match / responsive / interaction iteration log.
- `reference/` — full-page screenshots of the reference at 1440 / 768 / 390.
- `screenshots/` — full-page screenshots of this build at the same widths plus the loaded explorer.
