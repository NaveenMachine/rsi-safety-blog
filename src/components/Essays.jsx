import React, { useLayoutEffect, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { asset } from '../useData.js';
// Vite's ?raw import bundles the file's text at build time; edits to the .md file reload the page in dev.
import essays from '../../content/essays.md?raw';
import referencesText from '../../content/references.md?raw';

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

// Reference list from content/references.md, keyed by number. Each entry is a "N. title [link]" line,
// optionally followed by indented lines (authors, year, venue) that are shown on a second line.
const references = {};
stripComments(referencesText).split('\n').forEach((line) => {
  const start = line.match(/^(\d+)\.\s+(.*)$/);
  if (start) { references[start[1]] = { title: start[2].trim(), detail: '' }; return; }
  const last = Object.values(references).pop();
  if (last && /^\s+\S/.test(line)) last.detail = `${last.detail} ${line.trim()}`.trim();
});

function stripComments(md) {
  return md.replace(/<!--[\s\S]*?-->/g, '').trim();
}

const inline = { p: ({ children }) => <>{children}</>, a: ({ node, ...props }) => <a target="_blank" rel="noreferrer" {...props} /> };

// In-text citation: the reference number, with the full reference shown on hover or keyboard focus.
function Citation({ href, children, label, note, ...props }) {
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
      {open && (
        <span className="cite-tip" role="tooltip" ref={tip} style={{ '--shift': `${shift}px` }}>
          <span className="cite-tip-label">{label}</span>
          <ReferenceEntry entry={note} />
        </span>
      )}
    </span>
  );
}

// Title line, then authors, year and venue on a second line.
function ReferenceEntry({ entry }) {
  return (
    <>
      <span className="reference-title"><Markdown remarkPlugins={[remarkGfm]} components={inline}>{entry.title}</Markdown></span>
      {entry.detail && <span className="reference-detail"><Markdown remarkPlugins={[remarkGfm]} components={inline}>{entry.detail}</Markdown></span>}
    </>
  );
}

const external = (href) => (/^https?:/.test(href || '') ? { target: '_blank', rel: 'noreferrer' } : {});
const textOf = (node) => (node?.children ?? []).map((c) => (c.type === 'text' ? c.value : textOf(c))).join('');

const components = {
  // Top-level "# " headings get the same look as the page's other section titles.
  h1: ({ node, ...props }) => <h2 className="title is-3" {...props} />,
  // A link whose text is a reference number, like [3](https://...), is a citation of that reference.
  a: ({ node, href, children, ...props }) => {
    const n = textOf(node).trim();
    if (/^\d+$/.test(n) && references[n]) {
      return <Citation href={href} label={`Reference ${n}`} note={references[n]} {...external(href)} {...props}>{children}</Citation>;
    }
    return <a href={href} {...external(href)} {...props}>{children}</a>;
  },
  // Markdown images with a "title" get a caption below; images inside raw HTML keep their attributes (e.g. width).
  img: ({ node, src, alt, title, ...props }) => (title ? (
    <span className="essay-figure">
      <img src={imageUrl(src)} alt={alt || ''} loading="lazy" {...props} />
      <span className="essay-caption">{title}</span>
    </span>
  ) : <img src={imageUrl(src)} alt={alt || ''} loading="lazy" {...props} />),
};

const text = stripComments(essays);

export default function Essays() {
  if (!text) return null;
  return (
    <section className="section essays">
      <div className="container is-max-widescreen">
        <div className="content">
          {/* rehype-raw renders HTML written in the Markdown, such as <table> and <figure>. */}
          <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeRaw]} components={components}>{text}</Markdown>
        </div>
      </div>
    </section>
  );
}

// References section at the bottom of the page, from content/references.md.
export function EssayReferences() {
  const entries = Object.entries(references);
  if (!entries.length) return null;
  return (
    <section className="section essays essay-references" aria-labelledby="references-title">
      <div className="container is-max-widescreen">
        <h2 className="title is-3" id="references-title">References</h2>
        <ol className="references-list">
          {entries.map(([n, entry]) => (
            <li key={n} id={`ref-${n}`} value={n}>
              <ReferenceEntry entry={entry} />
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
