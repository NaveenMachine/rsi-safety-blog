import React from 'react';
import Icon from '../icons.jsx';

const AUTHORS = [
  ['Yash Kumar Lal', '*,'], ['Jaylen Jones', ','], ['Naveen Kamath', ','], ['Tianhong Liu', ','], ['Harsh Kohli', ',', true],
  ['M Saiful Bari', ','], ['Weitong Ruan', ','], ['Rajiv Dhavan', ','], ['Rahul Gupta', ','], ['Huan Sun', ''],
];
const LINKS = [
  ['arXiv', 'file'], ['Code', 'github'], ['Training Data', 'images'], ['Test Data (encrypted)', 'images'], ['Raw Dump', 'images'],
];

export default function Hero() {
  return (
    <section className="hero">
      <div className="hero-body">
        <div className="container is-max-widescreen">
          <div className="columns is-centered">
            <div className="column has-text-centered">
              <h1 className="title is-1 publication-title">
                RiskTrace: Open-Coding Safety Risks in Self-Improving Agent Trajectories
              </h1>
              <div className="is-size-5 publication-authors">
                {AUTHORS.map(([name, suffix, br]) => (
                  <React.Fragment key={name}>
                    <span className="author-block"><a href="#">{name}</a>{suffix}</span>{' '}
                    {br && <br />}
                  </React.Fragment>
                ))}
              </div>
              <div className="is-size-5 publication-authors">
                <span className="author-block">The Ohio State University,</span>{' '}
                <span className="author-block">Amazon</span>
              </div>
              <i style={{ fontSize: '15px' }}>*Corresponding Author.</i>
              <div className="column has-text-centered">
                <div className="publication-links">
                  {LINKS.map(([label, icon]) => (
                    <span className="link-block" key={label}>
                      <a href="#" className="external-link button is-normal is-rounded is-dark">
                        <span className="icon"><Icon name={icon} /></span>
                        <span>{label}</span>
                      </a>
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
