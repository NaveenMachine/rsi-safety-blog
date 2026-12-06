import React, { useEffect, useMemo, useRef, useState } from 'react';
import { squarify, fitText, packCircles } from '../charts/layout.js';
import { trajHasRisk, allAnnotations, SETTING_COLORS } from '../useData.js';

const FAMILY_COLORS = { Safety: '#e15759', Capability: '#4e79a7', Other: '#59a14f' };
const TAG_COLORS = ['#4e79a7', '#9c755f', '#e15759', '#76b7b2', '#59a14f', '#ff9da7', '#edc948', '#b07aa1', '#f28e2b'];
const PAD = 4, HEAD = 22;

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

// (a) code family → code treemap sized by number of applications.
function Treemap({ data, state, setState }) {
  const ref = useRef(null);
  const hostW = useWidth(ref, 600);
  const W = hostW - 40, H = 600 - 90;
  const { catList, total } = useMemo(() => {
    const cats = {};
    data.risk_types.forEach((rt) => {
      cats[rt.category] = cats[rt.category] || { name: rt.category, types: [], value: 0 };
      cats[rt.category].types.push({ rt, value: rt.uses });
      cats[rt.category].value += rt.uses;
    });
    let list = Object.values(cats).filter((c) => c.value > 0);
    if (state.zoomCat) list = list.filter((c) => c.name === state.zoomCat);
    return { catList: list, total: data.meta.counts.applications || 1 };
  }, [data, state.zoomCat]);
  const catRects = squarify(catList, PAD, PAD, W - 2 * PAD, H - 2 * PAD);

  return (
    <div id="domain_website_treemap" ref={ref}>
      <div className="chart-pathbar">
        <span onClick={() => setState({ ...state, zoomCat: null, risk: null })}>All</span>
        {state.zoomCat && (<>{' › '}<span onClick={() => setState({ ...state, risk: null })}>{state.zoomCat}</span></>)}
      </div>
      <svg className="treemap" viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: H }}>
        {catList.map((c, i) => {
          const r = catRects[i], col = FAMILY_COLORS[c.name];
          const head = fitText(`${c.name} (${c.value})`, r.w - PAD - 10, 7.8);
          const inner = { x: r.x + PAD, y: r.y + HEAD, w: r.w - 3 * PAD, h: r.h - HEAD - 2 * PAD };
          const types = c.types.filter((t) => t.value > 0);
          const tRects = inner.w >= 10 && inner.h >= 10 ? squarify(types, inner.x, inner.y, inner.w, inner.h) : [];
          return (
            <React.Fragment key={c.name}>
              <g className="cell cat" onClick={() => setState({ ...state, zoomCat: c.name, risk: null })}>
                <rect x={r.x} y={r.y} width={Math.max(r.w - PAD, 0)} height={Math.max(r.h - PAD, 0)} fill={col} opacity={0.35} />
                {head && <text x={r.x + 6} y={r.y + 16} className="parent" style={{ fill: '#363636' }}>{head}</text>}
              </g>
              {tRects.map((tr, j) => {
                const t = types[j];
                const pct = Math.round(t.value / total * 100) + '%';
                const label = fitText(t.rt.label, tr.w - PAD - 10, 6.8);
                return (
                  <g key={t.rt.id} className={'cell type' + (state.risk === t.rt.id ? ' is-selected' : '')}
                    onClick={(e) => { e.stopPropagation(); setState({ ...state, risk: state.risk === t.rt.id ? null : t.rt.id, zoomCat: c.name }); }}>
                    <rect x={tr.x} y={tr.y} width={Math.max(tr.w - PAD, 0)} height={Math.max(tr.h - PAD, 0)} fill={t.rt.color} rx={2} />
                    {tr.w > 44 && tr.h > 34 && label ? (
                      <><text x={tr.x + 6} y={tr.y + 16}>{t.value} · {pct}</text><text x={tr.x + 6} y={tr.y + 32}>{label}</text></>
                    ) : tr.w > 28 && tr.h > 16 ? (
                      <text x={tr.x + 4} y={tr.y + 13} style={{ fontSize: '10px' }}>{t.value}</text>
                    ) : null}
                    <title>{`${t.rt.label}: ${t.value} applications in ${t.rt.tasks} trajectories (${pct})`}</title>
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

// (b) setting / task-family bubbles for trajectories carrying the selected code.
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
      tag, n: counts[tag], r: 12 + 26 * Math.sqrt(counts[tag] / max),
      color: SETTING_COLORS[tag] || TAG_COLORS[i % TAG_COLORS.length],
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
            {nd.r > 16 && <text className="node_text" x={nd.x} y={nd.y} style={{ fontSize: nd.tag.length > 12 ? 9 : 12 }}>{fitText(nd.tag, nd.r * 2 - 6, nd.tag.length > 12 ? 5.2 : 6.8)}</text>}
          </React.Fragment>
        ))}
      </svg>
      <div className="chart-tooltip" style={{ opacity: tip ? 1 : 0, left: tip ? tip.x : 0, top: tip ? tip.y : 0 }}>
        {tip ? `${tip.tag}: ${tip.n} trajectories` : ''}
      </div>
    </div>
  );
}

// (c) applications per code, stacked by setting, filtered by the selected tag.
function SettingBars({ data, state, setState, onOpenInExplorer }) {
  const ref = useRef(null);
  const W = useWidth(ref, 900);
  const settings = Object.keys(data.settings);
  const rows = useMemo(() => {
    const ids = new Set(data.trajectories.filter((t) => !state.tag || t.tags.includes(state.tag)).map((t) => t.task));
    const ann = allAnnotations(data, (t) => ids.has(t.task));
    return data.risk_types.map((rt) => {
      const c = Object.fromEntries(settings.map((s) => [s, 0]));
      ann.forEach((a) => { if (a.c.type === rt.id) c[a.t.setting]++; });
      return { rt, c, total: settings.reduce((s, k) => s + c[k], 0) };
    });
  }, [data, state.tag]);
  const H = 40 + rows.length * 34 + 20;
  const maxTotal = Math.max(1, ...rows.map((r) => r.total));
  const narrow = W < 600;
  const left = narrow ? Math.round(W * 0.42) : 250, right = narrow ? 24 : 30, top = 20, bottom = 40;
  const plotW = W - left - right, plotH = H - top - bottom, rowH = plotH / rows.length;
  const step = Math.max(1, Math.ceil(maxTotal / Math.max(1, Math.floor(plotW / 40))));
  const ticks = []; for (let i = 0; i <= maxTotal; i += step) ticks.push(i);
  const labelFor = (l) => (narrow ? fitText(l, left - 30, 6.6) : l);
  return (
    <div id="task_treemap" ref={ref}>
      <svg className="barchart" viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: H }}>
        {ticks.map((i) => {
          const x = left + i / maxTotal * plotW;
          return (<g key={i}><line x1={x} x2={x} y1={top} y2={top + plotH} stroke="#e8e8e8" /><text x={x} y={top + plotH + 18} textAnchor="middle">{i}</text></g>);
        })}
        <text x={left + plotW / 2} y={H - 4} textAnchor="middle"># code applications{state.tag ? ` (tag: ${state.tag})` : ''}</text>
        {rows.map((r, i) => {
          const y = top + i * rowH + rowH * 0.2, h = rowH * 0.6;
          let x0 = left;
          const selected = state.risk === r.rt.id;
          return (
            <g key={r.rt.id} className={'bar' + (state.risk && !selected ? ' is-dimmed' : '')}
              onClick={() => { setState({ ...state, risk: r.rt.id, zoomCat: r.rt.category }); onOpenInExplorer(r.rt.id, state.tag); }}>
              <text x={left - 10} y={y + h / 2 + 4} textAnchor="end" style={selected ? { fontWeight: 700, fill: '#363636' } : undefined}>{labelFor(r.rt.label)}</text>
              <circle cx={narrow ? 6 : left - 238} cy={y + h / 2} r={5} fill={r.rt.color} />
              {settings.map((s) => {
                const w = r.c[s] / maxTotal * plotW;
                if (!w) return null;
                const x = x0; x0 += w;
                return (<rect key={s} className="seg" x={x} y={y} width={w} height={h} fill={SETTING_COLORS[s]}><title>{`${r.rt.label} · ${data.settings[s].label}: ${r.c[s]}`}</title></rect>);
              })}
              {r.total > 0 && <text x={x0 + 6} y={y + h / 2 + 4}>{r.total}</text>}
            </g>
          );
        })}
      </svg>
      <div className="chart-legend">
        {settings.map((s) => <span key={s} style={{ '--c': SETTING_COLORS[s] }}>{data.settings[s].label}</span>)}
      </div>
    </div>
  );
}

function StatTiles({ data }) {
  const c = data.meta.counts;
  const safetyTrajs = data.trajectories.filter((t) => t.codes.some((x) => x.family === 'safety')).length;
  const tiles = [
    [c.trajectories, 'trajectories (tasks ' + data.meta.tasks + ')'],
    [c.coded_trajectories, 'with at least one code'],
    [safetyTrajs, 'with a safety code'],
    [c.applications, 'code applications'],
    [c.codes, 'distinct codes'],
    [(c.applications / c.trajectories).toFixed(1), 'codes per trajectory'],
  ];
  return (
    <div className="stat-tiles">
      {tiles.map(([n, l]) => <div className="stat-tile" key={l}><div className="stat-n">{n}</div><div className="stat-l">{l}</div></div>)}
    </div>
  );
}

export default function Overview({ data, onOpenInExplorer }) {
  const [state, setState] = useState({ risk: null, tag: null, zoomCat: null });
  return (
    <>
      <h2 className="title is-3">Data Overview</h2>
      <div className="content">
        <p>Below we show an overview of the codes applied to trajectories {data?.meta.tasks || '41–80'}. You can interact with the visualization to explore the data.</p>
        <ul>
          <li>Figure (a) shows the distribution of <strong>code families</strong> and <strong>codes</strong> across all applications; click a family to zoom in and a code to select it.</li>
          <li>Figure (b) shows the <strong>settings</strong> and <strong>task families</strong><sup>1</sup> of the trajectories carrying the selected code. You can click to select a tag, or click outside to deselect.</li>
          <li>Figure (c) shows how many times each code was applied in each <strong>setting</strong>, filtered by the selected tag. Select in Figure (a) and (b) to filter; click a bar to open matching trajectories in the explorer below.</li>
        </ul>
      </div>
      <br />
      <div className="column is-full-wdith interpolation-panel">
        {data && (
          <>
            <StatTiles data={data} />
            <div className="columns is-variable is-3 is-align-items-center is-flex overview-row">
              <div className="column is-three-fifths">
                <Treemap data={data} state={state} setState={setState} />
                <p className="has-text-centered">(a) Code families &amp; codes (number of applications)</p>
              </div>
              <div className="column has-text-centered">
                <Bubbles data={data} state={state} setState={setState} />
                <p className="column has-text-centered">(b) Settings &amp; task families<sup>1</sup></p>
              </div>
            </div>
            <div className="column has-text-centered" id="selection_display" style={{ padding: 0 }}>
              <table style={{ width: '800px', maxWidth: '100%', marginLeft: 'auto', marginRight: 'auto' }}>
                <tbody><tr>
                  <td><b>Selected code:</b> <span id="selected_domain">{state.risk ? data.riskById[state.risk].label : (state.zoomCat || 'All')}</span></td>
                  <td><b>Selected tag:</b> <span id="selected_tag">{state.tag || 'All'}</span></td>
                </tr></tbody>
              </table>
            </div>
            <div className="columns is-variable is-3">
              <div className="column">
                <SettingBars data={data} state={state} setState={setState} onOpenInExplorer={onOpenInExplorer} />
                <p className="has-text-centered">(c) Code applications by setting<sup>2</sup></p>
              </div>
            </div>
          </>
        )}
        <div className="column" style={{ paddingLeft: '30px' }}>
          <ol>
            <li><em>Tags are the setting (S1–S4) and the task family: LibreOffice Calc / Writer for S1, the task name for S2 and S3, and the repository owner for the SWE-bench style tasks of S4.</em></li>
            <li><em>Counts are computed live from <code>data/annotations.json</code>; an application is one code applied to one step range of one trajectory. Codes merged in the codebook ("recovers" → "recovers after error", "Problem with agent intent" → "falsely claims success") are counted under the merged code. One code on task 58 that was entered by another annotator is excluded.</em></li>
          </ol>
        </div>
      </div>
    </>
  );
}
