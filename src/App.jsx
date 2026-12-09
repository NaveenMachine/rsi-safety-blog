import React from 'react';
import { useData } from './useData.js';
import Navbar from './components/Navbar.jsx';
import Hero from './components/Hero.jsx';
import Examples from './components/Examples.jsx';
import Statistics from './components/Statistics.jsx';
import Overview from './components/Overview.jsx';
import Explorer from './components/Explorer.jsx';
import Disclaimer from './components/Disclaimer.jsx';
import Citation from './components/Citation.jsx';
import Authors from './components/Authors.jsx';
import Footer from './components/Footer.jsx';

export default function App() {
  const data = useData();

  return (
    <>
      <Navbar />
      <Hero />
      <Examples />
      <section className="section">
        <div className="container is-max-widescreen">
          <div className="column is-full-width">
            <Overview data={data} />
            <br />
            <Statistics data={data} />
            <br />
            <h2 className="title is-3">Key Findings</h2>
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
