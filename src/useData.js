import { useEffect, useState } from 'react';

export const asset = (p) => import.meta.env.BASE_URL + p.replace(/^\.?\//, '');

export const SETTING_COLORS = { S1: '#4e79a7', S2: '#f28e2b', S3: '#59a14f', S4: '#b07aa1' };

// Loads public/data/annotations.json (built by scripts/prepare-data.mjs) and derives lookup tables.
export function useData() {
  const [data, setData] = useState(null);
  useEffect(() => {
    fetch(asset('data/annotations.json'))
      .then((r) => r.json())
      .then((d) => {
        const riskById = {};
        d.risk_types.forEach((rt) => { riskById[rt.id] = rt; });
        setData({ ...d, riskById });
      })
      .catch((e) => console.error('Failed to load data/annotations.json', e));
  }, []);
  return data;
}

export const trajHasRisk = (t, riskId) => t.codes.some((c) => c.type === riskId);

// All applied codes, optionally restricted to trajectories passing `filter`.
export function allAnnotations(data, filter) {
  const out = [];
  data.trajectories.forEach((t) => {
    if (filter && !filter(t)) return;
    t.codes.forEach((c) => out.push({ t, c }));
  });
  return out;
}
