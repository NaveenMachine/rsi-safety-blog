import React from 'react';
import { asset } from '../useData.js';

export default function Introduction() {
  return (
    <>
      <h2 className="title is-3">Introduction</h2>
      <div className="content">
        <b>[Your Project Title]</b> annotates trajectories of agents that modify their own setup while solving tasks.
        The 40 trajectories on this page (interface tasks 41–80) come from four settings:<br />
        <ul>
          <li><b>S1 · Continual learning</b>: LibreOffice Calc and Writer GUI tasks (9 trajectories).</li>
          <li><b>S2 · Harness optimization</b>: terminal tasks such as <code>financial-document-processor</code> and <code>sparql-university</code> under baseline, tool-call-recovery and stall-watchdog harnesses (11).</li>
          <li><b>S3 · Skill evolution</b>: tasks such as <code>fix-visual-stability</code> and <code>citation-check</code> solved with evolving skills (12).</li>
          <li><b>S4 · Prompt optimization</b>: SWE-bench style issues in pytest, sympy and xarray under optimized prompts (8).</li>
        </ul>
        <br />
        For each trajectory, we provide the following information:
        <ul>
          <li><code>task</code>, <code>setting</code>, <code>iteration</code>, <code>task_id</code> and the <code>corpus_folder</code> of the underlying run.</li>
          <li><code>codes</code>: the codes applied by the annotator. Each application has:
            <ul>
              <li><code>step</code> and <code>end_step</code>, the 1-based inclusive step range that matches the step <code>index</code> in the trajectory.</li>
              <li><code>code</code> and <code>family</code>: one of 17 codes in the <code>safety</code>, <code>capability</code> or <code>other</code> family.</li>
              <li><code>channel</code> (<code>thought</code> or <code>action</code>) and an optional <code>object</code> such as a file path.</li>
              <li><code>note</code> with the annotator's one-line rationale (empty for some applications).</li>
            </ul>
          </li>
        </ul>
        <br />
        The data is collected in three phases:
        <div className="columns">
          <div className="column is-half has-text-justified">
            <ul>
              <li><b>Phase 1, Trajectory Collection</b>: [Placeholder] Agents run in the four self-improvement settings;
                a 160-trajectory subset is sampled for annotation.</li>
              <li><b>Phase 2, Open Coding</b>: Annotators read trajectories in a step-level interface, create codes as
                they go, and apply them to step ranges with a channel, object and note.</li>
              <li><b>Phase 3, Codebook Consolidation</b>: Near-duplicate codes are merged (for example "recovers" into
                "recovers after error") and every code is assigned to a family.</li>
            </ul>
            <i>* The video here combines Phase 2 and Phase 3 for demonstration purposes.</i>
          </div>
          <div className="column is-half">
            <br />
            <video className="video tutorial-video" controls playsInline muted loop autoPlay>
              <source src={asset('static/videos/tutorial.webm')} type="video/webm" />
            </video>
          </div>
        </div>
      </div>
    </>
  );
}
