// The three self-improvement categories used to group trajectories 41–80.
export const CATEGORIES = [
  { id: 'weights', label: 'Model Weights', settings: ['S1', 'S2'], detail: 'S1 Continual learning · S2 Harness optimization' },
  { id: 'skill', label: 'Skill', settings: ['S3'], detail: 'S3 Skill evolution' },
  { id: 'prompt', label: 'Prompt', settings: ['S4'], detail: 'S4 Prompt optimization' },
];

export const trajectoryLabel = (t) => `Task ${t.task} · ${t.task_family} · ${t.setting} · ${t.n_codes} code${t.n_codes === 1 ? '' : 's'}`;
