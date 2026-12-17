import React, { useEffect, useState } from 'react';

// Section headings listed in the side navigation: every level-2 heading on the page (essay "## " sections,
// Disclaimer, Citation, References), except screen-reader-only ones and any inside the trajectory viewer.
const HEADINGS = 'section h2, #BibTeX h2';

const slug = (text) => text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'section';

function collect() {
  const used = new Set();
  return [...document.querySelectorAll(HEADINGS)]
    .filter((h) => !h.classList.contains('sr-only') && !h.closest('.trajectory-viewer') && h.textContent.trim())
    .map((h) => {
      // Give each heading an id so it can be linked to.
      if (!h.id) {
        let id = slug(h.textContent); let n = 2;
        while (used.has(id) || document.getElementById(id)) id = `${slug(h.textContent)}-${n++}`;
        h.id = id;
      }
      used.add(h.id);
      return { id: h.id, label: h.textContent.trim(), el: h };
    });
}

// Table of contents fixed in the left margin. Hidden until the reader scrolls past the title block, and only
// shown on screens wide enough to have a margin beside the content (see .side-nav in index.css).
export default function SideNav() {
  const [items, setItems] = useState([]);
  const [visible, setVisible] = useState(false);
  const [current, setCurrent] = useState(null);

  useEffect(() => {
    setItems(collect());
    const hero = document.querySelector('.hero');
    const onScroll = () => {
      const heroEnd = hero ? hero.getBoundingClientRect().bottom : 0;
      setVisible(heroEnd < 0);
      // The current section is the last heading that has scrolled above a line near the top of the window.
      const line = window.innerHeight * 0.3;
      const passed = collect().filter((it) => it.el.getBoundingClientRect().top <= line);
      setCurrent(passed.length ? passed[passed.length - 1].id : null);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => { window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll); };
  }, []);

  if (!items.length) return null;
  return (
    <nav className={'side-nav' + (visible ? ' is-visible' : '')} aria-label="Sections" aria-hidden={!visible}>
      <ul>
        {items.map((it) => (
          <li key={it.id}>
            <a href={`#${it.id}`} tabIndex={visible ? 0 : -1} aria-current={current === it.id ? 'location' : undefined}
              onClick={(e) => {
                e.preventDefault();
                document.getElementById(it.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                window.history.replaceState(null, '', `#${it.id}`);
              }}>
              {it.label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
