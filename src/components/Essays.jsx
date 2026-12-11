import React from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
// Vite's ?raw import bundles the file's text at build time; edits to the .md file reload the page in dev.
import essays from '../../content/essays.md?raw';

// Top-level "# " headings get the same look as the page's other section titles.
const components = {
  h1: ({ node, ...props }) => <h2 className="title is-3" {...props} />,
  a: ({ node, href, ...props }) => (
    <a href={href} {...(/^https?:/.test(href || '') ? { target: '_blank', rel: 'noreferrer' } : {})} {...props} />
  ),
};

export default function Essays() {
  // HTML comments (like the instructions at the top of the file) are left out of the page.
  const text = essays.replace(/<!--[\s\S]*?-->/g, '').trim();
  if (!text) return null;
  return (
    <section className="section essays">
      <div className="container is-max-widescreen">
        <div className="column is-10 is-offset-1 content has-text-justified">
          <Markdown remarkPlugins={[remarkGfm]} components={components}>{text}</Markdown>
        </div>
      </div>
    </section>
  );
}
