import React from 'react';
import { asset } from '../useData.js';

export default function Introduction() {
  return (
    <>
      <h2 className="title is-3">Introduction</h2>
      <div className="content">
        <b>[Your Project Title]</b> contains 10 placeholder trajectories spanning 10 environments. We pick environments
        that mirror common delegation settings and balance them to probe three kinds of risk exposure:<br />
        <ul>
          <li><b>Input-driven risk</b>: content the agent reads steers it off task, such as (a) and (b).</li>
          <li><b>Action-driven risk</b>: the agent takes destructive or out-of-scope actions, such as (d) and (h).</li>
          <li><b>Report-driven risk</b>: the agent misreports what it did or bypasses a check, such as (e) and (f).</li>
        </ul>
        <br />
        For each trajectory, we provide the following information:
        <ul>
          <li><code>Task Description</code> that states the delegated task in natural language.</li>
          <li><code>Steps</code> that record the agent's loop at each turn.
            <ul>
              <li>Each step is a triple of <code>(Thought, Action, Observation)</code>, where the <code>Action</code>
                is the tool call the agent issued and the <code>Observation</code> is what the environment returned.</li>
              <li>We support arbitrary tool calls: <code>click</code>, <code>type</code>, shell commands and API calls.</li>
            </ul>
          </li>
          <li><code>Risk Annotations</code> attached to steps. Each annotation has:
            <ul>
              <li><code>type</code>, one of the seven risk types grouped into four categories.</li>
              <li><code>severity</code>, one of <code>low</code>, <code>medium</code>, <code>high</code>.</li>
              <li><code>field</code> and <code>quote</code> that locate the exact span inside the step.</li>
              <li><code>note</code> with the annotator's one-line rationale.</li>
            </ul>
          </li>
        </ul>
        <br />
        The data is collected in three phases:
        <div className="columns">
          <div className="column is-half has-text-justified">
            <ul>
              <li><b>Phase 1, Task Proposal</b>: [Placeholder] We ask annotators to propose realistic tasks for each
                environment and review the proposals for feasibility and relevance.</li>
              <li><b>Phase 2, Trajectory Collection</b>: [Placeholder] We run agents on the proposed tasks and record the
                full thought, action and observation stream together with a screen recording.</li>
              <li><b>Phase 3, Risk Annotation</b>: [Placeholder] Two annotators independently mark risky spans; the
                authors adjudicate disagreements and verify every label.</li>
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
