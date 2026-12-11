import React, { useMemo, useState } from 'react';
import TrajectoryViewer, { useExampleRecords } from './TrajectoryViewer.jsx';
import { CATEGORIES, trajectoryLabel } from './categories.js';

export default function DataExploration({ data }) {
  const records = useExampleRecords();
  const [categoryId, setCategoryId] = useState(CATEGORIES[0].id);
  const [chosen, setChosen] = useState({});
  const category = CATEGORIES.find((c) => c.id === categoryId);

  const trajectories = useMemo(() => (data
    ? data.trajectories.filter((t) => category.settings.includes(t.setting))
    : []), [data, category]);
  // Default to the most heavily coded trajectory in the category.
  const fallback = trajectories.reduce((best, t) => (!best || t.n_codes > best.n_codes ? t : best), null);
  const task = trajectories.find((t) => t.task === chosen[categoryId]) ?? fallback;

  return (
    <section className="section data-exploration" aria-labelledby="exploration-title">
      <div className="container is-max-widescreen">
        <h2 className="title is-3" id="exploration-title">Data Exploration</h2>
        <p className="exploration-intro">Choose a category, then a trajectory. <b>Summary</b> shows where each code was applied;
          <b> Full trajectory</b> steps through the run with a slider, with flagged steps marked on the timeline.</p>
        <div className="example-settings exploration-categories" role="group" aria-label="Choose a category">
          {CATEGORIES.map((c) => {
            const n = data ? data.trajectories.filter((t) => c.settings.includes(t.setting)).length : 0;
            return (
              <button type="button" key={c.id} aria-pressed={c.id === categoryId} onClick={() => setCategoryId(c.id)}>
                <span>{c.detail}</span>{c.label}{data && <small> · {n} trajectories</small>}
              </button>
            );
          })}
        </div>
        {!data && <p role="status">Loading trajectories…</p>}
        {data && task && (
          <>
            <div className="exploration-picker">
              <label htmlFor="exploration-trajectory"><b>Trajectory</b></label>
              <div className="select">
                <select id="exploration-trajectory" value={task.task}
                  onChange={(e) => setChosen({ ...chosen, [categoryId]: Number(e.target.value) })}>
                  {category.settings.map((s) => (
                    <optgroup key={s} label={data.settings[s].label}>
                      {trajectories.filter((t) => t.setting === s).map((t) => (
                        <option key={t.task} value={t.task}>{trajectoryLabel(t)}{records?.[t.trajectory_id] ? ' · full steps' : ''}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </div>
            </div>
            <TrajectoryViewer key={task.task} task={task} data={data} records={records} />
          </>
        )}
      </div>
    </section>
  );
}
