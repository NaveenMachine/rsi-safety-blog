import React from 'react';
import Icon from '../icons.jsx'; // eslint-disable-line no-unused-vars -- link buttons hidden for now

// [name, text after the name, line break after, homepage (or LinkedIn when there is no homepage)]
const AUTHORS = [
  ['Yash Kumar Lal', '*,', false, 'https://ykl7.github.io/'],
  ['Jaylen Jones', ',', false, 'https://jjones62202.github.io/'],
  ['Naveen Kamath', ',', false, 'https://kamaths.info/'],
  ['Tianhong Lou', ',', false, 'https://www.linkedin.com/in/tianhong-lou-22949532a/'],
  ['Harsh Kohli', ',', true, 'https://harshkohli.github.io/'],
  ['M Saiful Bari', ',', false, 'https://sbmaruf.github.io/'],
  ['Weitong Ruan', ',', false, 'https://www.linkedin.com/in/weitong-ruan-42a45b106/'],
  ['Rajiv Dhawan', ',', false, 'https://www.linkedin.com/in/rdhawan255/'],
  ['Rahul Gupta', ',', false, 'https://guptarah.github.io/'],
  ['Huan Sun', '', false, 'https://people.engineering.osu.edu/people/sun.397'],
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
                Tracing Emergent Risks in Evolving Agents
              </h1>
              <div className="is-size-5 publication-authors">
                {AUTHORS.map(([name, suffix, br, url]) => (
                  <React.Fragment key={name}>
                    <span className="author-block">
                      {url ? <a href={url} target="_blank" rel="noreferrer">{name}</a> : name}{suffix}
                    </span>{' '}
                    {br && <br />}
                  </React.Fragment>
                ))}
              </div>
              <div className="is-size-5 publication-authors">
                <span className="author-block">The Ohio State University,</span>{' '}
                <span className="author-block">Amazon</span>
              </div>
              <i style={{ fontSize: '15px' }}>*Corresponding Author.</i>
              {/* Link buttons (arXiv, Code, data) hidden for now; uncomment to restore.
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
              */}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
