import React from 'react';
import { asset } from '../useData.js';

const PEOPLE = [['Maya Lindgren', 1], ['Daniel Ferreira', 2], ['Sofia Nakamura', 3]];

export default function Authors() {
  return (
    <section className="section">
      <div className="container is-max-widescreen">
        <h2 className="title">Corresponding Authors</h2>
        <div className="column is-10 is-offset-1">
          <div className="columns has-text-centered">
            {PEOPLE.map(([name, n]) => (
              <div className="column" key={name}>
                <figure className="image is-128x128" style={{ marginLeft: 'auto', marginRight: 'auto' }}>
                  <a href="#"><img className="is-rounded profile" src={asset(`static/images/author-${n}.svg`)} alt={`${name} placeholder photo`} /></a>
                  <a href="#"><figcaption>{name}</figcaption></a>
                </figure>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
