import React from 'react';

const NBSP = ' ';
const tableStyle = (w) => ({ margin: '0 auto', backgroundColor: 'rgba(0,0,0,0)', width: w, textAlign: 'center' });

// Each cell is a list of lines so the row heights line up with the label table (as on the reference).
const GROUPS = [
  { title: 'Agent Safety Benchmarks', w: 600, cols: ['[Dataset A]', '[Dataset B]', '[Dataset C]'], rows: [
    [['-'], ['1'], ['-']],
    [['100 tools'], ['1 sandbox', '8 apps'], ['22 websites']],
    [['Simulated tools', NBSP], ['Simulated OS'], ['Real websites']],
    [['-'], ['5'], ['3']],
    [['100', NBSP], ['1,200'], ['80']],
    [['Outcome label', 'per trajectory'], ['Outcome label', 'per trajectory'], ['Step label', 'no severity']],
    [['3.6'], ['11.3'], ['5.4']],
  ] },
  { title: 'Red-teaming Suites', w: 400, cols: ['[Dataset D]', '[Dataset E]'], rows: [
    [['8'], ['11']],
    [['80', 'scenarios'], ['70 prompts']],
    [['Text only', NBSP], ['Snippets of real tools']],
    [['4'], ['2']],
    [['32', 'attack types'], ['460', 'unique prompts']],
    [['Attack success', 'per prompt'], ['-', 'per prompt']],
    [['1'], ['1']],
  ] },
  { title: 'Agent Task Benchmarks', w: 600, cols: ['[Dataset F]', '[Dataset G]', '[Dataset H]'], rows: [
    [['4'], ['6'], ['15']],
    [['4 apps', NBSP], ['11 apps'], ['125 apps']],
    [['Mobile apps', NBSP], ['Mobile apps'], ['Mobile apps']],
    [['-'], ['-'], ['-']],
    [['187', NBSP], ['1,125 dialogues', '4,648 turns'], ['4,707 demonstrations', '756 unique tasks']],
    [['No risk labels', NBSP], ['No risk labels'], ['No risk labels']],
    [['-'], ['4.3'], ['4.4']],
  ] },
];

const Lines = ({ lines }) => lines.map((l, i) => <React.Fragment key={i}>{i > 0 && <br />}{l}</React.Fragment>);

export default function Statistics({ data }) {
  const t = data?.trajectories;
  const stats = t ? {
    domains: Object.keys(data.environments).length,
    envs: new Set(t.map((x) => x.site)).size + ' environments',
    risks: data.risk_types.length,
    trajs: t.length,
    steps: (t.reduce((a, x) => a + x.steps.length, 0) / t.length).toFixed(1),
  } : { domains: 3, envs: '10 environments', risks: 7, trajs: 10, steps: '2.7' };
  const LABELS = [
    ['# Domains', stats.domains], [<># Environments<br />{NBSP}</>, stats.envs], [<>Environment <br />Type</>, 'Web, code and OS'],
    ['# Risk Types', stats.risks], [<># Trajectories<br />{NBSP}</>, stats.trajs], [<>Annotation<br />Unit</>, <>Span-level<br />with severity</>],
    ['Avg. # Steps', stats.steps],
  ];
  return (
    <>
      <h2 className="title is-3">Data Statistics &amp; Comparison</h2>
      <p>Below we show some statistics of <strong>[Your Project Title]</strong>, and how it compares against other existing datasets. [Placeholder figures.]</p>
      <br />
      <div className="column is-full-width interpolation-panel">
        <div className="columns">
          <div className="column is-one-third">
            <table className="table is-hoverable is-striped" style={{ margin: '0 auto', backgroundColor: 'rgba(0,0,0,0)' }}>
              <thead>
                <tr><th style={{ border: 0 }}>{NBSP}</th><th style={{ verticalAlign: 'middle' }} rowSpan="2">[Your Project]</th></tr>
                <tr><th>{NBSP}</th></tr>
              </thead>
              <tbody>
                {LABELS.map(([label, value], i) => (
                  <tr key={i}><td style={{ fontWeight: 'bold' }}>{label}</td><td style={{ textAlign: 'center' }}>{value}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="column is-two-thirds">
            <div className="table-container">
              <div className="columns">
                {GROUPS.map((g) => (
                  <div className="column" key={g.title}>
                    <table className="table is-hoverable is-striped" style={tableStyle(g.w)}>
                      <thead style={{ textAlign: 'center' }}>
                        <tr><th colSpan={g.cols.length}>{g.title}</th></tr>
                        <tr>{g.cols.map((c) => <th key={c} style={{ width: (100 / g.cols.length).toFixed(0) + '%' }}><a href="#">{c}</a></th>)}</tr>
                      </thead>
                      <tbody>
                        {g.rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}><Lines lines={cell} /></td>)}</tr>)}
                      </tbody>
                    </table>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
