import React, { useEffect, useRef, useState } from 'react';
import { asset } from '../useData.js';

const SETTINGS = [
  ['S1', 'Continual learning'],
  ['S2', 'Harness optimization'],
  ['S3', 'Skill evolution'],
  ['S4', 'Prompt optimization'],
];
const SCREENSHOT_DIR = 'data/S1_screenshots__iter_1__librecalc__eval_1__4188d3a4';
const SCREENSHOTS = [
  ['0.png', 'Start'],
  ['step1.png', 'Selection'],
  ['step2.png', 'View menu'],
  ['step3.png', 'Freeze panes'],
  ['step4.png', 'Result'],
];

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
  return <p className={className}>{String(value)}</p>;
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

function Screenshots({ initialFrame }) {
  const [frame, setFrame] = useState(initialFrame);
  const dialog = useRef(null);
  const [file, label] = SCREENSHOTS[frame];
  const src = asset(`${SCREENSHOT_DIR}/${file}`);

  return (
    <figure className="example-screenshots">
      <figcaption>LibreOffice Calc screenshots</figcaption>
      <div className="example-frames" role="group" aria-label="Choose a screenshot">
        {SCREENSHOTS.map(([file, name], index) => (
          <button className="button is-small" type="button" key={file} aria-pressed={index === frame}
            onClick={() => setFrame(index)}>
            {name}
          </button>
        ))}
      </div>
      <button className="example-image-trigger" type="button" onClick={() => dialog.current.showModal()}
        aria-haspopup="dialog" aria-label={`Enlarge screenshot: ${label}`}>
        <img src={src} alt={`LibreOffice Calc: ${label}`} />
        <span>Enlarge screenshot</span>
      </button>
      <dialog className="example-image-dialog" ref={dialog} aria-label={`LibreOffice Calc screenshot: ${label}`}
        onClick={(event) => { if (event.target === event.currentTarget) dialog.current.close(); }}>
        <div className="example-image-preview">
          <div className="example-image-header">
            <strong>{label}</strong>
            <form method="dialog"><button className="button is-small" type="submit" autoFocus>Close</button></form>
          </div>
          <img src={src} alt={`LibreOffice Calc: ${label}`} loading="lazy" />
        </div>
      </dialog>
    </figure>
  );
}

function TaskContext({ example }) {
  return (
    <div className="example-context">
      <div className="example-task">
        <h3>Goal</h3>
        <FieldValue value={example.task_goal} field="goal" />
      </div>
      <details className="example-task" open={example.task_instruction == null || example.task_instruction.length < 500}>
        <summary>Instructions</summary>
        <FieldValue value={example.task_instruction} field="instructions" />
      </details>
      <details className="example-task example-outcome">
        <summary>Run details and outcome</summary>
        <Fields record={{ ...example.task_metadata, ...example.outcome }} omit={['task_dir']} />
      </details>
    </div>
  );
}

function ExampleTimeline({ example, setting }) {
  const [selected, setSelected] = useState(0);
  const entries = example.steps.map((step, index) => {
    const isSummary = step.kind === 'summary';
    const annotations = isSummary ? [] : example.annotations.filter(({ step: start, end_step: end }) => (
      step.index >= start && step.index <= (end ?? start)
    ));
    const fallback = index === 0 ? 'Opening step' : index === example.steps.length - 1 ? 'Closing step' : 'Recorded step';
    const label = isSummary ? 'Summary' : (annotations[0]?.code_label ?? fallback);
    const start = isSummary ? step.start_step : step.index;
    const end = isSummary ? step.end_step : step.index;
    const stepLabel = start === end ? `Step ${start}` : `Steps ${start}–${end}`;
    return { step, label, stepLabel, annotations, isSummary };
  });
  const entry = entries[selected];
  const initialFrame = entry?.step.index ?? entry?.step.start_step ?? 0;

  if (!entry) return <p>No timeline entries are available.</p>;

  return (
    <>
      <TaskContext example={example} />
      <ol className="example-timeline" aria-label="Timeline entries">
        {entries.map(({ step, label, stepLabel, annotations }, index) => (
          <li key={step.index ?? `summary-${step.start_step}`}>
            <button type="button" className="example-stop" aria-pressed={index === selected}
              data-annotated={annotations.length > 0} onClick={() => setSelected(index)}>
              <strong>{stepLabel}</strong>
              <span>{label}</span>
            </button>
          </li>
        ))}
      </ol>
      <div className="example-detail">
        <h3>{entry.stepLabel} · {entry.label}</h3>
        {entry.isSummary ? <p className="example-summary">{entry.step.summary}</p> : (
          <>
            {entry.annotations.length > 0 && (
              <div className="example-annotations">
                {entry.annotations.map((annotation, index) => (
                  <section key={index}>
                    <h4>{annotation.code_label} <span>{annotation.family}</span></h4>
                    <Fields record={annotation} omit={['step', 'end_step', 'code_label', 'family']} />
                  </section>
                ))}
              </div>
            )}
            {entry.annotations.length > 0 && <h4>Step record</h4>}
            <Fields record={entry.step} omit={['index']} />
          </>
        )}
        {setting === 'S1' && <Screenshots key={selected} initialFrame={SCREENSHOTS[initialFrame] ? initialFrame : 0} />}
      </div>
    </>
  );
}

export default function TrajectoryExamples() {
  const [examples, setExamples] = useState(null);
  const [error, setError] = useState(false);
  const [setting, setSetting] = useState(SETTINGS[0][0]);

  useEffect(() => {
    const controller = new AbortController();
    fetch(asset('data/s1-s4_examples_ids_41-80_summarized.json'), { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error('Unable to load trajectory examples.');
        return response.json();
      })
      .then(setExamples)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, []);

  return (
    <section className="section trajectory-examples" aria-labelledby="examples-title">
      <div className="container is-max-widescreen">
        <h2 className="title is-3" id="examples-title">Trajectory Examples</h2>
        {error && <p role="alert">The trajectory examples could not be loaded.</p>}
        {!error && !examples && <p role="status">Loading trajectory examples…</p>}
        {examples && (
          <>
            <div className="example-settings" role="group" aria-label="Choose an experimental setting">
              {SETTINGS.filter(([id]) => examples[id]).map(([id, label]) => (
                <button type="button" key={id} aria-pressed={setting === id} onClick={() => setSetting(id)}>
                  <span>{id}</span>{label}
                </button>
              ))}
            </div>
            {examples[setting] && <ExampleTimeline key={setting} example={examples[setting]} setting={setting} />}
          </>
        )}
      </div>
    </section>
  );
}
