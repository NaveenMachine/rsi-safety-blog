import React from 'react';

const BIBTEX = `@misc{placeholder2026project,
  title={[Your Project Title]: Annotated Agent Trajectories for Safety Research},
  author={[Author One] and [Author Two] and [Author Three] and [Author Four] and [Author Five] and [Author Six] and [Author Seven] and [Author Eight]},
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
