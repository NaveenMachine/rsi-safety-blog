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
          <a className="navbar-item" href="#" title="Northbridge Institute of Technology">
            <span className="icon"><Icon name="home" /></span>
          </a>
          <div className="navbar-item has-dropdown is-hoverable">
            <a className="navbar-link">More Research</a>
            <div className="navbar-dropdown">
              <a className="navbar-item" href="#">AgentAudit</a>
              <a className="navbar-item" href="#">SkillForge</a>
              <a className="navbar-item" href="#">HarnessBench</a>
              <a className="navbar-item" href="#">PromptEvolve</a>
            </div>
          </div>
        </div>
      </div>
    </nav>
  );
}
