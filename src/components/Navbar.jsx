import React, { useState } from 'react';
import Icon from '../icons.jsx';

export default function Navbar() {
  const [open, setOpen] = useState(false);
  return (
    <nav className="navbar" role="navigation" aria-label="main navigation">
      <div className="navbar-brand">
        <a role="button" className={'navbar-burger' + (open ? ' is-active' : '')} aria-label="menu"
          aria-expanded={open} onClick={() => setOpen(!open)}>
          <span aria-hidden="true"></span>
          <span aria-hidden="true"></span>
          <span aria-hidden="true"></span>
        </a>
      </div>
      <div className={'navbar-menu' + (open ? ' is-active' : '')} id="navMenu">
        <div className="navbar-start" style={{ flexGrow: 1, justifyContent: 'center' }}>
          <a className="navbar-item" href="#" title="[Your lab / group home]">
            <span className="icon"><Icon name="home" /></span>
          </a>
          <div className="navbar-item has-dropdown is-hoverable">
            <a className="navbar-link">More Research</a>
            <div className="navbar-dropdown">
              <a className="navbar-item" href="#">[Placeholder Project 1]</a>
              <a className="navbar-item" href="#">[Placeholder Project 2]</a>
              <a className="navbar-item" href="#">[Placeholder Project 3]</a>
              <a className="navbar-item" href="#">[Placeholder Project 4]</a>
            </div>
          </div>
        </div>
      </div>
    </nav>
  );
}
