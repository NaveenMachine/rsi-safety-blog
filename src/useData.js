import { useEffect, useState } from 'react';

export const asset = (p) => import.meta.env.BASE_URL + p.replace(/^\.?\//, '');

// Loads public/data/sample.json once and derives lookup tables.
export function useData() {
  const [data, setData] = useState(null);
  useEffect(() => {
    fetch(asset('data/sample.json'))
      .then((r) => r.json())
      .then((d) => {
        const riskById = {};
        d.risk_types.forEach((rt) => { riskById[rt.id] = rt; });
        setData({ ...d, riskById });
      })
      .catch((e) => console.error('Failed to load data/sample.json', e));
  }, []);
  return data;
}

export const trajHasRisk = (t, riskId) =>
  t.steps.some((s) => s.risks.some((r) => r.type === riskId));
