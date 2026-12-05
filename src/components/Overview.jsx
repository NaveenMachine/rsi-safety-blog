import React, { useEffect, useMemo, useRef, useState } from 'react';
import { squarify, fitText, packCircles } from '../charts/layout.js';
import { trajHasRisk } from '../useData.js';

const CAT_COLORS = ['#4e79a7', '#9c755f', '#e15759', '#76b7b2', '#59a14f', '#ff9da7', '#edc948'];
const SEV_COLORS = { low: '#bab0ac', medium: '#f28e2b', high: '#e15759' };
const SEVS = ['low', 'medium', 'high'];
const PAD = 4, HEAD = 22;

// Re-measure a container on resize.
function useWidth(ref, fallback) {
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const measure = () => ref.current && setW(ref.current.clientWidth || fallback);
    measure();
    let tm;
    const onResize = () => { clearTimeout(tm); tm = setTimeout(measure, 150); };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [ref, fallback]);
  return w;
}

function allAnnotations(data, filter) {
  const out = [];
  data.trajectories.forEach((t) => {
    if (filter && !filter(t)) return;
    t.steps.forEach((s) => s.risks.forEach((r) => out.push({ t, s, r })));
  });
  return out;
}

// (a) risk category → type treemap, Plotly-like margins (l/r/b 20, t 40 + 30px pathbar).
function Treemap({ data, catColor, state, setState }) {
  const ref = useRef(null);
  const hostW = useWidth(ref, 600);
  const W = hostW - 40, H = 600 - 90;
  const { catList, total } = useMemo(() => {
    const ann = allAnnotations(data);
    const countByType = {};
    ann.forEach((a) => { countByType[a.r.type] = (countByType[a.r.type] || 0) + 1; });
    const cats = {};
    data.risk_types.forEach((rt) => {
      cats[rt.category] = cats[rt.category] || { name: rt.category, types: [], value: 0 };
      const v = countByType[rt.id] || 0;
      cats[rt.category].types.push({ rt, value: v });
      cats[rt.category].value += v;
    });
    let list = Object.values(cats).filter((c) => c.value > 0);
    if (state.zoomCat) list = list.filter((c) => c.name === state.zoomCat);
    return { catList: list, total: ann.length || 1 };
  }, [data, state.zoomCat]);
  const catRects = squarify(catList, PAD, PAD, W - 2 * PAD, H - 2 * PAD);

  return (
    <div id="domain_website_treemap" ref={ref}>
      <div className="chart-pathbar">
        <span onClick={() => setState({ ...state, zoomCat: null, risk: null })}>All</span>
        {state.zoomCat && (<>{' › '}<span onClick={() => setState({ ...state, risk: null })}>{state.zoomCat}</span></>)}
      </div>
      <svg className="treemap" viewBox={`0 0 ${W} ${H}`} width={W} height={H}>
        {catList.map((c, i) => {
          const r = catRects[i], col = catColor[c.name];
          const head = fitText(c.name, r.w - PAD - 10, 7.8);
          const inner = { x: r.x + PAD, y: r.y + HEAD, w: r.w - 3 * PAD, h: r.h - HEAD - 2 * PAD };
          const types = c.types.filter((t) => t.value > 0);
          const tRects = inner.w >= 10 && inner.h >= 10 ? squarify(types, inner.x, inner.y, inner.w, inner.h) : [];
          return (
            <React.Fragment key={c.name}>
              <g className="cell cat" onClick={() => setState({ ...state, zoomCat: c.name, risk: null })}>
                <rect x={r.x} y={r.y} width={Math.max(r.w - PAD, 0)} height={Math.max(r.h - PAD, 0)} fill={col} opacity={0.85} />
                {head && <text x={r.x + 6} y={r.y + 16} className="parent">{head}</text>}
              </g>
              {tRects.map((tr, j) => {
                const t = types[j];
                const pct = Math.round(t.value / total * 100) + '%';
                const label = fitText(t.rt.label, tr.w - PAD - 10, 6.8);
                return (
                  <g key={t.rt.id} className={'cell type' + (state.risk === t.rt.id ? ' is-selected' : '')}
                    onClick={(e) => { e.stopPropagation(); setState({ ...state, risk: state.risk === t.rt.id ? null : t.rt.id, zoomCat: c.name }); }}>
                    <rect x={tr.x} y={tr.y} width={Math.max(tr.w - PAD, 0)} height={Math.max(tr.h - PAD, 0)} fill={col} rx={2} />
                    {tr.w > 44 && tr.h > 34 && label ? (
                      <><text x={tr.x + 6} y={tr.y + 16}>{pct}</text><text x={tr.x + 6} y={tr.y + 32}>{label}</text></>
                    ) : tr.w > 28 && tr.h > 16 ? (
                      <text x={tr.x + 4} y={tr.y + 13} style={{ fontSize: '10px' }}>{pct}</text>
                    ) : null}
                    <title>{`${t.rt.label}: ${t.value} annotations (${pct})`}</title>
                  </g>
                );
              })}
            </React.Fragment>
          );
        })}
      </svg>
    </div>
  );
}

// (b) tag bubbles for trajectories with the selected risk.
function Bubbles({ data, state, setState }) {
  const hostRef = useRef(null);
  const [tip, setTip] = useState(null);
  const W = 300, H = 400;
  const nodes = useMemo(() => {
    const counts = {};
    data.trajectories.forEach((t) => {
      if (state.risk && !trajHasRisk(t, state.risk)) return;
      t.tags.forEach((tag) => { counts[tag] = (counts[tag] || 0) + 1; });
    });
    const tags = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || a.localeCompare(b));
    const max = counts[tags[0]] || 1;
    return packCircles(tags.map((tag, i) => ({
      tag, n: counts[tag], r: 14 + 26 * Math.sqrt(counts[tag] / max), color: CAT_COLORS[i % CAT_COLORS.length],
    })), W, H);
  }, [data, state.risk]);

  const move = (e) => {
    const b = hostRef.current.getBoundingClientRect();
    setTip((t) => t && { ...t, x: e.clientX - b.left + 12, y: e.clientY - b.top - 10 });
  };
  return (
    <div className="column" id="domain_tag_bubble" ref={hostRef}>
      <svg className="bubbles" viewBox={`0 0 ${W} ${H}`} width="100%" onClick={() => setState({ ...state, tag: null })}>
        {nodes.map((nd) => (
          <React.Fragment key={nd.tag}>
            <circle className={'node' + (state.tag === nd.tag ? ' selected_node' : '')} cx={nd.x} cy={nd.y} r={nd.r} fill={nd.color}
              style={tip && tip.tag === nd.tag ? { opacity: 1 } : undefined}
              onMouseOver={() => setTip({ tag: nd.tag, n: nd.n, x: 0, y: 0 })} onMouseMove={move} onMouseLeave={() => setTip(null)}
              onClick={(e) => { e.stopPropagation(); setState({ ...state, tag: state.tag === nd.tag ? null : nd.tag }); }} />
            {nd.r > 18 && <text className="node_text" x={nd.x} y={nd.y}>{nd.tag}</text>}
          </React.Fragment>
        ))}
      </svg>
      <div className="chart-tooltip" style={{ opacity: tip ? 1 : 0, left: tip ? tip.x : 0, top: tip ? tip.y : 0 }}>
        {tip ? `${tip.tag}: ${tip.n} trajectories` : ''}
      </div>
    </div>
  );
}

// (c) stacked severity bars per risk type, filtered by the selected tag.
function SeverityBars({ data, state, setState, onOpenInExplorer }) {
  const ref = useRef(null);
  const W = useWidth(ref, 900), H = 450;
  const rows = useMemo(() => {
    const ids = new Set(data.trajectories.filter((t) => !state.tag || t.tags.includes(state.tag)).map((t) => t.id));
    const ann = allAnnotations(data, (t) => ids.has(t.id));
    return data.risk_types.map((rt) => {
      const c = { low: 0, medium: 0, high: 0 };
      ann.forEach((a) => { if (a.r.type === rt.id) c[a.r.severity]++; });
      return { rt, c, total: c.low + c.medium + c.high };
    });
  }, [data, state.tag]);
  const maxTotal = Math.max(1, ...rows.map((r) => r.total));
  const left = 170, right = 30, top = 20, bottom = 40;
  const plotW = W - left - right, plotH = H - top - bottom, rowH = plotH / rows.length;
  const ticks = Array.from({ length: maxTotal + 1 }, (_, i) => i);
  return (
    <div id="task_treemap" ref={ref}>
      <svg className="barchart" viewBox={`0 0 ${W} ${H}`} width={W} height={H}>
        {ticks.map((i) => {
          const x = left + i / maxTotal * plotW;
          return (<g key={i}><line x1={x} x2={x} y1={top} y2={top + plotH} stroke="#e8e8e8" /><text x={x} y={top + plotH + 18} textAnchor="middle">{i}</text></g>);
        })}
        <text x={left + plotW / 2} y={H - 4} textAnchor="middle"># annotations{state.tag ? ` (tag: ${state.tag})` : ''}</text>
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH * 0.2, h = rowH * 0.6;
          let x0 = left;
          const selected = state.risk === r.rt.id;
          return (
            <g key={r.rt.id} className={'bar' + (state.risk && !selected ? ' is-dimmed' : '')}
              onClick={() => { setState({ ...state, risk: r.rt.id, zoomCat: r.rt.category }); onOpenInExplorer(r.rt.id, state.tag); }}>
              <text x={left - 10} y={y + h / 2 + 4} textAnchor="end" style={selected ? { fontWeight: 700, fill: '#363636' } : undefined}>{r.rt.label}</text>
              <circle cx={left - 150} cy={y + h / 2} r={5} fill={r.rt.color} />
              {SEVS.map((sev) => {
                const w = r.c[sev] / maxTotal * plotW;
                if (!w) return null;
                const x = x0; x0 += w;
                return (<rect key={sev} className="seg" x={x} y={y} width={w} height={h} fill={SEV_COLORS[sev]}><title>{`${r.rt.label} · ${sev}: ${r.c[sev]}`}</title></rect>);
              })}
              {r.total > 0 && <text x={x0 + 6} y={y + h / 2 + 4}>{r.total}</text>}
            </g>
          );
        })}
      </svg>
      <div className="chart-legend">
        {SEVS.map((s) => <span key={s} style={{ '--c': SEV_COLORS[s] }}>{s}</span>)}
      </div>
    </div>
  );
}

export default function Overview({ data, onOpenInExplorer }) {
  const [state, setState] = useState({ risk: null, tag: null, zoomCat: null });
  const catColor = useMemo(() => {
    const m = {}; let ci = 0;
    (data?.risk_types || []).forEach((rt) => { if (!(rt.category in m)) m[rt.category] = CAT_COLORS[ci++ % CAT_COLORS.length]; });
    return m;
  }, [data]);

  return (
    <>
      <h2 className="title is-3">Data Overview</h2>
      <div className="content">
        <p>Below we show an overview of the risk annotations in our dataset. You can interact with the visualization to explore the data.</p>
        <ul>
          <li>Figure (a) shows the distribution of <strong>risk categories</strong> and <strong>risk types</strong> across all annotations; click a category to zoom in and a type to select it.</li>
          <li>Figure (b) shows the distribution of task <strong>tags</strong><sup>1</sup> for trajectories with the selected risk type. You can click to select a tag, or click outside to deselect.</li>
          <li>Figure (c) shows the <strong>severity</strong> of annotations per risk type, filtered by the selected tag. Select in Figure (a) and (b) to filter; click a bar to open matching trajectories in the explorer below.</li>
        </ul>
      </div>
      <br />
      <div className="column is-full-wdith interpolation-panel">
        {data && (
          <>
            <div className="columns is-variable is-3 is-align-items-center is-flex">
              <div className="column is-three-fifths">
                <Treemap data={data} catColor={catColor} state={state} setState={setState} />
                <p className="has-text-centered">(a) Risk Categories &amp; Types</p>
              </div>
              <div className="column has-text-centered">
                <Bubbles data={data} state={state} setState={setState} />
                <p className="column has-text-centered">(b) Tags<sup>1</sup></p>
              </div>
            </div>
            <div className="column has-text-centered" id="selection_display" style={{ padding: 0 }}>
              <table style={{ width: '800px', maxWidth: '100%', marginLeft: 'auto', marginRight: 'auto' }}>
                <tbody><tr>
                  <td><b>Selected Risk Type:</b> <span id="selected_domain">{state.risk ? data.riskById[state.risk].label : (state.zoomCat || 'All')}</span></td>
                  <td><b>Selected tag:</b> <span id="selected_tag">{state.tag || 'All'}</span></td>
                </tr></tbody>
              </table>
            </div>
            <div className="columns is-variable is-3">
              <div className="column">
                <SeverityBars data={data} state={state} setState={setState} onOpenInExplorer={onOpenInExplorer} />
                <p className="has-text-centered">(c) Annotation severity by risk type<sup>1, 2</sup></p>
              </div>
            </div>
          </>
        )}
        <div className="column" style={{ paddingLeft: '30px' }}>
          <ol>
            <li><em>[Placeholder] Tags are assigned by annotators from a fixed vocabulary describing the task. See the <a href="#">guidelines</a> for details.</em></li>
            <li><em>Counts are computed live from <code>data/sample.json</code>; an annotation is one flagged span in one step.</em></li>
          </ol>
        </div>
      </div>
    </>
  );
}
