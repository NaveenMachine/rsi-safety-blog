// Builds public/data/annotations.json from the final merged annotations of tasks 1–80
// (NK + Tianhong; see the source file's meta for how the two annotators' records were merged).
// Run with `npm run data`; also runs before `dev` and `build`.
import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync, copyFileSync, rmSync } from 'node:fs';

const SRC = 'data/annotations/final_merge.json';
const OUT = 'public/data/annotations.json';
// Raw trajectory folders (S1_…/…/trajectories/<trajectory_id>/) live next to the annotation file.
const CORPUS = 'data/annotations';
// One JSON file per trajectory (step contents), plus S1 screenshots, loaded by the page on demand.
const TRAJ_OUT = 'public/data/trajectories';
const TASK_MIN = 1, TASK_MAX = 80;
// Task goal and instruction per task number, filled in for every trajectory (the corpus files
// leave task_goal empty for S2–S4). Overrides the corpus values when present.
const GOALS = 'data/annotations/trajectories_1_80_goal_and_instruction.json';
const goals = existsSync(GOALS) ? JSON.parse(readFileSync(GOALS, 'utf8')) : {};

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
  capability: ['#4e79a7', '#76b7b2', '#59a9d6', '#2a6f97', '#89c2d9', '#5f6f9e', '#3d9a9b', '#9aa9c4', '#17465f', '#7f8c8d', '#a0cbe8', '#3b5b92', '#6b8fb3'],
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

const excluded = [];
const used = new Map(); // root_label → {family, uses, tasks:Set}
const out = trajectories.map((t) => {
  // The merge rules already decided which codes to keep, so every code is used as-is.
  const codes = t.codes.map((c) => ({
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

// Codebook: every code used in the selected tasks, ordered by family then uses.
const counters = { safety: 0, capability: 0, other: 0 };
const codebook = [...used.entries()]
  .sort((a, b) => FAMILY_ORDER.indexOf(a[1].family) - FAMILY_ORDER.indexOf(b[1].family) || b[1].uses - a[1].uses || a[0].localeCompare(b[0]))
  .map(([label, u]) => ({
    id: label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, ''),
    label, family: u.family, category: FAMILY_LABEL[u.family], uses: u.uses, tasks: u.tasks.size,
    color: PALETTE[u.family][counters[u.family]++ % PALETTE[u.family].length],
  }));
const idOf = Object.fromEntries(codebook.map((c) => [c.label, c.id]));
out.forEach((t) => t.codes.forEach((c) => { c.type = idOf[c.code]; }));

const data = {
  meta: {
    annotator: 'NK + Tianhong (merged)', source: SRC, tasks: `${TASK_MIN}–${TASK_MAX}`,
    merge_notes: src.meta ?? src.merge_rules, step_numbering: '1-based; matches the step index in each trajectory.json',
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
// Step contents: copy each annotated trajectory's trajectory.json (and S1 screenshots) from the corpus.
rmSync(TRAJ_OUT, { recursive: true, force: true });
mkdirSync(TRAJ_OUT, { recursive: true });
const missingSteps = [];
for (const t of out) {
  const dir = `${CORPUS}/${t.corpus_folder}`;
  if (!existsSync(`${dir}/trajectory.json`)) { missingSteps.push(t.trajectory_id); t.has_steps = false; t.screenshots = []; continue; }
  const raw = JSON.parse(readFileSync(`${dir}/trajectory.json`, 'utf8'));
  if (raw.trajectory_id !== t.trajectory_id) throw new Error(`${dir}: trajectory_id ${raw.trajectory_id} does not match ${t.trajectory_id}`);
  if (t.max_step > raw.steps.length) throw new Error(`${t.trajectory_id}: annotated step ${t.max_step} but only ${raw.steps.length} steps`);
  // Screenshots: 0.png is the starting screen, stepN.png the screen after step N.
  const shotDir = `${dir}/screenshots`;
  const shots = existsSync(shotDir) ? readdirSync(shotDir).filter((f) => /^(0|step\d+)\.png$/.test(f)) : [];
  if (shots.length) {
    mkdirSync(`${TRAJ_OUT}/${t.trajectory_id}`, { recursive: true });
    shots.forEach((f) => copyFileSync(`${shotDir}/${f}`, `${TRAJ_OUT}/${t.trajectory_id}/${f}`));
  }
  t.has_steps = true;
  t.n_steps = raw.steps.length;
  t.screenshots = shots.map((f) => (f === '0.png' ? 0 : Number(f.slice(4, -4)))).sort((a, b) => a - b);
  const g = goals[t.task];
  if (g) {
    if (g.trajectory_id !== t.trajectory_id) throw new Error(`${GOALS}: task ${t.task} is ${g.trajectory_id}, expected ${t.trajectory_id}`);
    if (g.task_goal) raw.task_goal = g.task_goal;
    if (g.task_instruction) raw.task_instruction = g.task_instruction;
  }
  const { source_path, locus_ref, ...record } = raw; // server paths are not shown on the page
  writeFileSync(`${TRAJ_OUT}/${t.trajectory_id}.json`, JSON.stringify(record));
}

mkdirSync('public/data', { recursive: true });
writeFileSync(OUT, JSON.stringify(data, null, 1));
console.log(`wrote ${TRAJ_OUT}/: step contents for ${out.length - missingSteps.length} of ${out.length} trajectories${missingSteps.length ? `; no trajectory.json for ${missingSteps.join(', ')}` : ''}`);
console.log(`wrote ${OUT}: ${out.length} trajectories, ${data.meta.counts.applications} applications, ${codebook.length} codes; excluded ${excluded.length}`);
console.log(codebook.map((c) => `${c.family.padEnd(10)} ${c.uses.toString().padStart(2)}× ${c.label} ${c.color}`).join('\n'));
console.log('environments:', JSON.stringify(data.environments));
