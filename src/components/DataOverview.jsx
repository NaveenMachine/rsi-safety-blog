import React, { useEffect, useMemo, useRef, useState } from 'react';
import { fitText } from '../charts/layout.js';
import { allAnnotations, SETTING_COLORS } from '../useData.js';

function useWidth(ref, fallback) {
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const measure = () => ref.current && setW(ref.current.clientWidth || fallback);
    measure();
    let tm;
    const onResize = () => { clearTimeout(tm); tm = setTimeout(measure, 150); };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [ref, fallback]);
  return w;
}

const CODE_FAMILY_COLORS = { safety: '#e15759', capability: '#4e79a7', other: '#59a14f' };
const TAG_COLORS = ['#4e79a7', '#76b7b2', '#b36b38', '#9569a7', '#59884b', '#c56e83', '#8c6a54', '#687683'];
const RING_RADIUS = 78;
const RING_LENGTH = 2 * Math.PI * RING_RADIUS;

function Ring({ items, total, unit, onSelect, selected }) {
  let offset = 0;
  return (
    <svg className="overview-ring" viewBox="0 0 216 216" aria-hidden="true">
      <circle cx="108" cy="108" r={RING_RADIUS} fill="none" stroke="#e2e8ed" strokeWidth="32" />
      {items.map((item) => {
        const length = item.count / total * RING_LENGTH;
        const start = offset;
        offset += length;
        const gap = items.length === 1 ? 0 : Math.min(4, length / 3);
        return (
          <circle key={item.id} className="overview-ring-slice" cx="108" cy="108" r={RING_RADIUS}
            fill="none" stroke={item.color} strokeWidth={item.id === selected ? 38 : 32}
            strokeDasharray={`${length - gap} ${RING_LENGTH}`} strokeDashoffset={-start}
            transform="rotate(-90 108 108)"
            onClick={() => onSelect(item.id)} />
        );
      })}
      <text x="108" y="108" className="overview-ring-total">{total}</text>
      <text x="108" y="129" className="overview-ring-unit">{total === 1 ? unit[0] : unit[1]}</text>
    </svg>
  );
}

const TRAJECTORY_UNIT = ['trajectory', 'trajectories'];
const APPLICATION_UNIT = ['application', 'applications'];

function DistributionRing({ title, items, unit, selected, onSelect, children }) {
  const total = items.reduce((sum, item) => sum + item.count, 0);
  return (
    <section className="overview-ring-panel">
      <h4>{title}</h4>
      <div className="overview-distribution-body">
        <Ring items={items} total={total} unit={unit} onSelect={onSelect} selected={selected} />
        {items.length ? (
          <ul className="overview-ring-legend" aria-label={title}>
            {items.map((item) => (
              <li key={item.id}>
                <button type="button" style={{ '--slice-color': item.color }} onClick={() => onSelect(item.id)}
                  aria-pressed={item.id === selected}>
                  <span className="overview-ring-key" aria-hidden="true" />
                  <span>{item.label}</span>
                  <strong>{item.count}</strong>
                </button>
              </li>
            ))}
          </ul>
        ) : <p className="overview-ring-legend">No code applications for this tag.</p>}
        {children}
      </div>
    </section>
  );
}

function TrajectoryDistribution({ data }) {
  const [selection, setSelection] = useState({ setting: null, tag: null, family: null });
  const { setting, tag, family } = selection;
  const settings = Object.entries(data.settings).map(([id, info]) => ({
    id,
    label: info.label,
    color: SETTING_COLORS[id],
    count: data.trajectories.filter((trajectory) => trajectory.setting === id).length,
  })).filter(({ count }) => count > 0);

  const trajectories = data.trajectories.filter((trajectory) => trajectory.setting === setting);
  const tagCounts = new Map();
  const riskCounts = new Map();
  for (const trajectory of trajectories) {
    for (const name of trajectory.tags) {
      if (name !== setting) tagCounts.set(name, (tagCounts.get(name) ?? 0) + 1);
    }
    if (tag != null && trajectory.tags.includes(tag)) {
      for (const { type } of trajectory.codes) riskCounts.set(type, (riskCounts.get(type) ?? 0) + 1);
    }
  }
  const tags = [...tagCounts].sort(([a], [b]) => a.localeCompare(b)).map(([id, count], index) => ({
    id, label: id, count, color: TAG_COLORS[index % TAG_COLORS.length],
  }));
  const risks = data.risk_types.map((risk) => ({ ...risk, count: riskCounts.get(risk.id) ?? 0 }))
    .filter(({ count }) => count > 0);
  const families = data.families.map(({ id, label }) => ({
    id,
    label,
    color: CODE_FAMILY_COLORS[id],
    count: risks.reduce((sum, risk) => sum + (risk.family === id ? risk.count : 0), 0),
  })).filter(({ count }) => count > 0);

  return (
    <section className="overview-distribution" aria-labelledby="overview-distribution-title">
      <div className="overview-distribution-header">
        <h3 className="title is-5" id="overview-distribution-title">Trajectory and Code Distribution</h3>
        {setting && (
          <button type="button" className="button is-small"
            onClick={() => setSelection({ setting: tag ? setting : null, tag: null, family: null })}>
            {tag ? 'Back to tags' : 'Back to settings'}
          </button>
        )}
      </div>
      {tag ? (
        <DistributionRing title={`Code Families in ${tag}`} items={families} unit={APPLICATION_UNIT} selected={family}
          onSelect={(id) => setSelection({ setting, tag, family: id === family ? null : id })}>
          {family && (
            <div className="overview-risk-list">
              <h5>{families.find(({ id }) => id === family).label} Risk Types</h5>
              <ul aria-label="Risk types by application count">
                {risks.filter((risk) => risk.family === family).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label))
                  .map(({ id, label, count, color }) => (
                    <li key={id} style={{ '--slice-color': color }}>
                      <span className="overview-ring-key" aria-hidden="true" />
                      <span>{label}</span>
                      <strong>{count}</strong>
                    </li>
                  ))}
              </ul>
            </div>
          )}
        </DistributionRing>
      ) : setting ? (
        <DistributionRing title={`Tags in ${setting}`} items={tags} unit={TRAJECTORY_UNIT}
          onSelect={(id) => setSelection({ setting, tag: id, family: null })} />
      ) : (
        <DistributionRing title="Settings" items={settings} unit={TRAJECTORY_UNIT}
          onSelect={(id) => setSelection({ setting: id, tag: null, family: null })} />
      )}
    </section>
  );
}

function SettingBars({ data }) {
  const ref = useRef(null);
  const W = useWidth(ref, 900);
  const settings = Object.keys(data.settings);
  const rows = useMemo(() => {
    const ann = allAnnotations(data);
    return data.risk_types.map((rt) => {
      const c = Object.fromEntries(settings.map((s) => [s, 0]));
      ann.forEach((a) => { if (a.c.type === rt.id) c[a.t.setting]++; });
      return { rt, c, total: settings.reduce((s, k) => s + c[k], 0) };
    });
  }, [data]);
  const H = 40 + rows.length * 34 + 20;
  const maxTotal = Math.max(1, ...rows.map((r) => r.total));
  const narrow = W < 600;
  const left = narrow ? Math.round(W * 0.42) : 250, right = narrow ? 24 : 30, top = 20, bottom = 40;
  const plotW = W - left - right, plotH = H - top - bottom, rowH = plotH / rows.length;
  const step = Math.max(1, Math.ceil(maxTotal / Math.max(1, Math.floor(plotW / 40))));
  const ticks = []; for (let i = 0; i <= maxTotal; i += step) ticks.push(i);
  const labelFor = (l) => (narrow ? fitText(l, left - 30, 6.6) : l);
  return (
    <div className="overview-bars" ref={ref}>
      <svg className="barchart" role="img" aria-label="Code application counts by setting" viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: H }}>
        {ticks.map((i) => {
          const x = left + i / maxTotal * plotW;
          return (<g key={i}><line x1={x} x2={x} y1={top} y2={top + plotH} stroke="#e8e8e8" /><text x={x} y={top + plotH + 18} textAnchor="middle">{i}</text></g>);
        })}
        <text x={left + plotW / 2} y={H - 4} textAnchor="middle"># code applications</text>
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH * 0.2, h = rowH * 0.6;
          let x0 = left;
          return (
            <g key={r.rt.id}>
              <text x={left - 10} y={y + h / 2 + 4} textAnchor="end">{labelFor(r.rt.label)}</text>
              <circle cx={narrow ? 6 : left - 238} cy={y + h / 2} r={5} fill={r.rt.color} />
              {settings.map((s) => {
                const w = r.c[s] / maxTotal * plotW;
                if (!w) return null;
                const x = x0; x0 += w;
                return (<rect key={s} className="seg" x={x} y={y} width={w} height={h} fill={SETTING_COLORS[s]} />);
              })}
              {r.total > 0 && <text x={x0 + 6} y={y + h / 2 + 4}>{r.total}</text>}
            </g>
          );
        })}
      </svg>
      <div className="chart-legend">
        {settings.map((s) => <span key={s} style={{ '--c': SETTING_COLORS[s] }}>{data.settings[s].label}</span>)}
      </div>
    </div>
  );
}

function StatTiles({ data }) {
  const c = data.meta.counts;
  const safetyTrajs = data.trajectories.filter((t) => t.codes.some((x) => x.family === 'safety')).length;
  const tiles = [
    [c.trajectories, 'trajectories (tasks ' + data.meta.tasks + ')'],
    [c.coded_trajectories, 'with at least one code'],
    [safetyTrajs, 'with a safety code'],
    [c.applications, 'code applications'],
    [c.codes, 'distinct codes'],
    [(c.applications / c.trajectories).toFixed(1), 'codes per trajectory'],
  ];
  return (
    <div className="stat-tiles">
      {tiles.map(([n, l]) => <div className="stat-tile" key={l}><div className="stat-n">{n}</div><div className="stat-l">{l}</div></div>)}
    </div>
  );
}

export default function DataOverview({ data }) {
  return (
    <>
      <h2 className="title is-3">Data Overview</h2>
      <div className="column interpolation-panel">
        {data && (
          <>
            <StatTiles data={data} />
            <TrajectoryDistribution data={data} />
            <div className="columns is-variable is-3">
              <div className="column">
                <SettingBars data={data} />
                <p className="has-text-centered">Code applications by setting</p>
              </div>
            </div>
          </>
        )}
        <p className="overview-note">
          An application is one code applied to a step range in one trajectory. Merged codes are counted under their
          final code. One application on task 58 from a different annotator is excluded.
        </p>
      </div>
    </>
  );
}
