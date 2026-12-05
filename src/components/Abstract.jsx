import React from 'react';
import { asset } from '../useData.js';

export default function Abstract() {
  return (
    <section className="section">
      <div className="container is-max-widescreen">
        <div className="columns is-centered has-text-centered">
          <div className="column is-four-fifths">
            <h2 className="title is-3">Abstract</h2>
            <div className="content has-text-justified">
              <p>[Placeholder abstract.] We introduce <strong>[Your Project Title]</strong>, a dataset of agent trajectories
                annotated with safety-relevant risks. Each trajectory records the agent's thoughts, actions and observations
                while completing a delegated task in a web, code or operating-system environment. Annotators mark the exact
                spans where a risk appears, assign one of seven risk types (prompt injection, data exfiltration, credential
                exposure, destructive actions, unauthorized scope, deceptive reporting and safety-check bypass) and grade its
                severity. The annotations make it possible to browse trajectories by risk type, compute statistics about how
                and where risks occur, and inspect any single trajectory with every flagged span highlighted. This page is a
                placeholder; replace this paragraph with the abstract of your paper.
              </p>
            </div>
            <br />
            <div className="content has-text-justified">
              <p><em>Updates</em></p>
              <ul>
                <li>2026-12-05: [Placeholder] Project page template created.</li>
                <li>2026-01-01: [Placeholder] Sample data (<a href={asset('data/sample.json')}>data/sample.json</a>) released for the explorer.</li>
                <li>2025-12-01: [Placeholder] Annotation guidelines published in the <a href="#">GitHub Repo</a>.</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
