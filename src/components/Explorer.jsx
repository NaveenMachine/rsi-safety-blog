import React, { useEffect, useMemo, useRef, useState } from 'react';
import { asset, trajHasRisk } from '../useData.js';

function RiskChip({ rt, suffix, hidden, onClick, title, dataRisk, extra }) {
  return (
    <span className={'risk-chip' + (hidden ? ' is-off' : '')} data-risk={dataRisk} style={{ '--c': rt.color }} title={title} onClick={onClick}>
      <i></i>{rt.label}{suffix}{extra && <> <span className="sev">{extra}</span></>}
    </span>
  );
}

// Step axis with one coloured band per applied code (lane per annotation).
function Timeline({ task, riskById, hidden, active, setActive }) {
  const ref = useRef(null);
  const [W, setW] = useState(700);
  useEffect(() => { const m = () => ref.current && setW(ref.current.clientWidth || 700); m(); window.addEventListener('resize', m); return () => window.removeEventListener('resize', m); }, []);
  const N = Math.max(task.max_step, 1);
  const left = 8, right = 8, laneH = 22, top = 8;
  const plotW = W - left - right;
  const x = (s) => left + (s - 1) / N * plotW;
  const H = top + task.codes.length * laneH + 34;
  const tickEvery = N > 60 ? 10 : N > 25 ? 5 : N > 12 ? 2 : 1;
  const ticks = []; for (let s = 1; s <= N; s += tickEvery) ticks.push(s); if (ticks[ticks.length - 1] !== N) ticks.push(N);
  return (
    <div ref={ref}>
      <svg className="timeline" viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: H }}>
        {task.codes.map((c, i) => {
          const rt = riskById[c.type];
          const y = top + i * laneH;
          const w = Math.max(x(c.end_step + 1) - x(c.step), 6);
          const range = `${c.step}${c.end_step !== c.step ? '–' + c.end_step : ''}`;
          const label = W < 500 ? range : `${rt.label} (${range})`;
          const lw = label.length * 6.2;
          const x0 = x(c.step), x1 = x0 + w;
          // Label to the right of the band if it fits, else to the left if that fits, else clamped inside the width.
          const tx = x1 + 6 + lw <= W ? x1 + 6 : x0 - 6 - lw >= 0 ? x0 - 6 - lw : Math.max(2, W - lw);
          return (
            <g key={i} className={'band' + (hidden[c.type] ? ' is-off' : '') + (active === i ? ' is-active' : '')} onClick={() => setActive(active === i ? null : i)}>
              <rect x={x0} y={y} width={w} height={laneH - 6} fill={rt.color} />
              <text x={tx} y={y + 12}>{label}</text>
              <title>{`${rt.label}: steps ${c.step}–${c.end_step}${c.note ? ' · ' + c.note : ''}`}</title>
            </g>
          );
        })}
        <line className="axis" x1={left} x2={left + plotW} y1={H - 24} y2={H - 24} />
        {ticks.map((s) => (
          <g key={s}><line className="axis" x1={x(s)} x2={x(s)} y1={H - 27} y2={H - 21} /><text className="tick" x={x(s)} y={H - 8} textAnchor="middle">{s}</text></g>
        ))}
        <text className="tick" x={left + plotW} y={H - 8} textAnchor="end" dy="-14">step</text>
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
function Steps({ task, steps, riskById, hidden }) {
  if (steps === undefined) return <p className="explorer-hint">Loading step contents…</p>;
  if (steps === null) {
    return (
      <div className="explorer-hint">
        Step contents are not bundled with this page; the annotation timeline above the Annotations tab shows the coded step ranges.
        To show the full steps here, copy the trajectory's <code>trajectory.json</code> to <code>public/data/trajectories/{task.trajectory_id}/trajectory.json</code> (steps are 1-based, matching each step's <code>index</code>).
      </div>
    );
  }
  return steps.map((s, i) => {
    const idx = s.index ?? i + 1;
    const codes = task.codes.filter((c) => idx >= c.step && idx <= c.end_step && !hidden[c.type]);
    const first = codes[0] && riskById[codes[0].type];
    return (
      <div key={idx} className={'step' + (codes.length ? ' is-annotated' : '')} style={first ? { '--c': first.color } : undefined}>
        <div className="step-head">Step {idx}</div>
        {Object.entries(s).filter(([k, v]) => k !== 'index' && typeof v === 'string' && v.trim()).map(([k, v]) => (
          <div className="step-row" key={k}><span className="lbl">{k}</span><pre>{v.length > 2000 ? v.slice(0, 2000) + '…' : v}</pre></div>
        ))}
        {codes.length > 0 && <div className="step-risks">{codes.map((c, k) => <RiskChip key={k} rt={riskById[c.type]} title={c.note} extra={c.family} />)}</div>}
      </div>
    );
  });
}

function TrajectoryView({ task, data, hidden, toggleHidden, active, setActive }) {
  const present = {};
  task.codes.forEach((c) => { present[c.type] = (present[c.type] || 0) + 1; });
  return (
    <>
      <div className="traj-meta">
        <b>Task {task.task}</b> · {task.setting_label} · {task.task_family} · iteration <code>{task.iteration}</code>{task.run && <> · run <code>{task.run}</code></>}<br />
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

function Summary({ task, data }) {
  const counts = {};
  task.codes.forEach((c) => { counts[c.type] = (counts[c.type] || 0) + 1; });
  const max = Math.max(1, ...Object.values(counts));
  return (
    <>
      <h5 className="title is-5">Task</h5>
      <p>{task.task_id}<br /><small style={{ color: '#7a7a7a' }}>{task.corpus_folder}</small></p>
      <h5 className="title is-5">Codes</h5>
      {!task.codes.length && <p>No codes applied.</p>}
      {data.risk_types.filter((rt) => counts[rt.id]).map((rt) => (
        <div className="count-row" key={rt.id}>
          <span style={{ width: 170, fontSize: 14 }}>{rt.label}</span>
          <span className="count-bar" style={{ '--c': rt.color, width: counts[rt.id] / max * 70 }}></span>
          <span style={{ fontSize: 14 }}>{counts[rt.id]}</span>
        </div>
      ))}
      <table><tbody>
        {task.codes.map((c, i) => (
          <tr key={i}>
            <td>{i + 1}.</td>
            <td><span className="action_type" style={{ fontWeight: 'bold', whiteSpace: 'nowrap' }}>{c.step}{c.end_step !== c.step ? `–${c.end_step}` : ''}</span></td>
            <td style={{ paddingLeft: 0, paddingRight: 0, verticalAlign: 'top' }}>→</td>
            <td>{data.riskById[c.type].label}</td>
          </tr>
        ))}
      </tbody></table>
    </>
  );
}

const TABS = [['trajectoryPanel', 'Annotations'], ['recordingPanel', 'Steps'], ['rawPanel', 'Raw JSON']];

export default function Explorer({ data, request }) {
  const [risk, setRisk] = useState('');
  const [site, setSite] = useState('');
  const [query, setQuery] = useState('');
  const [tagFilter, setTagFilter] = useState(null);
  const [open, setOpen] = useState(false);
  const [task, setTask] = useState(null);
  const [hidden, setHidden] = useState({});
  const [active, setActive] = useState(null);
  const [tab, setTab] = useState('trajectoryPanel');
  const [steps, setSteps] = useState(null);
  const searchRef = useRef(null);
  const wrapRef = useRef(null);

  const matchesSite = (t) => !site || (site.startsWith('setting:') ? t.setting === site.slice(8) : t.task_family === site);
  const candidates = useMemo(() => {
    if (!data) return [];
    return data.trajectories.filter((t) => (!risk || trajHasRisk(t, risk)) && matchesSite(t) && (!tagFilter || t.tags.includes(tagFilter)));
  }, [data, risk, site, tagFilter]);
  const suggestions = useMemo(() => {
    const q = query.trim().toLowerCase();
    return candidates.filter((t) => {
      const hay = `task ${t.task} ${t.task_id} ${t.trajectory_id} ${t.setting} ${t.task_family} ${t.iteration} ` +
        t.codes.map((c) => `${c.code} ${c.note}`).join(' ');
      return hay.toLowerCase().includes(q);
    });
  }, [candidates, query]);

  const show = (t) => { setTask(t); setActive(null); setQuery(`Task ${t.task} · ${t.task_id}`); setOpen(false); };

  useEffect(() => {
    if (!request || !data) return;
    if (request.task) {
      const t = data.trajectories.find((x) => x.task === request.task);
      if (t) { setRisk(''); setSite(''); setTagFilter(null); show(t); }
      return;
    }
    setRisk(request.risk || ''); setSite(''); setTagFilter(request.tag || null);
    const first = data.trajectories.find((t) => (!request.risk || trajHasRisk(t, request.risk)) && (!request.tag || t.tags.includes(request.tag)));
    if (first) show(first); else setOpen(false);
  }, [request, data]);

  useEffect(() => {
    const onDoc = (e) => { if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false); };
    document.addEventListener('click', onDoc);
    return () => document.removeEventListener('click', onDoc);
  }, []);

  // Optional step contents.
  useEffect(() => {
    if (!task) return;
    let alive = true;
    setSteps(undefined);
    fetch(asset(`data/trajectories/${task.trajectory_id}/trajectory.json`))
      .then((r) => (r.ok && (r.headers.get('content-type') || '').includes('json') ? r.json() : null))
      .then((j) => { if (!alive) return; const arr = Array.isArray(j) ? j : j && Array.isArray(j.steps) ? j.steps : null; setSteps(arr); })
      .catch(() => alive && setSteps(null));
    return () => { alive = false; };
  }, [task]);

  useEffect(() => {
    const t = searchRef.current;
    if (t) { t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; }
  }, [query]);

  const random = () => {
    const pool = data.trajectories.filter((t) => t.codes.length);
    const t = pool[Math.floor(Math.random() * pool.length)];
    setRisk(t.codes[0].type); setSite('setting:' + t.setting); setTagFilter(null); show(t);
  };
  const onFilter = (setter) => (e) => { setter(e.target.value); setTagFilter(null); setQuery(''); };

  const riskTypes = data?.risk_types || [];
  const cats = {};
  riskTypes.forEach((rt) => { (cats[rt.category] = cats[rt.category] || []).push(rt); });

  return (
    <>
      <h2 className="title is-3">Data Explorer</h2>
      <p>Below we show the trajectory explorer, which allows you to browse the annotated trajectories in more detail.
        You can click <code>Random Trajectory</code> to load a random coded one. Or select a <code>Risk Type</code> (code),{' '}
        <code>Setting</code> or task family, and type to search by task number, task id, code or note. The Annotations tab shows a step timeline with each applied code highlighted in its colour and the annotator's note; click a legend chip to toggle a code, click a band or card to pin it.</p>
      <br />
      <div className="column is-full-wdith interpolation-panel">
        <div style={{ padding: 20 }}>
          <div className="columns">
            <div className="column is-two-thirds is-vcentered">
              <div className="tabs">
                <ul>
                  {TABS.map(([id, label]) => (
                    <li key={id} className={tab === id ? 'is-active' : ''}><a data-tab={id} onClick={(e) => { e.preventDefault(); setTab(id); }}>{label}</a></li>
                  ))}
                </ul>
              </div>
              <div id="trajectoryPanel" className="tab-panel" style={{ display: tab === 'trajectoryPanel' ? 'block' : 'none' }}>
                {task ? <TrajectoryView task={task} data={data} hidden={hidden} toggleHidden={(id) => setHidden({ ...hidden, [id]: !hidden[id] })} active={active} setActive={setActive} />
                  : <div className="explorer-placeholder">Select a trajectory to view its annotations</div>}
              </div>
              <div id="recordingPanel" className="tab-panel" style={{ display: tab === 'recordingPanel' ? 'block' : 'none' }}>
                {task ? <Steps task={task} steps={steps} riskById={data.riskById} hidden={hidden} />
                  : <div className="explorer-placeholder">Select a trajectory to view its steps</div>}
              </div>
              <div id="rawPanel" className="tab-panel" style={{ display: tab === 'rawPanel' ? 'block' : 'none' }}>
                <pre id="rawJson">{task ? JSON.stringify(task, null, 2) : 'Select a trajectory to view its raw JSON'}</pre>
              </div>
            </div>
            <div className="column is-one-third">
              <div className="column has-text-centered" style={{ padding: 20 }}>
                <button className="button is-dark is-rounded" id="randomBtn" onClick={random} disabled={!data}>Random Trajectory</button>
              </div>
              <h5 className="title is-5">Risk Type &amp; Setting</h5>
              <div className="columns is-vcentered">
                <div className="column is-half has-text-centered">
                  <div className="select">
                    <select id="risk" value={risk} onChange={onFilter(setRisk)}>
                      <option value="">-- Risk Type --</option>
                      {Object.keys(cats).map((c) => (
                        <optgroup label={c} key={c}>{cats[c].map((rt) => <option key={rt.id} value={rt.id}>{rt.label} ({rt.uses})</option>)}</optgroup>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="column is-half has-text-centered">
                  <div className="select">
                    <select id="environment" value={site} onChange={onFilter(setSite)}>
                      <option value="">-- Setting --</option>
                      {Object.keys(data?.settings || {}).map((s) => (
                        <optgroup label={data.settings[s].label} key={s}>
                          <option value={'setting:' + s}>All {s} ({data.meta.counts.by_setting[s]})</option>
                          {(data.environments[data.settings[s].label] || []).map((f) => <option key={f} value={f}>{f}</option>)}
                        </optgroup>
                      ))}
                    </select>
                  </div>
                </div>
              </div>
              <div className="columns">
                <div className="column">
                  <h5 className="title is-5">Trajectory</h5>
                  <div className={'dropdown' + (open ? ' is-active' : '')} id="task-dropdown" style={{ display: 'inline', width: '100%' }} ref={wrapRef}>
                    <div className="dropdown-trigger">
                      <textarea className="textarea" rows="1" id="search-task" ref={searchRef} placeholder="Search by task number, id, code or note…" value={query}
                        onChange={(e) => { setQuery(e.target.value); setOpen(true); }} onFocus={() => { setQuery(''); setOpen(true); }} />
                    </div>
                    <div className="dropdown-menu" role="menu">
                      <div className="dropdown-content" id="task-items">
                        {suggestions.map((t) => (
                          <a key={t.task} className="dropdown-item autowrap" onClick={() => show(t)}>
                            <b>Task {t.task}</b> · {t.task_id} <small style={{ color: '#7a7a7a' }}>· {t.setting} · {t.n_codes} code{t.n_codes === 1 ? '' : 's'}</small>
                          </a>
                        ))}
                        {!suggestions.length && <div className="dropdown-item">No matching trajectories</div>}
                      </div>
                    </div>
                  </div>
                  <br />
                  <div className="content" id="traj-info" style={{ overflowY: 'auto', maxHeight: 400 }}>
                    {task && <Summary task={task} data={data} />}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
