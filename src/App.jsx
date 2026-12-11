import React, { useState, useCallback } from 'react';
import { useData } from './useData.js';
import Navbar from './components/Navbar.jsx';
import Hero from './components/Hero.jsx';
import Examples from './components/Examples.jsx';
import TrajectoryExamples from './components/TrajectoryExamples.jsx';
import DataOverview from './components/DataOverview.jsx';
import Statistics from './components/Statistics.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Overview from './components/Overview.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Explorer from './components/Explorer.jsx';
import Disclaimer from './components/Disclaimer.jsx';
import Citation from './components/Citation.jsx';
import Authors from './components/Authors.jsx';
import Footer from './components/Footer.jsx';

export default function App() {
  const data = useData();
  // Requests to show something in the explorer: from the charts ({risk, tag}) or the example cards ({task}).
  const [explorerRequest, setExplorerRequest] = useState(null);
  const scrollToExplorer = () => document.getElementById('randomBtn')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  const openInExplorer = useCallback((risk, tag) => { setExplorerRequest({ risk, tag, nonce: Date.now() }); scrollToExplorer(); }, []);
  const openTask = useCallback((task) => { setExplorerRequest({ task, nonce: Date.now() }); scrollToExplorer(); }, []);

  return (
    <>
      <Navbar />
      <Hero />
      <Examples data={data} onOpenTask={openTask} />
      <TrajectoryExamples />
      <section className="section">
        <div className="container is-max-widescreen">
          <div className="column is-full-width">
            <Explorer data={data} request={explorerRequest} />
            <br />
            <DataOverview data={data} />
            <br />
            <h2 className="title is-3">Key Findings</h2>
            {/* Data Overview and Data Statistics & Comparison are hidden for now; uncomment to restore.
            <br />
            <Overview data={data} onOpenInExplorer={openInExplorer} />
            <br />
            <Statistics data={data} />
            */}
          </div>
        </div>
        <br />
        <Disclaimer />
        <br />
        <Citation />
      </section>
      <Authors />
      <Footer />
    </>
  );
}
