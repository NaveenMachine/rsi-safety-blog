import React from 'react';
import Icon from '../icons.jsx';

const AUTHORS = [
  ['[Author One]', '*,'], ['[Author Two]', ','], ['[Author Three]', ','], ['[Author Four]', ',', true],
  ['[Author Five]', ','], ['[Author Six]', ','], ['[Author Seven]', '*,'], ['[Author Eight]', '*'],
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
                [Your Project Title]: Annotated Agent Trajectories for Safety Research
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
                <span className="author-block">[Your Institution]</span>
              </div>
              <i style={{ fontSize: '15px' }}>*Corresponding Authors.</i>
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
