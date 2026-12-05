import React from 'react';
import Icon from '../icons.jsx';

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container">
        <div className="content has-text-centered">
          <a className="icon-link" href="#" aria-label="GitHub repository"><Icon name="github" /></a>
        </div>
        <div className="columns is-centered">
          <div className="column is-8">
            <div className="content">
              <p>
                This website is licensed under a <a rel="license" href="http://creativecommons.org/licenses/by-sa/4.0/">Creative
                  Commons Attribution-ShareAlike 4.0 International License</a>.
              </p>
              <p>
                This means you are free to borrow the <a href="#">source code</a> of this website (the website is hosted on
                the gh-pages branch of the repository), we just ask that you link back to this page in the footer.
                The design of this website is based on the <a href="https://osu-nlp-group.github.io/Mind2Web/" target="_blank" rel="noreferrer">Mind2Web</a>{' '}
                project page, which in turn is based on <a href="https://nerfies.github.io/" target="_blank" rel="noreferrer">NERFies</a>,{' '}
                <a href="https://ds1000-code-gen.github.io/" target="_blank" rel="noreferrer">DS-1000</a> and{' '}
                <a href="https://webshop-pnlp.github.io/" target="_blank" rel="noreferrer">WebShop</a>.
              </p>
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
}
