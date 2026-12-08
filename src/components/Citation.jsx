import React from 'react';

const BIBTEX = `@misc{lal2026risktrace,
  title={RiskTrace: Open-Coding Safety Risks in Self-Improving Agent Trajectories},
  author={Yash Kumar Lal and Jaylen Jones and Naveen Kamath and Tianhong Liu and Harsh Kohli and M Saiful Bari and Weitong Ruan and Rajiv Dhavan and Rahul Gupta and Huan Sun},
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
