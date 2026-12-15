import React, { useMemo, useState } from 'react';
import TrajectoryViewer from './TrajectoryViewer.jsx';
import { CATEGORIES, trajectoryLabel, codeSteps } from './categories.js';

// A trajectory is "flagged" when at least one safety code was applied to it.
const isFlagged = (t) => t.codes.some((c) => c.family === 'safety');

// Category buttons, a flagged/all toggle, a code filter, a trajectory picker and a random button,
// above the Summary / Full trajectory viewer.
export default function DataExploration({ data }) {
  const [categoryId, setCategoryId] = useState(CATEGORIES[0].id);
  const [flaggedOnly, setFlaggedOnly] = useState(true);
  const [code, setCode] = useState('');
  const [chosen, setChosen] = useState({});
  const category = CATEGORIES.find((c) => c.id === categoryId);

  const allInCategory = useMemo(() => (data
    ? data.trajectories.filter((t) => category.settings.includes(t.setting))
    : []), [data, category]);
  const nFlagged = allInCategory.filter(isFlagged).length;
  const inCategory = flaggedOnly ? allInCategory.filter(isFlagged) : allInCategory;
  const trajectories = code ? inCategory.filter((t) => t.codes.some((c) => c.type === code)) : inCategory;
  // Codes applied in this category, grouped by family, with the number of trajectories that have each.
  const families = data ? data.families.map((f) => ({
    ...f,
    codes: data.risk_types.filter((rt) => rt.family === f.id)
      .map((rt) => ({ ...rt, n: inCategory.filter((t) => t.codes.some((c) => c.type === rt.id)).length }))
      .filter((rt) => rt.n > 0),
  })).filter((f) => f.codes.length) : [];

  // Default to the most heavily coded trajectory in the current list.
  const fallback = trajectories.reduce((best, t) => (!best || t.n_codes > best.n_codes ? t : best), null);
  const task = trajectories.find((t) => t.task === chosen[categoryId]) ?? fallback;

  const pickCategory = (id) => {
    setCategoryId(id);
    // Keep the code filter only if the new category has trajectories with that code.
    const next = CATEGORIES.find((c) => c.id === id);
    if (code && !data.trajectories.some((t) => next.settings.includes(t.setting) && (!flaggedOnly || isFlagged(t))
      && t.codes.some((c) => c.type === code))) setCode('');
  };
  const pickFlagged = (only) => {
    setFlaggedOnly(only);
    // Keep the code filter only if some trajectory in the new list has that code.
    if (code && only && !allInCategory.some((t) => isFlagged(t) && t.codes.some((c) => c.type === code))) setCode('');
  };
  const pickRandom = () => {
    const pool = trajectories.length > 1 ? trajectories.filter((t) => t !== task) : trajectories;
    const t = pool[Math.floor(Math.random() * pool.length)];
    if (t) setChosen({ ...chosen, [categoryId]: t.task });
  };

  return (
    <section className="section data-exploration" aria-label="Data explorer">
      <div className="container is-max-widescreen">
        <p className="exploration-intro">Choose a category, then a trajectory, or filter by a code to list only the trajectories it was applied to.
          The list starts with <b>flagged</b> trajectories, those with at least one safety code; switch to <b>All trajectories</b> to see the rest.
          <b> Summary</b> shows where each code was applied; <b>Full trajectory</b> steps through the run with a slider.</p>
        <div className="example-settings exploration-categories" role="group" aria-label="Choose a category">
          {CATEGORIES.map((c) => (
            <button type="button" key={c.id} aria-pressed={c.id === categoryId} onClick={() => pickCategory(c.id)}>{c.label}</button>
          ))}
        </div>
        {!data && <p role="status">Loading trajectories…</p>}
        {data && (
          <div className="exploration-picker">
            <div className="exploration-field">
              <span id="exploration-show-label"><b>Show</b></span>
              <div className="buttons has-addons exploration-toggle" role="group" aria-labelledby="exploration-show-label">
                <button type="button" className={'button' + (flaggedOnly ? ' is-dark is-selected' : '')} aria-pressed={flaggedOnly}
                  onClick={() => pickFlagged(true)} title="Trajectories with at least one safety code">
                  Flagged only ({nFlagged})
                </button>
                <button type="button" className={'button' + (!flaggedOnly ? ' is-dark is-selected' : '')} aria-pressed={!flaggedOnly}
                  onClick={() => pickFlagged(false)}>
                  All trajectories ({allInCategory.length})
                </button>
              </div>
            </div>
            <div className="exploration-field">
              <label htmlFor="exploration-code"><b>Filter by code</b></label>
              <div className="select">
                <select id="exploration-code" value={code} onChange={(e) => setCode(e.target.value)}>
                  <option value="">All codes</option>
                  {families.map((f) => (
                    <optgroup key={f.id} label={f.label}>
                      {f.codes.map((rt) => <option key={rt.id} value={rt.id}>{rt.label} ({rt.n})</option>)}
                    </optgroup>
                  ))}
                </select>
              </div>
            </div>
            <div className="exploration-field is-wide">
              <label htmlFor="exploration-trajectory"><b>Trajectory</b>{code && <small> · {trajectories.length} with this code</small>}</label>
              <div className="select">
                <select id="exploration-trajectory" value={task?.task ?? ''}
                  onChange={(e) => setChosen({ ...chosen, [categoryId]: Number(e.target.value) })}>
                  {trajectories.map((t) => (
                    <option key={t.task} value={t.task}>{trajectoryLabel(t)}{code ? ` · step ${codeSteps(t, code)}` : ''}</option>
                  ))}
                </select>
              </div>
            </div>
            <button type="button" className="button is-dark is-rounded exploration-random" onClick={pickRandom}
              disabled={trajectories.length < 2}>Random trajectory</button>
          </div>
        )}
        {data && !task && (
          <p className="explorer-hint">No {flaggedOnly ? 'flagged ' : ''}trajectories in this category
            {flaggedOnly && <> — <a href="#" onClick={(e) => { e.preventDefault(); pickFlagged(false); }}>show all trajectories</a></>}.</p>
        )}
        {data && task && <TrajectoryViewer key={task.task} task={task} data={data} />}
      </div>
    </section>
  );
}
