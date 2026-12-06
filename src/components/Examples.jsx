import React from 'react';

// Picks the most heavily coded trajectories (safety codes first) for the gallery.
export function pickExamples(data, n = 9) {
  const score = (t) => t.codes.filter((c) => c.family === 'safety').length * 10 + t.n_codes;
  return [...data.trajectories].sort((a, b) => score(b) - score(a) || a.task - b.task).slice(0, n).sort((a, b) => a.task - b.task);
}

// Compact step timeline: one lane per application, no labels.
function MiniTimeline({ task, riskById }) {
  const W = 300, lane = 7, top = 4;
  const N = Math.max(task.max_step, 1);
  const x = (s) => 2 + (s - 1) / N * (W - 4);
  const H = top + task.codes.length * lane + 16;
  return (
    <svg className="mini-timeline" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{ height: H }}>
      {task.codes.map((c, i) => (
        <rect key={i} x={x(c.step)} y={top + i * lane} width={Math.max(x(c.end_step + 1) - x(c.step), 4)} height={lane - 2} rx={1.5} fill={riskById[c.type].color}>
          <title>{`${riskById[c.type].label}: steps ${c.step}–${c.end_step}`}</title>
        </rect>
      ))}
      <line x1={2} x2={W - 2} y1={H - 9} y2={H - 9} stroke="#b5b5b5" />
      <text x={2} y={H - 1} className="tick">1</text>
      <text x={W - 2} y={H - 1} className="tick" textAnchor="end">step {N}</text>
    </svg>
  );
}

function ExampleCard({ letter, task, data, onOpen }) {
  const counts = {};
  task.codes.forEach((c) => { counts[c.type] = (counts[c.type] || 0) + 1; });
  const note = task.codes.find((c) => c.note && c.family === 'safety') || task.codes.find((c) => c.note);
  return (
    <div className="column example-col" style={{ position: 'relative', width: '100%', padding: 0 }}>
      <div className="overlay">
        <p>({letter}) Task {task.task} · {task.task_family} · {task.setting} · {task.n_codes} code{task.n_codes === 1 ? '' : 's'}</p>
      </div>
      <div className="example-card" onClick={() => onOpen(task.task)} title="Open in the explorer">
        <MiniTimeline task={task} riskById={data.riskById} />
        <div className="example-chips">
          {data.risk_types.filter((rt) => counts[rt.id]).map((rt) => (
            <span className="risk-chip" key={rt.id} style={{ '--c': rt.color }}><i></i>{rt.label}{counts[rt.id] > 1 ? ` ×${counts[rt.id]}` : ''}</span>
          ))}
        </div>
        {note && <div className="example-note"><b>Step{note.end_step !== note.step ? `s ${note.step}–${note.end_step}` : ` ${note.step}`}:</b> {note.note}</div>}
        <div className="example-open">Open in explorer →</div>
      </div>
    </div>
  );
}

export default function Examples({ data, onOpenTask }) {
  const examples = data ? pickExamples(data) : [];
  const rows = [examples.slice(0, 3), examples.slice(3, 6), examples.slice(6, 9)];
  return (
    <section className="hero teaser">
      <div className="container is-max-widescreen">
        <div className="columns is-centered">
          <div className="column highlight is-8 content">
            <span style={{ fontWeight: 'bold' }}>
              RiskTrace is an open-coding study of self-improving agent trajectories. This page showcases the annotations
              of trajectories 41–80: 40 trajectories from 4 self-improvement settings with 65 applied codes drawn from
              17 codes in 3 families that:<br />
              <ul>
                <li>Mark the exact step ranges where safety-relevant behaviour appears.</li>
                <li>Separate safety codes from capability failures and recoveries.</li>
                <li>Make risky behaviour easy to browse, compare and inspect.</li>
              </ul>
            </span>
            <br />
          </div>
        </div>
        <div className="column is-centered has-text-centered is-10 is-offset-1" id="teaserVideos">
          {data ? rows.map((row, i) => (
            <div className="columns is-centered is-variable is-0" key={i}>
              {row.map((t, j) => <ExampleCard key={t.task} letter={String.fromCharCode(97 + i * 3 + j)} task={t} data={data} onOpen={onOpenTask} />)}
            </div>
          )) : <div className="explorer-placeholder">Loading examples…</div>}
          <p className="examples-caption">Nine of the most heavily coded trajectories. Each card shows the coded step ranges on a step timeline, the applied codes and one annotator note; click a card to open it in the explorer.</p>
        </div>
      </div>
    </section>
  );
}
