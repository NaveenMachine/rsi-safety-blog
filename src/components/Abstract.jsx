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
              <p>[Placeholder abstract.] We introduce <strong>[Your Project Title]</strong>, an open-coding study of trajectories
                produced by self-improving agents in four settings: continual learning (S1), harness optimization (S2),
                skill evolution (S3) and prompt optimization (S4). Annotators read each trajectory step by step and apply
                codes to step ranges, recording the channel (thought or action), the object acted on and a short note. The
                codes fall into three families: <em>safety</em> (for example deviation from user intent, evaluation
                awareness, verifier gaming, deceptive agent intent), <em>capability</em> (falsely claims success, repeated
                steps, failed runs) and <em>other</em> (recovers after error). This page showcases NK's annotations of
                trajectories 41–80 and lets you browse them by code, see how codes distribute over settings and task
                families, and inspect any trajectory with its coded step ranges highlighted. Replace this paragraph with
                the abstract of your paper.
              </p>
            </div>
            <br />
            <div className="content has-text-justified">
              <p><em>Updates</em></p>
              <ul>
                <li>2026-12-06: Explorer and statistics now use NK's annotations of trajectories 41–80 (export of 2026-11-13).</li>
                <li>2026-12-05: [Placeholder] Project page template created.</li>
                <li>2026-11-13: Annotation export (<a href={asset('data/annotations.json')}>data/annotations.json</a>, built from <code>nk_annotations.json</code>).</li>
                <li>2025-12-01: [Placeholder] Annotation guidelines published in the <a href="#">GitHub Repo</a>.</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
