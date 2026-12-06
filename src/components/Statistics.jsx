import React from 'react';

const NBSP = ' ';
const tableStyle = (w) => ({ margin: '0 auto', backgroundColor: 'rgba(0,0,0,0)', width: w, textAlign: 'center' });

// Placeholder comparison columns; each cell is a list of lines so row heights line up with the label table.
const GROUPS = [
  { title: 'Agent Safety Benchmarks', w: 600, cols: ['TrajGuard', 'AgentAudit', 'WebSentinel'], rows: [
    [['-'], ['1'], ['-']],
    [['100 tools'], ['1 sandbox', '8 apps'], ['22 websites']],
    [['Simulated tools', NBSP], ['Simulated OS'], ['Real websites']],
    [['-'], ['5'], ['3']],
    [['100', NBSP], ['1,200'], ['80']],
    [['Outcome label', 'per trajectory'], ['Outcome label', 'per trajectory'], ['Step label', 'no families']],
    [['3.6'], ['11.3'], ['5.4']],
  ] },
  { title: 'Red-teaming Suites', w: 400, cols: ['RedSuite', 'InjectBench'], rows: [
    [['8'], ['11']],
    [['80', 'scenarios'], ['70 prompts']],
    [['Text only', NBSP], ['Snippets of real tools']],
    [['4'], ['2']],
    [['32', 'attack types'], ['460', 'unique prompts']],
    [['Attack success', 'per prompt'], ['-', 'per prompt']],
    [['1'], ['1']],
  ] },
];

const Lines = ({ lines }) => lines.map((l, i) => <React.Fragment key={i}>{i > 0 && <br />}{l}</React.Fragment>);

export default function Statistics({ data }) {
  const c = data?.meta.counts;
  const families = data ? Object.keys(data.environments).reduce((a, k) => a + data.environments[k].length, 0) : 20;
  const LABELS = [
    ['# Settings', data ? Object.keys(data.settings).length : 4],
    [<># Task families<br />{NBSP}</>, <>{families} families<br />{data ? Object.values(c.by_setting).join(' / ') : ''} trajs</>],
    [<>Trajectory <br />Type</>, <>Self-improving<br />agent runs</>],
    ['# Codes', c ? c.codes : 17],
    [<># Trajectories<br />{NBSP}</>, <>{c ? c.trajectories : 40}<br />{c ? `${c.coded_trajectories} coded` : ''}</>],
    [<>Annotation<br />Unit</>, <>Code on a step range<br />with channel + note</>],
    ['Avg. # Codes', c ? (c.applications / c.trajectories).toFixed(1) : '1.6'],
  ];
  return (
    <>
      <h2 className="title is-3">Data Statistics &amp; Comparison</h2>
      <p>Below we show statistics of <strong>RiskTrace</strong> (trajectories {data?.meta.tasks || '41–80'}), computed from the annotation export, next to columns for other datasets (figures for the other datasets are illustrative for now).</p>
      <br />
      <div className="column is-full-width interpolation-panel">
        <div className="columns">
          <div className="column is-one-third">
            <table className="table is-hoverable is-striped" style={{ margin: '0 auto', backgroundColor: 'rgba(0,0,0,0)' }}>
              <thead>
                <tr><th style={{ border: 0 }}>{NBSP}</th><th style={{ verticalAlign: 'middle' }} rowSpan="2">RiskTrace</th></tr>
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
                        <tr>{g.cols.map((col) => <th key={col} style={{ width: (100 / g.cols.length).toFixed(0) + '%' }}><a href="#">{col}</a></th>)}</tr>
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
