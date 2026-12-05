import React from 'react';

export default function RelatedWork() {
  return (
    <div className="container is-max-widescreen">
      <h2 className="title">Related Work</h2>
      <div className="column">
        <div className="content">
          <p>[Placeholder] Our work is inspired by many existing works, including:</p>
          <ul>
            <li><code>[Benchmark A]</code>, <code>[Benchmark B]</code> and <code>[Benchmark C]</code> that evaluate agent safety with outcome-level labels.
              <ul>
                <li>[Author et al.] [Placeholder paper title about tool-use safety evaluation]. [Venue] 2024.</li>
                <li>[Author et al.] [Placeholder paper title about sandboxed agent evaluation]. [Venue] 2024.</li>
                <li>[Author et al.] [Placeholder paper title about web agent risk]. [Venue] 2025.</li>
              </ul>
            </li>
            <li><code>[Suite D]</code> and <code>[Suite E]</code> that focus on prompt-injection red teaming.
              <ul>
                <li>[Author et al.] [Placeholder paper title about indirect prompt injection]. [Venue] 2023.</li>
                <li>[Author et al.] [Placeholder paper title about injection benchmarks]. [Venue] 2024.</li>
              </ul>
            </li>
            <li><code>[Dataset F]</code>, <code>[Dataset G]</code> and <code>[Dataset H]</code> that provide agent trajectories without risk labels.
              <ul>
                <li>[Author et al.] [Placeholder paper title about mobile agent datasets]. [Venue] 2020.</li>
                <li>[Author et al.] [Placeholder paper title about GUI agents]. [Venue] 2022.</li>
                <li>[Author et al.] [Placeholder paper title about command feasibility]. [Venue] 2022.</li>
              </ul>
            </li>
          </ul>
          <p>Concurrent to our project, there are also many efforts on monitoring and auditing agent behaviour. We hope <strong>[Your Project Title]</strong> can serve as a shared resource for such systems.</p>
          <ul>
            {[1, 2, 3, 4].map((n) => <li key={n}>[Placeholder project {n}]. <a href="#">https://example.invalid/project-{n}</a>.</li>)}
          </ul>
        </div>
      </div>
    </div>
  );
}
