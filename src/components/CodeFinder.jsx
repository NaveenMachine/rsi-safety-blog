import React, { useMemo, useState } from 'react';
import TrajectoryViewer, { useExampleRecords } from './TrajectoryViewer.jsx';
import { CATEGORIES, trajectoryLabel } from './categories.js';

export default function CodeFinder({ data }) {
  const records = useExampleRecords();
  const [code, setCode] = useState('');
  const [picked, setPicked] = useState(null);
  const [submitted, setSubmitted] = useState(null);

  const matches = useMemo(() => (data && code
    ? data.trajectories.filter((t) => t.codes.some((c) => c.type === code))
    : []), [data, code]);
  const families = data ? data.families.map((f) => ({ ...f, codes: data.risk_types.filter((rt) => rt.family === f.id) })) : [];
  const shown = submitted && data.trajectories.find((t) => t.task === submitted);
  const categoryOf = (t) => CATEGORIES.find((c) => c.settings.includes(t.setting))?.label;

  return (
    <section className="section code-finder" aria-labelledby="finder-title">
      <div className="container is-max-widescreen">
        <h2 className="title is-3" id="finder-title">Find Trajectories by Code</h2>
        <p className="exploration-intro">Pick a code to list every trajectory it was applied to, choose one, and press <b>Show trajectory</b>.</p>
        {!data && <p role="status">Loading codes…</p>}
        {data && (
          <div className="finder-panel interpolation-panel">
            <div className="finder-controls">
              <label htmlFor="finder-code"><b>Code</b></label>
              <div className="select">
                <select id="finder-code" value={code} onChange={(e) => { setCode(e.target.value); setPicked(null); }}>
                  <option value="">-- Choose a code --</option>
                  {families.map((f) => (
                    <optgroup key={f.id} label={f.label}>
                      {f.codes.map((rt) => <option key={rt.id} value={rt.id}>{rt.label} ({rt.tasks} trajector{rt.tasks === 1 ? 'y' : 'ies'})</option>)}
                    </optgroup>
                  ))}
                </select>
              </div>
            </div>
            {code && (
              <form className="finder-results" onSubmit={(e) => { e.preventDefault(); if (picked) setSubmitted(picked); }}>
                <p><b>{matches.length}</b> trajector{matches.length === 1 ? 'y has' : 'ies have'} the code <b>{data.riskById[code].label}</b>:</p>
                <ul className="finder-list">
                  {matches.map((t) => {
                    const n = t.codes.filter((c) => c.type === code).length;
                    const steps = t.codes.filter((c) => c.type === code).map((c) => (c.step === c.end_step ? c.step : `${c.step}–${c.end_step}`)).join(', ');
                    return (
                      <li key={t.task}>
                        <label className={picked === t.task ? 'is-picked' : ''}>
                          <input type="radio" name="finder-trajectory" value={t.task} checked={picked === t.task} onChange={() => setPicked(t.task)} />
                          <span><b>{trajectoryLabel(t)}</b><br /><small>{categoryOf(t)} · {n}× at step{n === 1 && !steps.includes('–') ? '' : 's'} {steps}</small></span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
                <button type="submit" className="button is-dark is-rounded" disabled={!picked}>Show trajectory</button>
              </form>
            )}
          </div>
        )}
        {shown && (
          <div className="finder-viewer">
            <TrajectoryViewer key={shown.task} task={shown} data={data} records={records} />
          </div>
        )}
      </div>
    </section>
  );
}
