import React from 'react';
import { useData } from './useData.js';
import Navbar from './components/Navbar.jsx'; // eslint-disable-line no-unused-vars -- navbar hidden for now
import Hero from './components/Hero.jsx';
import DataExploration from './components/DataExploration.jsx';
import Essays, { EssayReferences } from './components/Essays.jsx';
import DataOverview from './components/DataOverview.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Statistics from './components/Statistics.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Overview from './components/Overview.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Disclaimer from './components/Disclaimer.jsx';
import Citation from './components/Citation.jsx';
import Authors from './components/Authors.jsx'; // eslint-disable-line no-unused-vars -- section hidden for now
import Footer from './components/Footer.jsx';

export default function App() {
  const data = useData();

  return (
    <>
      {/* Top navbar (home icon + More Research) hidden for now; uncomment to restore.
      <Navbar />
      */}
      <Hero />
      <Essays />
      <DataExploration data={data} />
      <section className="section">
        <div className="container is-max-widescreen">
          <div className="column is-full-width">
            {/* Data Overview and Key Findings are hidden for now; uncomment to restore.
            <DataOverview data={data} />
            <br />
            <h2 className="title is-3">Key Findings</h2>
            */}
            {/* Data Overview (treemap version) and Data Statistics & Comparison are hidden for now; uncomment to restore.
            <br />
            <Overview data={data} onOpenInExplorer={() => {}} />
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
      {/* Corresponding Author section hidden for now; uncomment to restore.
      <Authors />
      */}
      <EssayReferences />
      <Footer />
    </>
  );
}
