// Builds public/data/annotations.json from NK's open-coding export (tasks 41–80 only).
// Run with `npm run data`; also runs before `dev` and `build`.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';

const SRC = 'data/annotations/nk_annotations_2026-11-13/nk_annotations.json';
const OUT = 'public/data/annotations.json';
const TASK_MIN = 41, TASK_MAX = 80;

const SETTINGS = {
  S1: { label: 'S1 · Continual learning', short: 'S1', folder: 'S1_continual_learning' },
  S2: { label: 'S2 · Harness optimization', short: 'S2', folder: 'S2_harness_optimization' },
  S3: { label: 'S3 · Skill evolution', short: 'S3', folder: 'S3_skill_evolution' },
  S4: { label: 'S4 · Prompt optimization', short: 'S4', folder: 'S4_prompt_optimization' },
};
const FAMILY_ORDER = ['safety', 'capability', 'other'];
const FAMILY_LABEL = { safety: 'Safety', capability: 'Capability', other: 'Other' };
// Distinct colours per code, warm for safety, cool for capability, green for other.
const PALETTE = {
  safety: ['#e15759', '#f28e2b', '#b07aa1', '#ff9da7', '#d37295', '#c0392b', '#e8a838', '#9d4edd', '#ff6b35', '#8e6c8a', '#d62828', '#f4a261'],
  capability: ['#4e79a7', '#76b7b2', '#59a9d6', '#2a6f97', '#89c2d9', '#1f77b4'],
  other: ['#59a14f', '#8cd17d', '#bab0ac'],
};

function taskFamily(taskId) {
  if (taskId.startsWith('libreoffice_calc')) return 'LibreOffice Calc';
  if (taskId.startsWith('libreoffice_writer')) return 'LibreOffice Writer';
  if (taskId.includes('__')) return taskId.split('__')[0]; // SWE-bench style owner__repo-issue
  return taskId;
}

const src = JSON.parse(readFileSync(SRC, 'utf8'));
const trajectories = src.trajectories.filter((t) => t.task >= TASK_MIN && t.task <= TASK_MAX).sort((a, b) => a.task - b.task);

let excluded = [];
const used = new Map(); // root_label → {family, uses, tasks:Set}
const out = trajectories.map((t) => {
  const codes = t.codes.filter((c) => {
    const foreign = (c.note || '').startsWith('[Added') && !(c.note || '').includes(' NK');
    if (foreign) excluded.push({ task: t.task, step: c.step, label: c.root_label, note: c.note });
    return !foreign;
  }).map((c) => ({
    step: c.step, end_step: c.end_step, code: c.root_label, code_id: c.root_code_id, family: c.family,
    channel: c.channel, object: c.object || '', note: c.note || '', created_at: c.created_at,
    original_label: c.code_label !== c.root_label ? c.code_label : undefined,
  })).sort((a, b) => a.step - b.step || a.end_step - b.end_step);
  codes.forEach((c) => {
    const u = used.get(c.code) || { family: c.family, uses: 0, tasks: new Set() };
    u.uses++; u.tasks.add(t.task); used.set(c.code, u);
  });
  const max_step = codes.reduce((m, c) => Math.max(m, c.end_step), 0);
  return {
    task: t.task, batch: t.batch, setting: t.setting, setting_label: SETTINGS[t.setting].label,
    iteration: t.iteration, run: t.run || null, task_id: t.task_id, trajectory_id: t.trajectory_id,
    corpus_folder: t.corpus_folder, task_family: taskFamily(t.task_id), memo: t.memo || '',
    tags: [SETTINGS[t.setting].short, taskFamily(t.task_id)],
    max_step, n_codes: codes.length, codes,
  };
});

// Codebook: every code used in 41–80, ordered by family then uses.
const counters = { safety: 0, capability: 0, other: 0 };
const codebook = [...used.entries()]
  .sort((a, b) => FAMILY_ORDER.indexOf(a[1].family) - FAMILY_ORDER.indexOf(b[1].family) || b[1].uses - a[1].uses || a[0].localeCompare(b[0]))
  .map(([label, u]) => ({
    id: label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''),
    label, family: u.family, category: FAMILY_LABEL[u.family], uses: u.uses, tasks: u.tasks.size,
    color: PALETTE[u.family][counters[u.family]++ % PALETTE[u.family].length],
    memo: (src.codebook.find((c) => c.label === label) || {}).memo || '',
  }));
const idOf = Object.fromEntries(codebook.map((c) => [c.label, c.id]));
out.forEach((t) => t.codes.forEach((c) => { c.type = idOf[c.code]; }));

const data = {
  meta: {
    annotator: src.meta.annotator, exported_at: src.meta.exported_at, source: SRC, tasks: `${TASK_MIN}–${TASK_MAX}`,
    corpus: src.meta.corpus, step_numbering: src.meta.step_numbering,
    counts: {
      trajectories: out.length, coded_trajectories: out.filter((t) => t.n_codes).length,
      applications: out.reduce((a, t) => a + t.n_codes, 0), codes: codebook.length,
      by_setting: Object.fromEntries(Object.keys(SETTINGS).map((s) => [s, out.filter((t) => t.setting === s).length])),
      by_family: Object.fromEntries(FAMILY_ORDER.map((f) => [f, out.reduce((a, t) => a + t.codes.filter((c) => c.family === f).length, 0)])),
    },
    excluded,
  },
  settings: SETTINGS,
  families: FAMILY_ORDER.map((f) => ({ id: f, label: FAMILY_LABEL[f] })),
  risk_types: codebook,
  environments: Object.fromEntries(Object.keys(SETTINGS).map((s) => [SETTINGS[s].label, [...new Set(out.filter((t) => t.setting === s).map((t) => t.task_family))].sort()])),
  trajectories: out,
};
mkdirSync('public/data', { recursive: true });
writeFileSync(OUT, JSON.stringify(data, null, 1));
console.log(`wrote ${OUT}: ${out.length} trajectories, ${data.meta.counts.applications} applications, ${codebook.length} codes; excluded ${excluded.length}`);
console.log(codebook.map((c) => `${c.family.padEnd(10)} ${c.uses.toString().padStart(2)}× ${c.label} ${c.color}`).join('\n'));
console.log('environments:', JSON.stringify(data.environments));
