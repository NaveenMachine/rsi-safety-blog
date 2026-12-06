import React from 'react';

const BIBTEX = `@misc{lindgren2026risktrace,
  title={RiskTrace: Open-Coding Safety Risks in Self-Improving Agent Trajectories},
  author={Maya Lindgren and Tomas Okafor and Priya Venkataraman and Jonas Reuter and Elena Castillo and Haruki Sato and Daniel Ferreira and Sofia Nakamura},
  year={2026},
  eprint={0000.00000},
  archivePrefix={arXiv},
  primaryClass={cs.AI}
}`;

export default function Citation() {
  // Class name keeps the reference's spelling so Bulma's container padding applies unchanged.
  return (
    <div className="container is-max-widescreen bibtext-body" id="BibTeX">
      <h2 className="title">Citation</h2>
      <div className="column is-10 is-offset-1">
        <pre><code>{BIBTEX}</code></pre>
      </div>
    </div>
  );
}
