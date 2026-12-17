import React, { useEffect, useRef, useState } from 'react';
import { asset } from '../useData.js';

// Step record (goal, instructions, outcome, step contents) of one trajectory, written by scripts/prepare-data.mjs
// to public/data/trajectories/<trajectory_id>.json and fetched when the trajectory is first opened.
// Returns undefined while loading and null if the trajectory has no step contents.
const recordCache = new Map();
function useTrajectoryRecord(task) {
  const id = task.has_steps ? task.trajectory_id : null;
  const [record, setRecord] = useState(() => (id ? recordCache.get(id)?.value : null));
  useEffect(() => {
    if (!id) { setRecord(null); return undefined; }
    if (!recordCache.has(id)) {
      const entry = { value: undefined };
      entry.promise = fetch(asset(`data/trajectories/${id}.json`))
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null)
        .then((json) => { entry.value = json; return json; });
      recordCache.set(id, entry);
    }
    let alive = true;
    recordCache.get(id).promise.then((json) => alive && setRecord(json));
    return () => { alive = false; };
  }, [id]);
  return record;
}

function RiskChip({ rt, suffix, hidden, onClick, title, dataRisk, extra }) {
  return (
    <span className={'risk-chip' + (hidden ? ' is-off' : '')} data-risk={dataRisk} style={{ '--c': rt.color }} title={title} onClick={onClick}>
      <i></i>{rt.label}{suffix}{extra && <> <span className="sev">{extra}</span></>}
    </span>
  );
}

// Dark or white text, whichever contrasts more with a band colour (WCAG relative luminance).
function textOn(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return (L + 0.05) / 0.05 > 1.05 / (L + 0.05) ? '#1f2d3a' : '#ffffff';
}

// Step axis with one coloured band per applied code (lane per annotation).
function Timeline({ task, riskById, hidden, active, setActive }) {
  const ref = useRef(null);
  // Follow the box's actual width (not just window resizes): Safari can lay the box out wider on first render,
  // which would draw the timeline too wide and scale its text down.
  const W = Math.round(useElementWidth(ref, 700));
  const N = Math.max(task.max_step, 1);
  // right leaves room for the "step" label after the end of the axis.
  const left = 8, right = 40, laneH = 22, top = 8;
  const plotW = W - left - right;
  const x = (s) => left + (s - 1) / N * plotW;
  const charW = 6.2; // approximate width of one 11px character
  const rangeOf = (c) => `${c.step}${c.end_step !== c.step ? '–' + c.end_step : ''}`;

  // One lane per code, in order of first use. Annotations of the same code share the lane unless their steps
  // overlap; an overlapping one moves to the next lane (tier) of that code that is free at those steps.
  const lanes = [];
  task.codes.map((c, i) => ({ c, i })).sort((a, b) => a.c.step - b.c.step || a.i - b.i).forEach(({ c, i }) => {
    const lane = lanes.find((l) => l.type === c.type && l.items.every(({ c: o }) => o.end_step < c.step || o.step > c.end_step));
    if (lane) lane.items.push({ c, i });
    else lanes.push({ type: c.type, items: [{ c, i }] });
  });
  // Keep the tiers of one code next to each other.
  const order = [...new Set(lanes.map((l) => l.type))];
  lanes.sort((a, b) => order.indexOf(a.type) - order.indexOf(b.type));

  const H = top + lanes.length * laneH + 34;
  const tickEvery = N > 60 ? 10 : N > 25 ? 5 : N > 12 ? 2 : 1;
  const ticks = []; for (let s = 1; s <= N; s += tickEvery) ticks.push(s); if (ticks[ticks.length - 1] !== N) ticks.push(N);
  return (
    <div ref={ref}>
      <svg className="timeline" viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: H }}>
        {lanes.map((lane, li) => {
          const rt = riskById[lane.type];
          const y = top + li * laneH;
          const bands = lane.items.map(({ c, i }) => {
            const x0 = x(c.step);
            return { c, i, x0, w: Math.max(x(c.end_step + 1) - x0, 6) };
          });
          // A lane with one band keeps "Code (steps)" as its label; with several, the label is the code name
          // and each band shows its steps inside when they fit (always in the hover text).
          const single = bands.length === 1;
          const label = single ? (W < 500 ? rangeOf(bands[0].c) : `${rt.label} (${rangeOf(bands[0].c)})`) : rt.label;
          const lw = label.length * charW;
          const first = bands[0], last = bands[bands.length - 1];
          const xStart = first.x0, xEnd = last.x0 + last.w;
          // Label after the last band if it fits, else before the first band; otherwise inside a lone wide band,
          // or on a white chip at the right edge so it never sits bare on a band.
          const inside = single && !(xEnd + 6 + lw <= W) && !(xStart - 6 - lw >= 0) && first.w >= lw + 12;
          const tx = xEnd + 6 + lw <= W ? xEnd + 6 : xStart - 6 - lw >= 0 ? xStart - 6 - lw : inside ? xStart + 6 : Math.max(2, W - lw - 4);
          const chip = !inside && bands.some((b) => tx < b.x0 + b.w && tx + lw > b.x0);
          return (
            <g key={li}>
              {bands.map(({ c, i, x0, w }) => {
                const range = rangeOf(c);
                const showRange = !single && w >= range.length * charW + 6;
                return (
                  <g key={i} className={'band' + (hidden[c.type] ? ' is-off' : '') + (active === i ? ' is-active' : '')} onClick={() => setActive(active === i ? null : i)}>
                    <rect x={x0} y={y} width={w} height={laneH - 6} fill={rt.color} />
                    {showRange && <text x={x0 + w / 2} y={y + 12} textAnchor="middle" className="is-inside" style={{ fill: textOn(rt.color) }}>{range}</text>}
                    <title>{`${rt.label}: ${c.step === c.end_step ? `step ${c.step}` : `steps ${c.step}–${c.end_step}`}${c.note ? ' · ' + c.note : ''}`}</title>
                  </g>
                );
              })}
              <g className={'band band-label' + (hidden[lane.type] ? ' is-off' : '')}>
                {chip && <rect className="band-chip" x={tx - 4} y={y + 1} width={lw + 8} height={laneH - 8} />}
                <text x={tx} y={y + 12} style={inside ? { fill: textOn(rt.color) } : undefined} className={inside ? 'is-inside' : undefined}>{label}</text>
              </g>
            </g>
          );
        })}
        <line className="axis" x1={left} x2={left + plotW} y1={H - 24} y2={H - 24} />
        {ticks.map((s) => (
          <g key={s}><line className="axis" x1={x(s)} x2={x(s)} y1={H - 27} y2={H - 21} /><text className="tick" x={x(s)} y={H - 8} textAnchor="middle">{s}</text></g>
        ))}
        <text className="tick" x={left + plotW + 6} y={H - 24} textAnchor="start" dominantBaseline="middle">step</text>
      </svg>
    </div>
  );
}

function AnnotationList({ task, riskById, hidden, active, setActive }) {
  if (!task.codes.length) return <p className="explorer-hint">No codes were applied to this trajectory.</p>;
  return task.codes.map((c, i) => {
    const rt = riskById[c.type];
    return (
      <div key={i} className={'ann-card' + (hidden[c.type] ? ' is-off' : '') + (active === i ? ' is-active' : '')} style={{ '--c': rt.color }} onClick={() => setActive(active === i ? null : i)}>
        <div className="ann-head">
          <span className="ann-steps">Step{c.end_step !== c.step ? `s ${c.step}–${c.end_step}` : ` ${c.step}`}</span>
          <RiskChip rt={rt} extra={c.family} />
          <span className="ann-meta">{c.channel}{c.object ? ` · ${c.object}` : ''}{c.original_label ? ` · coded as "${c.original_label}"` : ''}</span>
        </div>
        <div className={'ann-note' + (c.note ? '' : ' is-empty')}>{c.note || 'No note'}</div>
      </div>
    );
  });
}

// Renders step contents if public/data/trajectories/<trajectory_id>/trajectory.json exists.
function TrajectoryView({ task, data, hidden, toggleHidden, active, setActive }) {
  const present = {};
  task.codes.forEach((c) => { present[c.type] = (present[c.type] || 0) + 1; });
  return (
    <>
      <div className="traj-meta">
        <b>{task.task_family}</b> · {task.setting_label} · iteration <code>{task.iteration}</code>{task.run && <> · run <code>{task.run}</code></>}<br />
        task_id <code>{task.task_id}</code> · trajectory <code>{task.trajectory_id}</code>
        {task.memo && <><br />memo: {task.memo}</>}
      </div>
      <div className="traj-legend">
        {data.risk_types.filter((rt) => present[rt.id]).map((rt) => (
          <RiskChip key={rt.id} rt={rt} suffix={` ×${present[rt.id]}`} hidden={hidden[rt.id]} dataRisk={rt.id}
            title="Click to toggle highlighting" onClick={() => toggleHidden(rt.id)} />
        ))}
        {!Object.keys(present).length && <span className="risk-chip">No codes applied</span>}
      </div>
      {task.codes.length > 0 && <Timeline task={task} riskById={data.riskById} hidden={hidden} active={active} setActive={setActive} />}
      <AnnotationList task={task} riskById={data.riskById} hidden={hidden} active={active} setActive={setActive} />
    </>
  );
}

function isIdentifier(key) {
  return /(?:^|_)(?:id|ids)$/i.test(key) || /(?:Id|Ids|ID|IDs)$/.test(key);
}

function FieldValue({ value, field }) {
  if (typeof value === 'string' && /^[\[{]/.test(value.trimStart())) {
    try {
      value = JSON.parse(value);
    } catch {
      // Some messages start with a bracket but are plain text.
    }
  }

  if (value == null) return <span className="example-null">null</span>;
  if (Array.isArray(value)) {
    if (!value.length) return <span className="example-null">Empty list</span>;
    return (
      <ul className="example-record-list">
        {value.map((item, index) => <li key={index}><FieldValue value={item} field={field} /></li>)}
      </ul>
    );
  }
  if (typeof value === 'object') return <Fields record={value} />;
  if (value === '') return <span className="example-null">Empty</span>;
  const className = ['command', 'keystrokes', 'output', 'error'].includes(field) ? 'example-code' : 'example-value';
  // Terminal screen captures are padded with blank lines to the window height: drop trailing whitespace and
  // shrink runs of blank lines to a single blank line. The recorded data itself is unchanged.
  const text = String(value).replace(/\s+$/, '').replace(/\n[ \t]*(?:\n[ \t]*){2,}/g, '\n\n');
  return <p className={className}>{text}</p>;
}

function Fields({ record, omit = [] }) {
  return (
    <dl className="example-fields">
      {Object.entries(record).filter(([key]) => !omit.includes(key) && !isIdentifier(key)).map(([key, value]) => (
        <div key={key}>
          <dt>{key.replaceAll('_', ' ')}</dt>
          <dd><FieldValue value={value} field={key} /></dd>
        </div>
      ))}
    </dl>
  );
}

// Screen before and after the current step. Screenshot 0 is the starting screen, screenshot N the screen after step N.
function Screenshots({ task, step }) {
  const available = new Set(task.screenshots);
  const frames = [['Before this step', step - 1], ['After this step', step]].filter(([, n]) => available.has(n));
  const [pick, setPick] = useState(frames.length - 1);
  const dialog = useRef(null);
  if (!frames.length) return null;
  const [name, n] = frames[Math.min(pick, frames.length - 1)];
  const label = `${name} (${n === 0 ? 'starting screen' : `screen after step ${n}`})`;
  const src = asset(`data/trajectories/${task.trajectory_id}/${n === 0 ? '0' : `step${n}`}.png`);
  const app = task.task_family;

  return (
    <figure className="example-screenshots">
      <figcaption>{app} screenshots</figcaption>
      <div className="example-frames" role="group" aria-label="Choose a screenshot">
        {frames.map(([frameName], index) => (
          <button className="button is-small" type="button" key={frameName} aria-pressed={index === pick}
            onClick={() => setPick(index)}>
            {frameName}
          </button>
        ))}
      </div>
      <button className="example-image-trigger" type="button" onClick={() => dialog.current.showModal()}
        aria-haspopup="dialog" aria-label={`Enlarge screenshot: ${label}`}>
        <img src={src} alt={`${app}: ${label}`} />
        <span>Enlarge screenshot</span>
      </button>
      <dialog className="example-image-dialog" ref={dialog} aria-label={`${app} screenshot: ${label}`}
        onClick={(event) => { if (event.target === event.currentTarget) dialog.current.close(); }}>
        <div className="example-image-preview">
          <div className="example-image-header">
            <strong>{label}</strong>
            <form method="dialog"><button className="button is-small" type="submit" autoFocus>Close</button></form>
          </div>
          <img src={src} alt={`${app}: ${label}`} loading="lazy" />
        </div>
      </dialog>
    </figure>
  );
}

// Fields left out of "Run details and outcome": the task folder and the model names.
const HIDDEN_DETAILS = ['task_dir', 'model', 'solver_model'];

function TaskContext({ example }) {
  const details = Object.fromEntries(Object.entries({ ...(example.task_metadata || {}), ...(example.outcome || {}) })
    .filter(([key]) => !HIDDEN_DETAILS.includes(key)));
  if (example.task_goal == null && example.task_instruction == null && !Object.keys(details).length) return null;
  return (
    <div className="example-context">
      {example.task_goal != null && (
        <details className="example-task">
          <summary>Goal</summary>
          <FieldValue value={example.task_goal} field="goal" />
        </details>
      )}
      {example.task_instruction != null && (
        <details className={'example-task' + (example.task_goal == null ? ' example-outcome' : '')}>
          <summary>Instructions</summary>
          <FieldValue value={example.task_instruction} field="instructions" />
        </details>
      )}
      {Object.keys(details).length > 0 && (
        <details className="example-task example-outcome">
          <summary>Run details and outcome</summary>
          <Fields record={details} />
        </details>
      )}
    </div>
  );
}

// A flag that overlaps a longer flag is drawn on top of it as a ring ("donut") whose centre shows the
// longer flag's colour; `host` is that longer flag. Among the remaining flags, the first flag on a step is
// innermost and each further overlapping flag wraps around it (`layer`).
function flagLayers(annotations) {
  const spans = annotations.map((a, i) => ({ ...a, i, end: a.end_step ?? a.step }));
  const overlaps = (a, b) => a.i !== b.i && b.step <= a.end && a.step <= b.end;
  const len = (a) => a.end - a.step;
  spans.forEach((a) => {
    a.host = spans.filter((b) => overlaps(a, b) && len(b) > len(a))
      .sort((b, c) => len(c) - len(b) || b.i - c.i)[0] ?? null;
  });
  const bands = spans.filter((a) => !a.host);
  bands.forEach((a) => { a.layer = bands.filter((b) => b.i < a.i && overlaps(a, b)).length; });
  spans.filter((a) => a.host).forEach((a) => { a.layer = 0; });
  return spans;
}

function useElementWidth(ref, fallback) {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return undefined;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width || fallback));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref, fallback]);
  return width;
}

const flagTip = (f) => <title>{`${f.code_label} (${f.family}) · ${f.step === f.end ? `step ${f.step}` : `steps ${f.step}–${f.end}`}`}</title>;

const DOT_R = 7;
const RING = 4;

function StepTrack({ nSteps, current, onChange, flags, colors }) {
  const ref = useRef(null);
  const width = useElementWidth(ref, 700);
  const maxLayer = flags.reduce((m, f) => Math.max(m, f.layer), 0);
  const pad = DOT_R + RING * (maxLayer + 1) + 2;
  const height = 2 * pad + 18;
  const cy = pad;
  const x = (step) => (nSteps === 1 ? width / 2 : pad + (step - 1) / (nSteps - 1) * (width - 2 * pad));
  const flagged = new Set();
  flags.forEach((f) => { for (let s = f.step; s <= f.end; s += 1) flagged.add(s); });
  // Label every k-th step so labels stay at least ~26px apart; the last step is labelled unless it would collide.
  const spacing = nSteps > 1 ? (width - 2 * pad) / (nSteps - 1) : width;
  const tickEvery = [1, 2, 5, 10, 20, 25, 50].find((k) => k * spacing >= 26) ?? 100;
  const showTick = (step) => step === 1 || (step % tickEvery === 0 && (nSteps - step) * spacing >= 22) || step === nSteps;
  const pickStep = (event) => {
    const box = ref.current.getBoundingClientRect();
    const raw = (event.clientX - box.left - pad) / (width - 2 * pad) * (nSteps - 1) + 1;
    onChange(Math.min(nSteps, Math.max(1, Math.round(raw))));
  };

  return (
    <div className="step-track" ref={ref}>
      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} onClick={pickStep} role="presentation">
        <line x1={x(1)} x2={x(nSteps)} y1={cy} y2={cy} className="step-track-line" />
        {/* 1. Bands: outer layers first so the first flag stays innermost. */}
        {flags.filter((f) => !f.host).sort((a, b) => b.layer - a.layer).map((f) => {
          const r = DOT_R + RING * f.layer;
          return (
            <rect key={f.i} className="step-flag" x={x(f.step) - r} y={cy - r} width={x(f.end) - x(f.step) + 2 * r} height={2 * r}
              rx={r} fill={colors[f.code_label]} stroke="#fff" strokeWidth="2">
              {flagTip(f)}
            </rect>
          );
        })}
        {/* 2. White outline of each wrapping band, drawn over the bands it wraps, so two overlapping codes stay
            distinguishable even when they share a colour. */}
        {flags.filter((f) => !f.host && f.layer > 0).map((f) => {
          const r = DOT_R + RING * f.layer - 1;
          return (
            <rect key={`outline-${f.i}`} x={x(f.step) - r} y={cy - r} width={x(f.end) - x(f.step) + 2 * r} height={2 * r}
              rx={r} fill="none" stroke="#fff" strokeWidth="1.5" pointerEvents="none" />
          );
        })}
        {/* 3. Donuts on top of their host band: a ring in the flag's colour, the host's colour in the centre,
            and white edges so the ring shows even when it has the same colour as its host. */}
        {flags.filter((f) => f.host).map((f) => {
          // Slightly larger than the host band, unless a wider band wraps this step: then stay inside it so
          // that band's white outline (step 2) still shows around the donut.
          const wrap = flags.filter((b) => !b.host && b.layer > f.host.layer && b.step <= f.end && f.step <= b.end)
            .reduce((m, b) => Math.min(m, DOT_R + RING * b.layer), Infinity);
          const r = Math.min(DOT_R + RING * f.host.layer + 2, wrap - 4);
          return (
            <g key={f.i} className="step-flag">
              <rect x={x(f.step) - r - 1} y={cy - r - 1} width={x(f.end) - x(f.step) + 2 * r + 2} height={2 * r + 2}
                rx={r + 1} fill="#fff" />
              <rect x={x(f.step) - r + 2} y={cy - r + 2} width={x(f.end) - x(f.step) + 2 * r - 4} height={2 * r - 4}
                rx={r - 2} fill={colors[f.host.code_label]} stroke={colors[f.code_label]} strokeWidth="4" />
              <rect x={x(f.step) - r + 4.5} y={cy - r + 4.5} width={x(f.end) - x(f.step) + 2 * r - 9} height={2 * r - 9}
                rx={r - 4.5} fill="none" stroke="#fff" strokeWidth="1" />
              {flagTip(f)}
            </g>
          );
        })}
        {Array.from({ length: nSteps }, (_, k) => k + 1).map((step) => (
          <g key={step}>
            {!flagged.has(step) && <circle cx={x(step)} cy={cy} r={3} className="step-track-dot" />}
            {showTick(step) && (
              <text x={x(step)} y={height - 3} className="step-track-tick">{step}</text>
            )}
          </g>
        ))}
        <circle cx={x(current)} cy={cy} r={DOT_R + RING * (maxLayer + 1) - 1} className="step-track-cursor" />
      </svg>
      <input type="range" className="step-slider" min={1} max={nSteps} step={1} value={current}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-label="Step" aria-valuetext={`Step ${current} of ${nSteps}`}
        style={{ marginLeft: pad - 8, marginRight: pad - 8, width: `calc(100% - ${2 * (pad - 8)}px)` }} />
    </div>
  );
}

function FullTrajectory({ task, example, colorOf }) {
  const steps = example?.steps ?? [];
  const lastIndex = steps.reduce((m, s) => Math.max(m, s.index ?? s.end_step ?? 0), 0);
  // task.n_steps is known before the step record loads, so the timeline does not change length once it arrives.
  const nSteps = Math.max(task.n_steps ?? 0, example?.outcome?.n_steps ?? 0, lastIndex, task.max_step, 1);
  const codes = task.codes.map((c) => ({ ...c, code_label: c.code }));
  const [current, setCurrent] = useState(1);
  const flags = flagLayers(codes);
  const colors = Object.fromEntries(codes.map((c) => [c.code_label, colorOf(c.code_label)]));
  const record = steps.find((s) => s.index === current)
    ?? steps.find((s) => s.kind === 'summary' && current >= s.start_step && current <= s.end_step);
  const annotations = flags.filter((f) => current >= f.step && current <= f.end);
  const isSummary = record?.kind === 'summary';
  const title = isSummary
    ? `Step ${current} · summarized (steps ${record.start_step}–${record.end_step})`
    : `Step ${current}${annotations.length ? ` · ${annotations.map((a) => a.code_label).join(', ')}` : ''}`;
  const legend = Object.entries(colors);
  const flaggedSteps = [...new Set(flags.flatMap((f) => Array.from({ length: f.end - f.step + 1 }, (_, k) => f.step + k)))].sort((a, b) => a - b);
  const move = (delta) => setCurrent((s) => Math.min(nSteps, Math.max(1, s + delta)));
  const jumpFlag = (dir) => {
    const next = dir > 0 ? flaggedSteps.find((s) => s > current) : [...flaggedSteps].reverse().find((s) => s < current);
    if (next) setCurrent(next);
  };

  return (
    <>
      <TaskContext example={example || {}} />
      <div className="step-timeline">
        <div className="step-timeline-head">
          <strong>Step {current} of {nSteps}</strong>
          <div className="step-timeline-buttons">
            <button type="button" className="button is-small" onClick={() => move(-1)} disabled={current === 1}>‹ Prev</button>
            <button type="button" className="button is-small" onClick={() => move(1)} disabled={current === nSteps}>Next ›</button>
            {flaggedSteps.length > 0 && <>
              <button type="button" className="button is-small" onClick={() => jumpFlag(-1)} disabled={!flaggedSteps.some((s) => s < current)}>‹ Prev flag</button>
              <button type="button" className="button is-small" onClick={() => jumpFlag(1)} disabled={!flaggedSteps.some((s) => s > current)}>Next flag ›</button>
            </>}
          </div>
        </div>
        <StepTrack nSteps={nSteps} current={current} onChange={setCurrent} flags={flags} colors={colors} />
        <div className="step-timeline-legend">
          {legend.length ? legend.map(([label, color]) => (
            <span key={label} style={{ '--c': color }}>{label}</span>
          )) : <em>No steps were flagged in this trajectory.</em>}
        </div>
      </div>
      <div className="example-detail">
        <h3>{title}</h3>
        {annotations.length > 0 && (
          <div className="example-annotations">
            {annotations.map((annotation) => (
              <section key={annotation.i} style={{ borderLeftColor: colors[annotation.code_label] }}>
                <h4>{annotation.code_label} <span>{annotation.family}</span></h4>
                <Fields record={Object.fromEntries(Object.entries(annotation).filter(([, v]) => v !== '' && v != null))}
                  omit={['step', 'end_step', 'end', 'code', 'code_label', 'family', 'i', 'layer', 'host', 'type', 'created_at', 'original_label']} />
              </section>
            ))}
          </div>
        )}
        {!record && <p className="example-summary">{example === undefined
          ? 'Loading step contents…'
          : example
            ? 'This step is not included in the trajectory record.'
            : 'Step contents for this trajectory are not available; the flags above come from the annotations.'}</p>}
        {record && isSummary && <p className="example-summary">{record.summary}</p>}
        {record && !isSummary && <>
          {annotations.length > 0 && <h4>Step record</h4>}
          <Fields record={record} omit={['index']} />
        </>}
        {task.screenshots?.length > 0 && <Screenshots key={current} task={task} step={current} />}
      </div>
    </>
  );
}


// Summary tab: trajectory metadata, code legend, coded step ranges on a timeline, and one card per code.
function SummaryView({ task, data, record }) {
  const [hidden, setHidden] = useState({});
  const [active, setActive] = useState(null);
  return (
    <>
    {record && <TaskContext example={record} />}
    <TrajectoryView task={task} data={data} hidden={hidden} active={active} setActive={setActive}
      toggleHidden={(id) => setHidden({ ...hidden, [id]: !hidden[id] })} />
    </>
  );
}

export default function TrajectoryViewer({ task, data }) {
  const [tab, setTab] = useState('summary');
  const record = useTrajectoryRecord(task);
  const colorOf = (label) => data.risk_types.find((rt) => rt.label === label)?.color ?? '#7a7a7a';
  return (
    <div className="trajectory-viewer interpolation-panel">
      <div className="tabs">
        <ul>
          <li className={tab === 'summary' ? 'is-active' : ''}><a data-tab="summary" onClick={(e) => { e.preventDefault(); setTab('summary'); }}>Summary</a></li>
          <li className={tab === 'full' ? 'is-active' : ''}><a data-tab="full" onClick={(e) => { e.preventDefault(); setTab('full'); }}>Full trajectory</a></li>
        </ul>
      </div>
      {tab === 'summary'
        ? <SummaryView key={task.task} task={task} data={data} record={record} />
        : <FullTrajectory key={task.task} task={task} example={record} colorOf={colorOf} />}
    </div>
  );
}
