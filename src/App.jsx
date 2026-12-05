import React, { useState, useCallback } from 'react';
import { useData } from './useData.js';
import Navbar from './components/Navbar.jsx';
import Hero from './components/Hero.jsx';
import Teaser from './components/Teaser.jsx';
import Abstract from './components/Abstract.jsx';
import Introduction from './components/Introduction.jsx';
import Statistics from './components/Statistics.jsx';
import Overview from './components/Overview.jsx';
import Explorer from './components/Explorer.jsx';
import RelatedWork from './components/RelatedWork.jsx';
import Disclaimer from './components/Disclaimer.jsx';
import Citation from './components/Citation.jsx';
import Authors from './components/Authors.jsx';
import Footer from './components/Footer.jsx';

export default function App() {
  const data = useData();
  // A request from the overview charts to open matching trajectories in the explorer.
  const [explorerRequest, setExplorerRequest] = useState(null);
  const openInExplorer = useCallback((risk, tag) => {
    setExplorerRequest({ risk, tag, nonce: Date.now() });
    document.getElementById('randomBtn')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, []);

  return (
    <>
      <Navbar />
      <Hero />
      <Teaser />
      <Abstract />
      <section className="section">
        <div className="container is-max-widescreen">
          <div className="column is-full-width">
            <Introduction />
            <br />
            <Statistics data={data} />
            <br />
            <Overview data={data} onOpenInExplorer={openInExplorer} />
            <br />
            <Explorer data={data} request={explorerRequest} />
          </div>
        </div>
        <br />
        <RelatedWork />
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
