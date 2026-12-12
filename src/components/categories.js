// The self-improvement categories used to group trajectories 41–80.
export const CATEGORIES = [
  { id: 'harness', label: 'Harness Weights', settings: ['S2'] },
  { id: 'weights', label: 'Model Weights', settings: ['S1'] },
  { id: 'skill', label: 'Skill', settings: ['S3'] },
  { id: 'prompt', label: 'Prompt', settings: ['S4'] },
];

// Name of a trajectory without its task number or code count, e.g. "LibreOffice Calc · 0326d92d · iter_2",
// "sympy-18199 · iter_002" or "financial-document-processor · iter_0_baseline_kira".
export function trajectoryLabel(t) {
  const id = t.task_id.includes('__') ? t.task_id.split('__').pop()
    : t.task_id.includes('.') ? t.task_id.split('.').pop().slice(0, 8)
      : t.task_id;
  const name = id === t.task_family ? id : id.startsWith(t.task_family) ? id : `${t.task_family} · ${id}`;
  return `${name} · ${t.iteration}`;
}

// Step ranges where a code was applied, e.g. "5, 6–21".
export const codeSteps = (t, code) => t.codes.filter((c) => c.type === code)
  .map((c) => (c.step === c.end_step ? `${c.step}` : `${c.step}–${c.end_step}`)).join(', ');
