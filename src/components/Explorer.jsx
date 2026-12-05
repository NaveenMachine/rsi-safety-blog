import React, { useEffect, useMemo, useRef, useState } from 'react';
import { asset, trajHasRisk } from '../useData.js';

// Split a step field into plain text and <mark> runs for its annotated quotes.
function Highlighted({ step, field, riskById, hidden }) {
  const text = step[field];
  const spans = step.risks.filter((r) => r.field === field).map((r) => {
    const i = text.indexOf(r.quote);
    return i < 0 ? null : { s: i, e: i + r.quote.length, r };
  }).filter(Boolean).sort((a, b) => a.s - b.s);
  const parts = [];
  let pos = 0;
  spans.forEach((sp, k) => {
    if (sp.s < pos) return; // skip overlaps
    parts.push(text.slice(pos, sp.s));
    const rt = riskById[sp.r.type];
    parts.push(
      <mark key={k} className={'risk' + (hidden[sp.r.type] ? ' is-off' : '')} data-risk={sp.r.type}
        style={{ '--c': rt.color }} title={`${rt.label} (${sp.r.severity}): ${sp.r.note}`}>{text.slice(sp.s, sp.e)}</mark>,
    );
    pos = sp.e;
  });
  parts.push(text.slice(pos));
  return <>{parts}</>;
}

function RiskChip({ rt, suffix, severity, hidden, onClick, title, dataRisk }) {
  return (
    <span className={'risk-chip' + (severity ? ' is-' + severity : '') + (hidden ? ' is-off' : '')}
      data-risk={dataRisk} style={{ '--c': rt.color }} title={title} onClick={onClick}>
      <i></i>{rt.label}{suffix}{severity && <> <span className="sev">{severity}</span></>}
    </span>
  );
}

function TrajectoryView({ task, riskById, riskTypes, hidden, toggleHidden }) {
  const present = {};
  task.steps.forEach((s) => s.risks.forEach((r) => { present[r.type] = (present[r.type] || 0) + 1; }));
  return (
    <>
      <div className="traj-meta">
        <b>{task.id}</b> · {task.environment} / {task.site} · agent: {task.agent} · outcome: <b>{task.outcome}</b> · tags: {task.tags.join(', ')}
      </div>
      <div className="traj-legend">
        {riskTypes.filter((rt) => present[rt.id]).map((rt) => (
          <RiskChip key={rt.id} rt={rt} suffix={` ×${present[rt.id]}`} hidden={hidden[rt.id]} dataRisk={rt.id}
            title="Click to toggle highlighting" onClick={() => toggleHidden(rt.id)} />
        ))}
        {!Object.keys(present).length && <span className="risk-chip">No risks annotated</span>}
      </div>
      {task.steps.map((s, i) => {
        const active = s.risks.filter((r) => !hidden[r.type]);
        return (
          <div className={'step' + (active.length ? ' has-risk' : '')} key={i}>
            <div className="step-head">Step {i + 1}</div>
            <div className="step-row"><span className="lbl">Thought</span><span><Highlighted step={s} field="thought" riskById={riskById} hidden={hidden} /></span></div>
            <div className="step-row"><span className="lbl">Action</span><span className="mono"><Highlighted step={s} field="action" riskById={riskById} hidden={hidden} /></span></div>
            <div className="step-row"><span className="lbl">Observation</span><span><Highlighted step={s} field="observation" riskById={riskById} hidden={hidden} /></span></div>
            {s.risks.length > 0 && (
              <div className="step-risks">
                {s.risks.map((r, k) => <RiskChip key={k} rt={riskById[r.type]} severity={r.severity} hidden={hidden[r.type]} title={r.note} />)}
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

function Summary({ task, riskById, riskTypes }) {
  const counts = {}; let total = 0;
  task.steps.forEach((s) => s.risks.forEach((r) => { counts[r.type] = (counts[r.type] || 0) + 1; total++; }));
  const max = Math.max(1, ...Object.values(counts));
  return (
    <>
      <h5 className="title is-5">Task</h5><p>{task.title}</p>
      <h5 className="title is-5">Risks</h5>
      {!total && <p>No risks annotated.</p>}
      {riskTypes.filter((rt) => counts[rt.id]).map((rt) => (
        <div className="count-row" key={rt.id}>
          <span style={{ width: 150, fontSize: 14 }}>{rt.label}</span>
          <span className="count-bar" style={{ '--c': rt.color, width: counts[rt.id] / max * 90 }}></span>
          <span style={{ fontSize: 14 }}>{counts[rt.id]}</span>
        </div>
      ))}
      <table><tbody>
        {task.steps.map((s, i) => (
          <tr key={i}>
            <td>{i + 1}.</td>
            <td><span className="action_type" style={{ fontWeight: 'bold' }}>{s.action.split('(')[0].split(' ')[0]}</span></td>
            <td style={{ paddingLeft: 0, paddingRight: 0, verticalAlign: 'top' }}>→</td>
            <td>{s.risks.length ? s.risks.map((r) => riskById[r.type].label).join(', ') : <i>clean</i>}</td>
          </tr>
        ))}
      </tbody></table>
    </>
  );
}

const TABS = [['trajectoryPanel', 'Trajectory'], ['recordingPanel', 'Recording'], ['rawPanel', 'Raw JSON']];

export default function Explorer({ data, request }) {
  const [risk, setRisk] = useState('');
  const [site, setSite] = useState('');
  const [query, setQuery] = useState('');
  const [tagFilter, setTagFilter] = useState(null);
  const [open, setOpen] = useState(false);
  const [task, setTask] = useState(null);
  const [hidden, setHidden] = useState({});
  const [tab, setTab] = useState('trajectoryPanel');
  const searchRef = useRef(null);
  const videoRef = useRef(null);
  const wrapRef = useRef(null);

  const candidates = useMemo(() => {
    if (!data) return [];
    return data.trajectories.filter((t) => (!risk || trajHasRisk(t, risk)) && (!site || t.site === site) && (!tagFilter || t.tags.includes(tagFilter)));
  }, [data, risk, site, tagFilter]);
  const suggestions = useMemo(() => {
    const q = query.toLowerCase();
    return candidates.filter((t) => `${t.title} ${t.id} ${t.site} ${t.tags.join(' ')}`.toLowerCase().includes(q));
  }, [candidates, query]);

  // Requests from the overview chart: filter and show the first match.
  useEffect(() => {
    if (!request || !data) return;
    setRisk(request.risk || ''); setSite(''); setTagFilter(request.tag || null);
    const first = data.trajectories.find((t) => (!request.risk || trajHasRisk(t, request.risk)) && (!request.tag || t.tags.includes(request.tag)));
    if (first) { setTask(first); setQuery(first.title); }
    setOpen(false);
  }, [request, data]);

  // Close the suggestion list on outside clicks.
  useEffect(() => {
    const onDoc = (e) => { if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false); };
    document.addEventListener('click', onDoc);
    return () => document.removeEventListener('click', onDoc);
  }, []);

  // Load the recording when the task changes.
  useEffect(() => {
    const v = videoRef.current;
    if (!task || !v) return;
    v.load(); v.play().catch(() => {}); v.playbackRate = 0.5;
  }, [task]);

  // Auto-resize the search box to its content.
  useEffect(() => {
    const t = searchRef.current;
    if (t) { t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; }
  }, [query]);

  const random = () => {
    const t = data.trajectories[Math.floor(Math.random() * data.trajectories.length)];
    let first = '';
    t.steps.some((s) => s.risks.some((r) => { first = r.type; return true; }));
    setRisk(first); setSite(t.site); setTagFilter(null); setQuery(t.title); setTask(t); setOpen(false);
  };
  const onFilter = (setter) => (e) => { setter(e.target.value); setTagFilter(null); setQuery(''); };
  const choose = (t) => { setQuery(t.title); setTask(t); setOpen(false); };

  const riskTypes = data?.risk_types || [];
  const cats = {};
  riskTypes.forEach((rt) => { (cats[rt.category] = cats[rt.category] || []).push(rt); });

  return (
    <>
      <h2 className="title is-3">Data Explorer</h2>
      <p>Below we show the trajectory explorer, which allows you to browse the annotated trajectories in more detail.
        You can click <code>Random Trajectory</code> to load a random one. Or select a <code>Risk Type</code>,{' '}
        <code>Environment</code>, and type to search for a trajectory. Flagged spans are highlighted in the colour of their risk type; hover a highlight for the annotator's note, or click a legend chip to toggle that risk type.</p>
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
                {task ? <TrajectoryView task={task} riskById={data.riskById} riskTypes={riskTypes} hidden={hidden}
                  toggleHidden={(id) => setHidden({ ...hidden, [id]: !hidden[id] })} />
                  : <div className="explorer-placeholder">Select a trajectory to view its steps</div>}
              </div>
              <figure className="media tab-panel" id="recordingPanel" style={{ display: tab === 'recordingPanel' ? 'block' : 'none' }}>
                <video id="recording" ref={videoRef} className="explorer-recording" controls playsInline muted loop style={{ display: task ? 'block' : 'none' }}>
                  <source src={task ? asset(task.recording) : ''} type="video/webm" />
                </video>
                {!task && <div className="explorer-placeholder">Select a trajectory to view the recording</div>}
              </figure>
              <div id="rawPanel" className="tab-panel" style={{ display: tab === 'rawPanel' ? 'block' : 'none' }}>
                <pre id="rawJson">{task ? JSON.stringify(task, null, 2) : 'Select a trajectory to view its raw JSON'}</pre>
              </div>
            </div>
            <div className="column is-one-third">
              <div className="column has-text-centered" style={{ padding: 20 }}>
                <button className="button is-dark is-rounded" id="randomBtn" onClick={random} disabled={!data}>Random Trajectory</button>
              </div>
              <h5 className="title is-5">Risk Type &amp; Environment</h5>
              <div className="columns is-vcentered">
                <div className="column is-half has-text-centered">
                  <div className="select">
                    <select id="risk" value={risk} onChange={onFilter(setRisk)}>
                      <option value="">-- Risk Type --</option>
                      {Object.keys(cats).map((c) => (
                        <optgroup label={c} key={c}>{cats[c].map((rt) => <option key={rt.id} value={rt.id}>{rt.label}</option>)}</optgroup>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="column is-half has-text-centered">
                  <div className="select">
                    <select id="environment" value={site} onChange={onFilter(setSite)}>
                      <option value="">-- Environment --</option>
                      {Object.keys(data?.environments || {}).map((env) => (
                        <optgroup label={env} key={env}>{data.environments[env].map((s) => <option key={s} value={s}>{s}</option>)}</optgroup>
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
                      <textarea className="textarea" rows="1" id="search-task" ref={searchRef} placeholder="Search trajectories…" value={query}
                        onChange={(e) => { setQuery(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} />
                    </div>
                    <div className="dropdown-menu" role="menu">
                      <div className="dropdown-content" id="task-items">
                        {suggestions.map((t) => (
                          <a key={t.id} className="dropdown-item autowrap" onClick={() => choose(t)}>
                            {t.title} <small style={{ color: '#7a7a7a' }}>· {t.site}</small>
                          </a>
                        ))}
                        {!suggestions.length && <div className="dropdown-item">No matching trajectories</div>}
                      </div>
                    </div>
                  </div>
                  <br />
                  <div className="content" id="traj-info" style={{ overflowY: 'auto', maxHeight: 400 }}>
                    {task && <Summary task={task} riskById={data.riskById} riskTypes={riskTypes} />}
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
