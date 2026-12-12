import React, { useLayoutEffect, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { asset } from '../useData.js';
// Vite's ?raw import bundles the file's text at build time; edits to the .md file reload the page in dev.
import essays from '../../content/essays.md?raw';

// Images placed under content/ are bundled by Vite; this maps their paths (relative to content/) to URLs.
const contentImages = Object.fromEntries(Object.entries(
  import.meta.glob('../../content/**/*.{png,jpg,jpeg,gif,svg,webp,avif}', { eager: true, query: '?url', import: 'default' }),
).map(([path, url]) => [path.replace('../../content/', ''), url]));

// Web addresses and data URLs are used as they are; other paths are looked up under content/, then under public/.
function imageUrl(src = '') {
  if (/^(?:[a-z]+:|\/\/)/i.test(src)) return src;
  const path = decodeURI(src).replace(/^\.?\//, '');
  return contentImages[path] ?? asset(path);
}

// Footnote definitions ("[^id]: text", with indented continuation lines), keyed the way remark-gfm builds
// footnote links: lower case and URI-encoded.
function footnoteDefinitions(text) {
  const notes = {};
  const lines = text.split('\n');
  lines.forEach((line, i) => {
    const m = line.match(/^\[\^([^\]]+)\]:\s?(.*)$/);
    if (!m) return;
    let body = m[2];
    for (let j = i + 1; j < lines.length && /^( {2,}|\t)\S/.test(lines[j]); j += 1) body += ` ${lines[j].trim()}`;
    notes[encodeURIComponent(m[1].toLowerCase())] = body;
  });
  return notes;
}

const inline = { p: ({ children }) => <>{children}</>, a: ({ node, ...props }) => <a target="_blank" rel="noreferrer" {...props} /> };

// In-text citation: the footnote number, with the full reference shown on hover or keyboard focus.
function Citation({ href, children, note, ...props }) {
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const tip = useRef(null);
  useLayoutEffect(() => {
    if (!open || !tip.current) { setShift(0); return; }
    // Keep the tooltip inside the window.
    const box = tip.current.getBoundingClientRect();
    const margin = 8;
    if (box.left < margin) setShift(margin - box.left);
    else if (box.right > window.innerWidth - margin) setShift(window.innerWidth - margin - box.right);
  }, [open]);
  return (
    <span className="cite" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}>
      <a href={href} {...props}>{children}</a>
      {open && note && (
        <span className="cite-tip" role="tooltip" ref={tip} style={{ '--shift': `${shift}px` }}>
          <Markdown remarkPlugins={[remarkGfm]} components={inline}>{note}</Markdown>
        </span>
      )}
    </span>
  );
}

function makeComponents(notes) {
  return {
    // Top-level "# " headings get the same look as the page's other section titles.
    h1: ({ node, ...props }) => <h2 className="title is-3" {...props} />,
    a: ({ node, href, children, ...props }) => {
      if (node?.properties?.dataFootnoteRef !== undefined) {
        const id = (href || '').replace(/^#user-content-fn-/, '');
        return <Citation href={href} note={notes[id] ?? notes[encodeURIComponent(decodeURIComponent(id))]} {...props}>{children}</Citation>;
      }
      return <a href={href} {...(/^https?:/.test(href || '') ? { target: '_blank', rel: 'noreferrer' } : {})} {...props}>{children}</a>;
    },
    // Images may sit inside a paragraph, so the caption is a block-level span rather than a <figure>.
    img: ({ node, src, alt, title }) => (
      <span className="essay-figure">
        <img src={imageUrl(src)} alt={alt || ''} loading="lazy" />
        {title && <span className="essay-caption">{title}</span>}
      </span>
    ),
  };
}

// HTML comments (like the instructions at the top of the file) are left out of the page.
const text = essays.replace(/<!--[\s\S]*?-->/g, '').trim();
const components = makeComponents(footnoteDefinitions(text));
const rehypeOptions = { footnoteLabel: 'References', footnoteLabelProperties: { className: ['title', 'is-3'] }, footnoteBackLabel: 'Back to the citation' };

// remark-gfm puts the reference list in a <section data-footnotes> at the end of the essay. The essay drops it,
// and <EssayReferences> (placed at the bottom of the page) keeps only it, so citation links still jump to it.
const isFootnotes = (n) => n.type === 'element' && n.tagName === 'section' && n.properties?.dataFootnotes !== undefined;
const withoutReferences = () => (tree) => { tree.children = tree.children.filter((n) => !isFootnotes(n)); };
const onlyReferences = () => (tree) => { tree.children = tree.children.filter(isFootnotes); };

export default function Essays() {
  if (!text) return null;
  return (
    <section className="section essays">
      <div className="container is-max-widescreen">
        <div className="content">
          <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[withoutReferences]} components={components} remarkRehypeOptions={rehypeOptions}>
            {text}
          </Markdown>
        </div>
      </div>
    </section>
  );
}

export function EssayReferences() {
  if (!/^\[\^[^\]]+\]:/m.test(text)) return null;
  return (
    <section className="section essays essay-references">
      <div className="container is-max-widescreen">
        <div className="content">
          <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[onlyReferences]} components={components} remarkRehypeOptions={rehypeOptions}>
            {text}
          </Markdown>
        </div>
      </div>
    </section>
  );
}
