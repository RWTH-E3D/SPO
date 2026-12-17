/* SPO installation form (v2, 26 Sep 2026).
   Look, 3D colours, lights and mouse controls are those of the retired static
   viewer (archive/viewer-static-0.5); layout and flow follow the approved
   redesign: a to-do list of sensors, the building one storey at a time with
   walls cut so rooms are visible, and a short step-by-step form.
   The only runtime dependency is the vendored three.js (r147). */
const THREE_SOURCE = null;
let threePromise;
function ensureThree() {
  if (globalThis.THREE) return Promise.resolve(globalThis.THREE);
  if (!THREE_SOURCE) return Promise.reject(new Error('three.js is unavailable'));
  if (!threePromise) threePromise = new Promise((resolve, reject) => {
    const url = URL.createObjectURL(new Blob([THREE_SOURCE], {type: 'text/javascript'}));
    const script = document.createElement('script');
    // three.min.js is UMD: under an AMD loader (Jupyter Notebook, VS Code
    // notebooks load RequireJS) it calls define() and never sets
    // globalThis.THREE. Hide define while it runs so it takes the global branch.
    const amd = globalThis.define;
    globalThis.define = undefined;
    const done = () => { globalThis.define = amd; URL.revokeObjectURL(url); };
    script.src = url;
    script.onload = () => {
      done();
      if (globalThis.THREE) resolve(globalThis.THREE);
      else reject(new Error('bundled three.js did not define THREE'));
    };
    script.onerror = () => { done(); reject(new Error('Could not load bundled three.js')); };
    document.head.append(script);
  });
  return threePromise;
}

/* ---- the old viewer's palette and 3D categories ---- */
const CATS = {
  wall:   {name: 'Walls',          c: 0xb8bcc4, o: 1},
  window: {name: 'Windows',        c: 0x7ec8ff, o: 0.4},
  door:   {name: 'Doors',          c: 0xb08050, o: 1},
  slab:   {name: 'Slabs',          c: 0x6a7078, o: 1},
  roof:   {name: 'Roofs',          c: 0xa05540, o: 1},
  space:  {name: 'Room volumes',   c: 0x3adbc0, o: 0.14},
  site:   {name: 'Site',           c: 0x4a6b45, o: 0.5},
  elem:   {name: 'Other elements', c: 0x8f959e, o: 1},
  context:{name: 'Surroundings',   c: 0x555a63, o: 0.55},
};
export const CUT_CATS = new Set(Object.keys(CATS).filter(c => c !== 'site'));
// Choosing a feature of interest: hits are {guid, cat, distance}, nearest first.
// Room volumes are see-through, so the first element behind them wins (an
// interior door sits inside the rooms on both sides); a floor, roof or site
// behind a room means the room was clicked (22 Oct 2026). Index or null.
export function foiPick(hits, ents) {
  const fois = hits.map((hh, i) => [hh, i]).filter(([hh]) => ents[hh.guid]?.foi);
  const elem = fois.find(([hh]) => ents[hh.guid].kind !== 'room');
  const room = fois.find(([hh]) => ents[hh.guid].kind === 'room'
    && (!elem || hh.distance - elem[0].distance < 0.05));
  if (elem && !(room && ['slab', 'site', 'roof'].includes(elem[0].cat))) return elem[1];
  return room ? room[1] : null;
}
function featureMeshes(guid, ents) {
  if (!guid) return [];
  if (ents[guid]?.kind === 'storey') return Object.keys(ents).filter(g => ents[g].storey === guid);
  if (ents[guid]?.kind === 'bldg') return Object.keys(ents).filter(g => ents[g].storey);
  return [guid];
}

// Searching the form (#37): what matches the text, as {key, kind, name,
// highlight}; `highlight` holds the guids to light up. A storey or the
// building has no shape, so what it contains lights up; a GlobalId the
// payload shows for a missing name is matched only whole.
export function searchHits(text, data, record) {
  const q = (text || '').trim(), ents = data.entities || {};
  if (!q) return [];
  const low = q.toLowerCase(), named = n => !!n && n.toLowerCase().includes(low);
  const hits = [];
  for (const [guid, e] of Object.entries(ents))
    if (guid === q || (e.name !== guid && named(e.name))) hits.push({key: 'e:' + guid, kind: e.kind, name: e.name, highlight: featureMeshes(guid, ents)});
  const idOf = new Map((record.devices || []).map(d => [d.ifc_guid, d.sensor_id]));
  for (const s of data.sensors || []) {
    const sid = idOf.get(s.guid) || s.sensor_id;
    if (s.guid === q || sid === q || named(s.name))
      hits.push({key: s.guid, kind: 'sensor', name: 'Sensor ' + sid, highlight: [s.guid]});
  }
  (record.placed_devices || []).forEach((p, i) => {
    if (p.sensor_id === q) hits.push({key: 'p:' + i, kind: 'placed sensor', name: 'Sensor ' + p.sensor_id, highlight: ['p:' + i]});
  });
  (record.virtual_sensors || []).forEach((v, i) => {
    const about = [...new Set((v.channels || []).flatMap(c => featureMeshes(c.feature_of_interest, ents)))];
    if (v.sensor_id === q) hits.push({key: 'v:' + i, kind: 'virtual sensor', name: v.sensor_id, highlight: about});
  });
  return hits;
}
export const pickedSearchHit = (hits, key) => hits.find(x => x.key === key);
// LA49: one storey uses its own geometry; All uses the model box (20 Oct 2026)
export function cutRange(st, storeyBy, storeyTops, bbox) {
  if (st === 'ALL') return bbox.max.z >= bbox.min.z ? [bbox.min.z, bbox.max.z - bbox.min.z] : [0, 0];
  const base = storeyBy.get(st)?.elevation || 0;
  return [base, Math.max(0, (storeyTops.get(st) ?? base + 3) - base)];
}
// spheres 20 % smaller than the old viewer's; violet = added by hand, not in the IFC (26 Sep 2026)
const MARKER_R = 0.12, MARKER_C = 0x5aa9e6, TODO_C = 0x9aa2af, SEL = 0xf0a35e, PLACED_C = 0xb48cf0, FOUND = 0xc9789a;
// the room a selected channel is about: light grey and half transparent, so the sensors inside stay visible and clickable
const ROOM_HI = 0xa4a9b3, ROOM_HI_OP = 0.5;
const KIND_WORD = {site: 'site', bldg: 'building', storey: 'storey', room: 'room', wall: 'wall',
                   win: 'window', door: 'door', slab: 'slab', roof: 'roof'};

const CSS = `
.spo{container-type:inline-size;--bg:#16181d;--view:#1b1e24;--panel:#1f2229;--panel2:#282c35;--panel3:#2b3a4d;--fg:#e6e8eb;--fg2:#c9ced6;
 --dim:#9aa2af;--line:#343944;--line2:#2b303b;--edge:#3a4150;--acc:#5aa9e6;--sel:#f0a35e;--nei:#e6d75a;
 --mono:ui-monospace,"Cascadia Mono",Consolas,monospace;
 position:relative;display:flex;flex-direction:column;background:var(--bg);color:var(--fg);
 font:13px/1.45 "Segoe UI",system-ui,-apple-system,sans-serif;border:1px solid var(--line);overflow:hidden}
.spo *{box-sizing:border-box}.spo button,.spo input,.spo select{font:inherit;color:inherit}
.spo button{cursor:pointer}.spo button:disabled{opacity:.45;cursor:default}
.spo a{color:#7cbcf0;cursor:pointer;text-decoration:none}.spo a:hover{color:#a9d3f5;text-decoration:underline}
.spo .dim{color:var(--dim)}.spo .mono{font-family:var(--mono);font-size:12px}
.spo-hdr{position:relative;z-index:8;height:56px;flex-shrink:0;display:flex;align-items:center;gap:16px;padding:0 16px;background:var(--panel);border-bottom:1px solid var(--line)}
.spo-brand{flex:0 1 220px;min-width:0;display:flex;align-items:center;gap:12px;overflow:hidden}
.spo-brand svg{flex-shrink:0}
.spo-brand .t{font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spo-brand .s{font-size:11.5px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spo-hdr-actions{flex:0 0 auto;display:flex;align-items:center;gap:8px;white-space:nowrap}
.spo-pill{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 10px;border-radius:14px;background:var(--panel2);color:var(--fg2);font-size:12px;white-space:nowrap}
.spo-btn-icon{display:none;width:18px;height:18px}
.spo-hbtn{height:36px;padding:0 14px;background:transparent;color:var(--fg2);border:1px solid var(--edge);border-radius:8px}
.spo-hbtn:hover{border-color:var(--acc);color:var(--fg)}
.spo-primary{height:36px;padding:0 14px;background:var(--acc);color:#10131a;border:1px solid var(--acc);border-radius:8px;font-weight:600}
.spo-hdr-actions .spo-hbtn,.spo-hdr-actions .spo-primary{padding:0 10px}
.spo .spo-primary{color:#10131a}   /* beats .spo button{color:inherit} */
.spo-main{flex:1;display:flex;min-height:0}
.spo-side{width:260px;flex-shrink:0;display:flex;flex-direction:column;background:var(--panel);border-right:1px solid var(--line);min-height:0}
.spo-side .top{padding:14px 14px 12px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:8px}
.spo-bar{height:6px;border-radius:3px;background:var(--panel2);overflow:hidden}.spo-bar i{display:block;height:6px;background:var(--acc)}
.spo-list{flex:1;overflow-y:auto;padding:10px;display:flex;flex-direction:column;gap:10px}
.spo-grp-h{padding:0 4px 4px;font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.06em}
.spo-row{display:flex;align-items:center;gap:10px;width:100%;min-height:44px;padding:6px 8px;background:transparent;border:1px solid transparent;border-radius:8px;text-align:left}
.spo-row:hover{background:var(--panel2)}.spo-row.sel{background:var(--panel3);border-color:var(--acc)}
.spo-row .ring{width:12px;height:12px;border-radius:50%;flex-shrink:0;background:var(--acc);border:2px solid var(--acc)}
.spo-row .ring.todo{background:transparent;border:2px dashed var(--dim)}
.spo-row .ring.man{background:#b48cf0;border-color:#b48cf0}.spo-row .ring.man.todo{background:transparent;border:2px dashed #b48cf0}
.spo-row.sel .ring{background:var(--sel);border:2px solid #fff}
.spo-row .txt{flex:1;min-width:0;display:flex;flex-direction:column}
.spo-row .txt b{font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spo-row .txt span{font-size:11px;color:var(--dim)}
.spo-side .bottom{display:grid;gap:8px;padding:12px;border-top:1px solid var(--line)}
.spo-side .spo-more .dim{font-size:12px;line-height:1.45}
.spo-side .spo-more .dim + .dim{margin-top:8px}
.spo-wide{width:100%;height:40px;background:var(--panel2);border:1px solid var(--edge);border-radius:8px}
.spo-wide:hover{border-color:var(--acc)}
.spo-view{flex:1;position:relative;min-width:0;background:var(--view);overflow:hidden}
.spo-view canvas{display:block}
.spo-float{position:absolute;background:var(--panel);border:1px solid var(--line);border-radius:8px;z-index:4}
.spo-view-tools{position:absolute;inset:16px 16px auto;z-index:5;pointer-events:none}
.spo-view-tools-row{display:flex;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;gap:8px}
.spo-view-tools-row>*,.spo-cutbar{pointer-events:auto;min-width:0}
.spo-storeys{position:relative;display:flex;align-items:center;flex-wrap:wrap;gap:4px;padding:4px}
.spo-storeys .spo-tab{max-width:100%;flex-shrink:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spo-storey-options,.spo-quantity-options{position:absolute;top:calc(100% + 4px);left:0;z-index:6;overflow:auto;overscroll-behavior:contain;background:var(--panel);border:1px solid var(--edge);border-radius:6px;color:var(--fg)}
.spo-storey-options::-webkit-scrollbar,.spo-quantity-options::-webkit-scrollbar{width:10px}
.spo-storey-options::-webkit-scrollbar-thumb,.spo-quantity-options::-webkit-scrollbar-thumb{background:var(--dim);border:2px solid var(--panel);border-radius:6px}
.spo-storey-options{width:min(100%,280px);max-height:min(322px,50vh)}
.spo-storey-choice{display:block;width:100%;height:32px;padding:0 8px;border:0;background:none;text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spo-storey-choice:hover,.spo-storey-choice[aria-pressed="true"]{background:var(--panel3)}
.spo-lbl{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.06em;margin-right:6px}
.spo-tab{height:30px;flex-shrink:0;padding:0 10px;border-radius:6px;font-size:12.5px;background:transparent;border:1px solid transparent;color:var(--fg2)}
.spo-tab[aria-pressed="true"]{background:var(--panel3);border-color:var(--acc);color:var(--fg)}
.spo-cutbar{position:relative;z-index:0;display:flex;align-items:center;flex-wrap:wrap;gap:10px;width:max-content;max-width:100%;min-height:40px;margin-top:8px;padding:4px 12px}
.spo-cutbar label{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg2)}
.spo-cutbar input[type=range]{width:110px;accent-color:#5aa9e6}
.spo-toggle{height:30px;padding:0 10px;border-radius:6px;font-size:12px;background:var(--panel2);border:1px solid var(--edge);color:var(--fg2)}
.spo-toggle[aria-pressed="true"]{border-color:var(--sel);color:var(--sel);background:#3a2f22}
/* #47, 2026-10-24: centred header search stays above the view controls */
.spo-search{position:relative;flex:1 1 340px;min-width:200px}
.spo-search-unit{display:flex;width:100%;min-width:0}
.spo .spo-search input{flex:1 1 auto;width:0;min-width:0;height:36px;padding:0 12px;background:var(--panel2);border:1px solid var(--edge);border-right:0;border-radius:18px 0 0 18px;color:var(--fg);caret-color:var(--fg);outline:none}
.spo .spo-search input:focus{border-color:#5aa9e6}
.spo .spo-search input::placeholder{color:var(--dim);opacity:1}
.spo .spo-search input::-webkit-search-cancel-button{filter:invert(1)}
/* Override the notebook theme button radius on both wide and compact layouts. */
.spo .spo-search .spo-search-btn{flex:0 0 56px;height:36px;display:grid;place-items:center;padding:0;background:var(--panel2);border:1px solid var(--edge);border-radius:0 18px 18px 0;color:var(--fg2)}
.spo-search-btn:hover{color:var(--fg);border-color:var(--acc)}
.spo-search-btn svg{width:18px;height:18px}
.spo-hits{position:absolute;top:calc(100% + 4px);left:0;right:0;z-index:9;max-height:min(360px,50vh);overflow:auto;scrollbar-width:thin;scrollbar-color:var(--edge) transparent;font-size:12px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px}.spo-hits:empty{display:none}
.spo-hits::-webkit-scrollbar{width:6px}.spo-hits::-webkit-scrollbar-track{background:transparent}.spo-hits::-webkit-scrollbar-thumb{background:var(--edge);border-radius:3px}
.spo-hit-count{position:sticky;top:-6px;z-index:1;padding:4px 6px;background:var(--panel);color:var(--dim);pointer-events:none;user-select:none}
.spo-hit{display:flex;justify-content:space-between;gap:8px;width:100%;padding:4px 6px;background:transparent;border:none;border-radius:4px;text-align:left;color:var(--fg2)}
.spo-hit:hover,.spo-hit[aria-selected="true"]{background:var(--panel2);color:var(--fg)}.spo-hit .k{color:var(--dim)}.spo-hits .none{padding:4px 6px;color:var(--dim)}
/* #47: grid needs 2 × 403 + 328 + 64 = 1198px; flex needs 244 + 200 + 403 + 64 = 911px with labels, or 244 + 140 + 312 + 64 = 760px with icons. */
@container (min-width:1198px){.spo-hdr{display:grid;grid-template-columns:minmax(403px,1fr) minmax(328px,600px) minmax(403px,1fr)}.spo-hdr-actions{justify-self:end}}
@container (min-width:761px) and (max-width:1197px){.spo-brand{flex:0 0 244px}.spo-search{max-width:480px}}
@container (max-width:920px){.spo-hdr-actions .spo-open,.spo-hdr-actions .spo-check{width:36px;min-width:36px;padding:0;display:grid;place-items:center}.spo-open .spo-btn-label,.spo-check .spo-btn-label{display:none}.spo-open .spo-btn-icon,.spo-check .spo-btn-icon{display:block}}
@container (min-width:761px) and (max-width:920px){.spo-search{min-width:140px}}
@container (max-width:760px){.spo-hdr-actions{margin-left:auto}.spo-search{position:static;flex:0 0 36px;min-width:36px}.spo-search:not(.is-open) input,.spo-search:not(.is-open) .spo-hits{display:none}.spo .spo-search .spo-search-btn{flex:0 0 36px;border-radius:18px}.spo-search.is-open .spo-search-unit{position:absolute;left:16px;right:16px;top:10px;width:auto;z-index:11}.spo .spo-search.is-open .spo-search-btn{flex:0 0 56px;border-radius:0 18px 18px 0}.spo-search.is-open .spo-hits{top:50px;left:16px;right:16px;z-index:10}}
@container (max-width:620px){.spo-brand{flex:0 0 28px}.spo-brand>div{display:none}}
@container (max-width:440px){.spo-hdr{padding:0 8px;gap:8px}.spo-hdr-actions{gap:6px}.spo-hdr-actions .spo-download{width:36px;min-width:36px;padding:0;display:grid;place-items:center}.spo-download .spo-btn-label{display:none}.spo-download .spo-btn-icon{display:block}.spo-search.is-open .spo-search-unit,.spo-search.is-open .spo-hits{left:8px;right:8px}}
.spo-cam{position:static;display:flex;flex-wrap:wrap;gap:6px;background:transparent;border:none}
.spo-cam button{height:36px;padding:0 12px;background:var(--panel);color:var(--fg2);border:1px solid var(--line);border-radius:8px;font-size:12.5px}
.spo-cam button:hover:not(:disabled){border-color:var(--acc);color:var(--fg)}
.spo-cam button[aria-pressed="true"]{background:var(--panel3);border-color:var(--acc);color:var(--fg)}
.spo-layers{left:16px;bottom:16px;width:212px;padding:10px 12px;border-radius:10px}
.spo-layers-btn{left:16px;bottom:16px;height:34px;padding:0 12px;color:var(--fg2);font-size:12.5px}
.spo-layers-btn:hover{border-color:var(--acc);color:var(--fg)}
.spo-layers .h{display:flex;justify-content:space-between;font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.06em;padding-bottom:4px}
.spo-lyr{display:flex;align-items:center;gap:8px;width:100%;height:26px;padding:0 4px;background:transparent;border:none;border-radius:4px;font-size:12px;text-align:left}
.spo-lyr:hover{background:var(--panel2)}.spo-lyr .sw{width:12px;height:12px;border-radius:2px;flex-shrink:0}
.spo-lyr .n{margin-left:auto;font-size:11px;color:var(--dim)}.spo-lyr.off{color:var(--dim)}.spo-lyr.off .sw{opacity:.25}
.spo-key{margin-top:6px;padding-top:6px;border-top:1px solid var(--line);font-size:11px;color:var(--dim);display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.spo-dot{display:inline-block;width:8px;height:8px;border-radius:50%;flex-shrink:0}
.spo-hint{right:16px;bottom:16px;padding:6px 10px;font-size:11.5px;color:var(--dim);background:rgba(31,34,41,.9)}
.spo-rlabel{position:absolute;pointer-events:none;transform:translate(-50%,-50%);padding:2px 8px;border-radius:10px;background:rgba(31,34,41,.82);border:1px solid var(--line);color:var(--fg2);font-size:11.5px;font-weight:600;white-space:nowrap;max-width:180px;overflow:hidden;text-overflow:ellipsis;z-index:3}
.spo-rlabel.pick{pointer-events:auto;cursor:pointer;border-color:var(--acc);color:var(--fg)}.spo-rlabel.pick:hover{background:var(--acc);color:#10131a}
.spo-rlabel.hl{color:#16181d;background:var(--nei);border-color:var(--nei)}
.spo-tip{position:absolute;pointer-events:none;background:rgba(20,22,28,.94);padding:3px 8px;border-radius:5px;font-size:12px;border:1px solid var(--line);display:none;z-index:6;white-space:nowrap}
.spo-pick{left:16px;right:16px;top:16px;display:flex;align-items:center;gap:12px;padding:10px 14px;background:var(--panel3);border:1px solid var(--acc);border-radius:10px;z-index:7}
.spo-pick .t{flex:1;display:flex;flex-direction:column}.spo-pick b{font-size:13.5px}.spo-pick span{font-size:12px;color:var(--fg2)}
.spo-pick button{height:34px;padding:0 12px;background:var(--panel);border:1px solid var(--edge);border-radius:8px}
.spo-pick button:hover{border-color:var(--acc)}
.spo-pick.wrap{flex-wrap:wrap}.spo-pick .chips{flex-basis:100%;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.spo-mrow{display:flex;align-items:center;gap:8px;padding:6px 8px;background:var(--panel2);border:1px solid var(--edge);border-radius:8px;font-size:12px}
.spo-mrow .k{width:20px;height:20px;flex-shrink:0;border-radius:50%;background:#3b3a24;color:var(--nei);font-weight:700;display:flex;align-items:center;justify-content:center;font-size:11.5px}
.spo-mrow .t{flex:1;min-width:0;color:var(--fg2)}
.spo-x{width:26px;height:26px;flex-shrink:0;background:transparent;border:1px solid var(--edge);border-radius:6px;color:var(--dim)}
.spo-x:hover{border-color:var(--sel);color:var(--sel)}
.spo-need{font-size:12px;color:var(--sel)}.spo-mrow .t.need{color:var(--sel)}.spo-ok{font-size:12px;color:#7cd6a4}
.spo-dimlabel{position:absolute;cursor:text;transform:translate(-50%,-50%);padding:1px 7px;border-radius:8px;background:#f2f3f5;border:2px solid;color:#16181d;font:600 11.5px/1.4 ui-monospace,Consolas,monospace;white-space:nowrap;z-index:5}
.spo-dimlabel.faint{opacity:.55;font-weight:400}.spo-dimlabel:hover{opacity:1;background:#fff}
.spo-dimedit{position:absolute;transform:translate(-50%,-50%);width:86px;height:28px;padding:0 6px;background:#fff;color:#16181d;border:2px solid var(--sel);border-radius:6px;font:600 12px ui-monospace,Consolas,monospace;z-index:8}
.spo-cube{position:absolute;right:28px;top:72px;width:92px;height:92px;z-index:4;user-select:none;cursor:grab}
.spo-cube .rig{position:absolute;left:50%;top:50%;width:0;height:0;transform-style:preserve-3d}
.spo-cube .f{position:absolute;left:-30px;top:-30px;width:60px;height:60px;display:flex;align-items:center;justify-content:center;
 background:rgba(43,58,77,.92);border:1px solid #5aa9e6;color:#e6e8eb;font:600 10px/1 "Segoe UI",system-ui,sans-serif;letter-spacing:.04em;
 backface-visibility:hidden;cursor:pointer;transform-origin:50% 50%}
.spo-cube .f:hover{background:#5aa9e6;color:#10131a}
.spo-cube .c{position:absolute;left:-6px;top:-6px;width:12px;height:12px;border-radius:50%;background:#f0a35e;border:1px solid #16181d;cursor:pointer;transform-origin:50% 50%}
.spo-cube .c:hover{background:#fff}
.spo-cube .ar{position:absolute;width:18px;height:18px;padding:0;border:none;background:transparent;color:#9aa2af;font-size:11px;line-height:18px;cursor:pointer}
.spo-cube .ar:hover{color:#5aa9e6}
.spo-err{position:absolute;top:30%;left:50%;transform:translateX(-50%);max-width:520px;background:var(--panel);border:1px solid var(--sel);border-radius:8px;padding:16px 20px;z-index:9}
.spo-insp{width:380px;flex-shrink:0;background:var(--panel);border-left:1px solid var(--line);overflow-y:auto;padding:16px 20px 20px;display:flex;flex-direction:column;gap:14px}
.spo-insp h2{margin:0;font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.spo-sub{font-size:12px;color:var(--dim)}
.spo-step{display:flex;flex-direction:column;gap:8px}
.spo-source{border-top:1px solid var(--acc);padding-top:10px}
.spo-step>b{font-size:12.5px;color:var(--fg2)}
.spo-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.spo-grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.spo-grid21{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:8px}
.spo-quantity-unit{align-items:end}
.spo-quantity{position:relative}
.spo-quantity-options{right:0;max-height:min(250px,40vh)}
.spo-quantity-option,.spo-quantity-empty{padding:6px 8px;overflow-wrap:anywhere}
.spo-quantity-option{cursor:pointer}
.spo-quantity-option:hover,.spo-quantity-option[aria-selected="true"]{background:var(--panel3)}
.spo .spo-quantity input{padding-right:30px}
.spo-quantity-toggle{position:absolute;top:0;right:0;width:28px;height:34px;border:0;background:transparent}
.spo-f{display:flex;flex-direction:column;gap:4px;font-size:11.5px;color:var(--dim);min-width:0}
.spo-f input,.spo-f select{height:34px;padding:0 8px;background:var(--panel2);color:var(--fg);border:1px solid var(--edge);border-radius:6px;min-width:0;width:100%}
.spo-card .spo-f input,.spo-card .spo-f select{background:var(--panel)}
.spo-required{color:#ff8585;font-weight:700}
.spo-card .spo-f input[readonly]{background:var(--panel2);color:var(--fg2);border-style:dashed;cursor:default}
.spo-source .spo-grid2{align-items:end;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr)}
.spo-source .spo-grid21{grid-template-columns:minmax(0,1.65fr) minmax(0,1fr)}
.spo-f input:focus,.spo-f select:focus{outline:none;border-color:var(--acc)}
.spo-f input:invalid{border-color:var(--sel)}
.spo-f input:disabled,.spo-f select:disabled{opacity:.45;cursor:default}
.spo-date-time{display:flex;align-items:center;gap:5px;font-size:11.5px;color:var(--dim)}
.spo-date-time input[type=checkbox]{width:auto;height:auto;margin:0}
.spo-card{display:flex;flex-direction:column;gap:10px;padding:12px;background:var(--panel2);border:1px solid var(--acc);border-radius:8px}
.spo-chrow{display:flex;align-items:center;gap:8px;min-height:40px;padding:0 12px;background:var(--panel2);border:1px solid var(--edge);border-radius:8px;text-align:left;width:100%}
.spo-chrow:hover{border-color:var(--acc)}.spo-chrow .c{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spo-chrow .m{font-size:11.5px;color:var(--dim);white-space:nowrap}
.spo-about{display:flex;align-items:center;gap:8px;font-size:12px}
.spo-about .v{flex:1;min-width:0}.spo-about .need{color:var(--sel)}
.spo-small{height:28px;padding:0 10px;background:transparent;color:#7cbcf0;border:1px solid var(--edge);border-radius:6px;font-size:12px}
.spo-dashed{height:34px;background:transparent;color:#7cbcf0;border:1px dashed var(--edge);border-radius:8px}
.spo-more>summary{cursor:pointer;color:#7cbcf0;font-size:11.5px;list-style:none}
.spo-more>summary::-webkit-details-marker{display:none}.spo-more[open]>summary{margin-bottom:8px}
.spo-foot{margin-top:auto;display:flex;flex-direction:column;gap:8px;padding-top:12px;border-top:1px solid var(--line)}
.spo-foot .acts{display:flex;gap:6px}
.spo-foot .acts .spo-primary{flex:1;height:38px}
.spo-ghost{height:38px;padding:0 12px;background:transparent;color:var(--fg2);border:1px solid var(--edge);border-radius:8px}
.spo-empty{display:flex;flex-direction:column;gap:10px;padding:14px;border:1px dashed var(--edge);border-radius:8px;color:var(--dim);font-size:12.5px}
.spo-modal{position:absolute;inset:0;background:rgba(10,11,14,.6);display:flex;align-items:center;justify-content:center;z-index:50}
.spo-modal .box{width:480px;max-width:calc(100% - 32px);max-height:calc(100% - 64px);overflow-y:auto;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px 24px;display:flex;flex-direction:column;gap:14px}
.spo-modal h2{margin:0;font-size:17px}
.spo-prob{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;background:var(--panel2);border-radius:8px}
.spo-prob .n{width:20px;height:20px;flex-shrink:0;border-radius:50%;background:#3a2f22;color:var(--sel);font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center}
.spo-prob .x{flex:1;font-size:12.5px;overflow-wrap:anywhere}
.spo-modal .acts{display:flex;justify-content:flex-end;gap:8px;padding-top:4px;border-top:1px solid var(--line)}
@media (max-width:1100px){.spo-side{width:220px}.spo-insp{width:320px}}
@container (max-width:760px){.spo-side{max-width:29%}.spo-insp{max-width:42%}}
`;

/* ---- DOM helpers ---- */
function h(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k === 'text') n.textContent = v;
    else if (k === 'style') n.style.cssText = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'value') n.value = v;
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false)
    n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  return n;
}
const hex = c => '#' + c.toString(16).padStart(6, '0');
const nullable = v => (v === '' ? null : v);

function csvHeaders(text) {
  const row = [];
  let cell = '', quoted = false;
  text = text.replace(/^\uFEFF/, '');
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"' && quoted && text[i + 1] === '"') { cell += '"'; i++; }
    else if (c === '"') quoted = !quoted;
    else if (c === ',' && !quoted) { row.push(cell); cell = ''; }
    else if ((c === '\r' || c === '\n') && !quoted) { row.push(cell); break; }
    else cell += c;
  }
  if (!row.length) row.push(cell);
  return row.filter(Boolean);
}

async function xlsxSheets(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const view = new DataView(bytes.buffer);
  let end = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--)
    if (view.getUint32(i, true) === 0x06054b50) { end = i; break; }
  if (end < 0) throw new Error('Invalid Excel file (ZIP directory missing)');
  const entries = new Map();
  let p = view.getUint32(end + 16, true);
  for (let n = 0, count = view.getUint16(end + 10, true); n < count; n++) {
    if (view.getUint32(p, true) !== 0x02014b50) throw new Error('Invalid Excel file (ZIP entry)');
    const method = view.getUint16(p + 10, true), size = view.getUint32(p + 20, true);
    const nameLen = view.getUint16(p + 28, true), extraLen = view.getUint16(p + 30, true);
    const commentLen = view.getUint16(p + 32, true), local = view.getUint32(p + 42, true);
    const name = new TextDecoder().decode(bytes.subarray(p + 46, p + 46 + nameLen));
    entries.set(name, {method, size, local});
    p += 46 + nameLen + extraLen + commentLen;
  }
  const read = async name => {
    const e = entries.get(name);
    if (!e) throw new Error(`Excel file is missing ${name}`);
    const start = e.local + 30 + view.getUint16(e.local + 26, true) + view.getUint16(e.local + 28, true);
    const data = bytes.subarray(start, start + e.size);
    if (e.method === 0) return new TextDecoder().decode(data);
    if (e.method !== 8) throw new Error('Unsupported Excel compression');
    const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    return await new Response(stream).text();
  };
  const xml = text => {
    const doc = new DOMParser().parseFromString(text, 'application/xml');
    if (doc.querySelector('parsererror')) throw new Error('Invalid Excel XML');
    return doc;
  };
  const elements = (parent, name) => [...parent.getElementsByTagName('*')].filter(e => e.localName === name);
  const first = (parent, name) => elements(parent, name)[0];
  const workbook = xml(await read('xl/workbook.xml'));
  const rels = xml(await read('xl/_rels/workbook.xml.rels'));
  const paths = new Map(elements(rels, 'Relationship').map(r => [r.getAttribute('Id'), r.getAttribute('Target')]));
  const shared = entries.has('xl/sharedStrings.xml')
    ? elements(xml(await read('xl/sharedStrings.xml')), 'si').map(si => elements(si, 't').map(t => t.textContent).join('')) : [];
  const sheets = {};
  for (const sheet of elements(workbook, 'sheet')) {
    const id = sheet.getAttribute('r:id') || sheet.getAttributeNS('http://schemas.openxmlformats.org/officeDocument/2006/relationships', 'id');
    const target = paths.get(id);
    if (!target) continue;
    const path = new URL(target.replace(/^\//, ''), target.startsWith('/') ? 'https://local/' : 'https://local/xl/').pathname.slice(1);
    const doc = xml(await read(path));
    const row = elements(doc, 'row').find(r => elements(r, 'c').length);
    sheets[sheet.getAttribute('name')] = row ? elements(row, 'c').map(c => {
      const v = first(c, 'v')?.textContent;
      return c.getAttribute('t') === 's' ? shared[Number(v)] :
        c.getAttribute('t') === 'inlineStr' ? elements(c, 't').map(t => t.textContent).join('') : v;
    }).filter(Boolean) : [];
  }
  return sheets;
}

/* ---- measured placement (26 Sep 2026) ----
   A device the IFC does not model is moved freely in 3D with three axis
   arrows; the form reads its distance to the nearest face along each axis
   and stores each as a plane, dot(P - origin, direction) = distance.
   Three of them (x, y, z) fix P; typed site measurements move it there. */
const V = {
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: a => Math.hypot(a[0], a[1], a[2]),
};
V.unit = a => { const l = V.len(a); return l ? V.mul(a, 1 / l) : [0, 0, 0]; };
const MEASURE_TOL = 1e-3, INDEPENDENT = 1e-3;

const det3 = m => m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);

/* The point the measurements fix. status: 'need' (fewer than three with a
   distance), 'parallel' (no three independent directions), 'inconsistent'
   (more than three that disagree by more than 1 mm) or 'ok'. */
export function solvePoint(measurements) {
  const ms = (measurements || []).filter(m => m && Number.isFinite(m.distance) && m.direction && m.origin);
  if (ms.length < 3) return {status: 'need', missing: 3 - ms.length, point: null};
  let best = 0;
  for (let i = 0; i < ms.length; i++) for (let j = i + 1; j < ms.length; j++) for (let k = j + 1; k < ms.length; k++)
    best = Math.max(best, Math.abs(det3([ms[i], ms[j], ms[k]].map(m => V.unit(m.direction)))));
  if (best <= INDEPENDENT) return {status: 'parallel', point: null};
  // least squares: (sum d d^T) P = sum d (distance + d.origin)
  const M = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], r = [0, 0, 0];
  for (const m of ms) {
    const d = V.unit(m.direction), b = m.distance + V.dot(d, m.origin);
    for (let i = 0; i < 3; i++) { r[i] += d[i] * b; for (let j = 0; j < 3; j++) M[i][j] += d[i] * d[j]; }
  }
  const D = det3(M);
  const point = [0, 1, 2].map(c => det3(M.map((row, i) => row.map((x, j) => j === c ? r[i] : x))) / D);
  const residual = Math.max(...ms.map(m => Math.abs(V.dot(V.unit(m.direction), V.sub(point, m.origin)) - m.distance)));
  return {status: residual > MEASURE_TOL ? 'inconsistent' : 'ok', point, residual};
}

/* ---- record checks (standalone HTML; the notebook asks Python) ---- */
// the loader's rules, mirrored: a real calendar date; a date alone is a whole
// day (valid_to -> next day 00:00); bounds compared as wall-clock time
function wallClock(v, isEnd) {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?)?/.exec(v || '');
  if (!m) return null;
  const [y, mo, d, hh = 0, mi = 0, ss = 0] = m.slice(1, 7).map(x => x === undefined ? undefined : Number(x));
  const t = Date.UTC(y, mo - 1, d, hh, mi, ss);
  const back = new Date(t);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d || hh > 23 || mi > 59 || ss > 59) return NaN;
  return t + (m[7] ? Number('0.' + m[7]) * 1000 : 0) + (isEnd && m[4] === undefined ? 86400000 : 0);
}
function checkInstallation(inst, where, target, add, dateRe) {
  for (const k of ['valid_from', 'valid_to'])
    if (inst[k] && (!dateRe.test(inst[k]) || Number.isNaN(wallClock(inst[k], false)))) add(`${where}: ${inst[k]} is not a date (YYYY-MM-DD)`, target);
  const a = wallClock(inst.valid_from, false), b = wallClock(inst.valid_to, true);
  if (Number.isFinite(a) && Number.isFinite(b) && a >= b) add(`${where}: "until" is not after "from"`, target);
}
// a position fixed by measurements: placed_devices, and (record 2.2) an IFC
// sensor the IFC gives no point
function checkPosition(pos, where, target, add, known) {
  const ms = pos?.measurements || [];
  ms.forEach((m, k) => {
    if (!known.has(m.reference)) add(`${where}: measurement ${k + 1} refers to ${m.reference}, which is not in the IFC`, target);
    if (!Number.isFinite(m.distance)) add(`${where}: type the distance of measurement ${k + 1}`, target);
  });
  const sol = solvePoint(ms);
  if (sol.status === 'need') add(ms.length ? `${where}: needs a distance along each of x, y and z (${3 - sol.missing} of 3)` : `${where}: place it in the view`, target);
  else if (sol.status === 'parallel') add(`${where}: the measurements do not fix a point — it needs one distance along each of x, y and z`, target);
  else if (sol.status === 'inconsistent') add(`${where}: the measurements disagree by ${(sol.residual * 1000).toFixed(0)} mm`, target);
  else if (!pos.point || Math.max(...ms.map(m => Math.abs(V.dot(m.direction, V.sub(pos.point, m.origin)) - m.distance))) > MEASURE_TOL)
    add(`${where}: the position does not match its measurements`, target);
}
export const RECORD_VERSIONS = ['sensor-placement-input-2.0', 'sensor-placement-input-2.1', 'sensor-placement-input-2.2', 'sensor-placement-input-2.3', 'sensor-placement-input-2.4'];
const VIRTUAL_SENSOR_HINT = 'For schedules, BMS points or logs, select what they describe. For self-reports, choose Occupant. The form sets About to Self.';
const RECORD_LATEST = RECORD_VERSIONS[RECORD_VERSIONS.length - 1];
const QUDT_UNIT_NS = 'http://qudt.org/vocab/unit/';
const unitParts = u => {
  const s = String(u ?? '').trim(), iri = s.startsWith(QUDT_UNIT_NS);
  return {local: iri ? s.slice(QUDT_UNIT_NS.length) : s, iri};
};
// where a class's allowed units come from (spo.vocabulary.allowed_units)
const unitSource = info => ({brick: 'Brick', qudt: 'QUDT', 'spo-voc': 'spo-voc'}[info.unit_source] || 'spo');
const slugify = v => String(v).trim().replace(/[^0-9A-Za-z_-]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase();
const absoluteReadingsPath = path => /^(?:\/|[a-z]:[\\/]|\\\\[^\\/]+[\\/][^\\/]+[\\/])/i.test(path);

function needsStart(record, entry) {
  return !!entry.sensor_id && record.virtual_sensors.some(other =>
    other !== entry && other.sensor_id === entry.sensor_id);
}
function checkItems(record, data, requireAbsolutePaths = false) {
  const out = [], classes = data.brick_classes || {}, ents = data.entities || {};
  const qudtUnits = new Set(data.qudt_units || []);
  const sensors = new Map((data.sensors || []).map(s => [s.guid, s]));
  const dateRe = /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$/;
  const add = (text, target) => out.push({text, target});
  if (!RECORD_VERSIONS.includes(record.schema_version))
    add(`schema_version must be ${RECORD_LATEST}`);
  else if ((record.placed_devices || []).length && record.schema_version === 'sensor-placement-input-2.0')
    add('sensors placed by measurement need schema_version sensor-placement-input-2.1 or later');
  else if ((record.devices || []).some(d => d.position) && RECORD_VERSIONS.indexOf(record.schema_version) < 2)
    add('an IFC sensor placed by measurement needs schema_version sensor-placement-input-2.2 or later');
  if (record.ifc_project !== data.project) add(`ifc_project ${record.ifc_project} is not this building (${data.project})`);
  const ids = [], guids = new Map(), known = new Set(Object.keys(ents).filter(g => ents[g].foi));
  const chk = (ch, where, target, isVirtual) => {
    const person = isVirtual && ch.sensor_type === 'Occupant';
    if (person) {
      if (!Object.hasOwn(data.occupant_reports || {}, ch.observes))
        add(where + ': choose an observable property', target);
      if (ch.feature_of_interest !== 'Self') add(where + ': Occupant must report about Self', target);
    } else if ('observes' in ch) add(where + ': only Occupant can select a property', target);
    const info = person ? {units: ['UNITLESS'], aliases: {}, unit_source: 'spo-voc'} : classes[ch.sensor_type];
    if (!info) add(`${where}: ${ch.sensor_type || '(empty)'} is not a Brick sensor class`, target);
    else if (!unitParts(ch.unit).local) add(`${where}: unit is required`, target);
    else {
      // as spo.vocabulary.check_unit: trimmed, a full QUDT IRI is its local
      // name, and an IRI is never read as an alias
      const {local, iri} = unitParts(ch.unit);
      if (info.units.length && !info.units.includes(local) && (iri || !(local in info.aliases)))
        add(`${where}: unit ${ch.unit} is not among the units ${unitSource(info)} allows for ${ch.sensor_type} (${info.units.join(', ')}); values are never converted`, target);
      else if (!info.units.length && !qudtUnits.has(local))
        add(`${where}: ${ch.unit} is not a QUDT unit`, target);
    }
    if ((isVirtual || (info && info.needs_foi)) && !ch.feature_of_interest)
      add(`${where}: say what it is about — click Change and pick the element`, target);
    if (!person && ch.feature_of_interest && !(ents[ch.feature_of_interest] && ents[ch.feature_of_interest].foi))
      add(`${where}: ${ch.feature_of_interest} is not a room, element or the site of this IFC`, target);
    if (isVirtual && 'accuracy' in ch) add(where + ': virtual channels do not accept accuracy', target);
    if (person && record.schema_version !== RECORD_LATEST)
      add(where + ': Occupant requires sensor-placement-input-2.4', target);
    if (ch.accuracy && !(Number(ch.accuracy.value) > 0)) add(`${where}: accuracy must be a positive number`, target);
    if (ch.timeseries) {
      if ((!requireAbsolutePaths && !ch.timeseries.path) || !ch.timeseries.column) add(`${where}: readings need a file and a column`, target);
      if (requireAbsolutePaths && !absoluteReadingsPath(ch.timeseries.path || ''))
        add(`${where}: enter the full path in Readings file to link this channel to its table`, target);
    }
  };
  (record.devices || []).forEach((d, i) => {
    const sensorId = d.sensor_id || sensors.get(d.ifc_guid)?.sensor_id || d.ifc_guid;
    const where = `Sensor ${sensorId}`, target = {type: 'device', guid: d.ifc_guid};
    if (!sensors.has(d.ifc_guid)) add(`${where}: no IfcSensor ${d.ifc_guid} in the IFC`, target);
    if (guids.has(d.ifc_guid)) {
      const previous = guids.get(d.ifc_guid);
      if (previous !== sensorId) add(`${where}: one IfcSensor ${d.ifc_guid} cannot use two sensor_ids: ${previous} and ${sensorId}`, target);
      else add(`${where}: described twice`, target);
    } else guids.set(d.ifc_guid, sensorId);
    ids.push(sensorId);
    checkInstallation(d.installation || {}, where, target, add, dateRe);
    // the IFC's own point wins; a measured one is checked only where it is used
    if (d.position?.point && !sensors.get(d.ifc_guid)?.point) checkPosition(d.position, where, target, add, known);
    // a measured position alone is a valid entry (record 2.2): where it hangs
    // can be known before what it measures
    if (!(d.channels || []).length && !d.position?.point) add(`${where}: add at least one quantity`, target);
    (d.channels || []).forEach((ch, j) => chk(ch, `${where} · ${ch.sensor_type || 'quantity ' + (j + 1)}`, target, false));
  });
  (record.placed_devices || []).forEach((p, i) => {
    const where = `Sensor ${p.sensor_id || i + 1} (placed)`, target = {type: 'placed', index: i};
    if (!p.sensor_id) add(`${where}: give it a name (sensor_id)`, target); ids.push(p.sensor_id);
    checkInstallation(p.installation || {}, where, target, add, dateRe);
    checkPosition(p.position, where, target, add, known);
    if (!(p.channels || []).length) add(`${where}: add at least one quantity`, target);
    (p.channels || []).forEach((ch, j) => chk(ch, `${where} · ${ch.sensor_type || 'quantity ' + (j + 1)}`, target, false));
  });
  const reporting = new Map();
  const virtualIds = new Set();   // record 2.3: repeated entries are periods of one sensor
  (record.virtual_sensors || []).forEach((v, i) => {
    const where = `Virtual sensor ${v.sensor_id || i + 1}`, target = {type: 'virtual', index: i};
    if (!v.sensor_id) add(`${where}: give it a name (sensor_id)`, target);
    else if (!virtualIds.has(v.sensor_id)) { virtualIds.add(v.sensor_id); ids.push(v.sensor_id); }
    if (needsStart(record, v) && !v.installation?.valid_from)
      add(where + ': each period needs a start date', target);
    if (v.installation) checkInstallation(v.installation, where, target, add, dateRe);
    if (!(v.channels || []).length) add(`${where}: add at least one quantity`, target);
    const props = new Set();
    for (const ch of v.channels || []) {
      const person = ch.sensor_type === 'Occupant';
      if (reporting.has(v.sensor_id) && reporting.get(v.sensor_id) !== person)
        add(where + ': use separate IDs for occupants and other sensors', target);
      reporting.set(v.sensor_id, person);
      if (person && ch.observes && props.has(ch.observes))
        add(where + ': duplicate self-report property ' + ch.observes, target);
      props.add(ch.observes);
    }
    (v.channels || []).forEach((ch, j) => chk(ch, `${where} · ${ch.sensor_type || 'quantity ' + (j + 1)}`, target, true));
  });
  // IFC sensors nobody described still take their default id
  for (const s of sensors.values()) if (!(record.devices || []).some(d => d.ifc_guid === s.guid)) ids.push(s.sensor_id);
  const dup = [...new Set(ids.filter((x, i) => x && ids.indexOf(x) !== i))];
  if (dup.length) add(`sensor_id used more than once: ${dup.join(', ')}`);
  const bySlug = {};
  for (const x of new Set(ids.filter(Boolean))) (bySlug[slugify(x)] ||= []).push(x);
  for (const group of Object.values(bySlug)) if (group.length > 1)
    add(`sensor_ids that become the same graph id: ${group.join(', ')}`);
  return out;
}
export function checkRecord(record, data) { return checkItems(record, data).map(p => p.text); }

function download(record) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2) + '\n'], {type: 'application/json'}));
  const a = document.createElement('a'); a.href = url; a.download = 'installation-record.json'; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ================================================================== */
export function render({model, el: root, standalone = false}) {
  root.replaceChildren();
  root.append(h('style', {text: CSS}));
  const data = model.get('payload');
  const classes = data.brick_classes || {}, ents = data.entities || {};
  const sensors = data.sensors || [], sensorBy = new Map(sensors.map(s => [s.guid, s]));
  const storeys = data.storeys || [], storeyBy = new Map(storeys.map(s => [s.guid, s]));
  const site = data.site;
  const bldg = Object.entries(ents).filter(([, e]) => e.kind === 'bldg' && e.foi).map(([guid, e]) => ({guid, name: e.name}))[0] || null;
  let record = model.get('record');
  const selectedFiles = new WeakMap();
  let hadVirtual = 'virtual_sensors' in record;
  record.devices ||= []; record.virtual_sensors ||= [];
  // what leaves the form: an optional list the record never had stays absent
  const outRecord = () => { const o = JSON.parse(JSON.stringify(record));
    if (!hadVirtual && !o.virtual_sensors.length) delete o.virtual_sensors;
    for (const d of o.devices) if (d.position && !d.position.point) delete d.position;
    return o; };
  let lastSent = JSON.stringify(record);
  // the whole building first (26 Sep 2026); a storey tab looks inside
  const ui = {sel: null, open: 0, storey: 'ALL', mode: '3d',
              cut: 1.2, cutOn: false, pick: null, hidden: new Set(['space']), layersOpen: false, search: '', searchPick: null,
              moving: null};                       // the placed sensor whose arrows are shown

  /* ---- record helpers ---- */
  const deviceOf = guid => record.devices.find(d => d.ifc_guid === guid);
  const described = d => !!d && (d.channels || []).some(c => c.sensor_type && c.unit);
  const sensorName = s => 'Sensor ' + (deviceOf(s.guid)?.sensor_id || s.sensor_id);
  // a model with no rooms cannot place a sensor in or out of one (LA48)
  const NO_ROOMS = 'location undecided — the model has no rooms';
  const where = s => s.outdoors ? 'Outdoors' :
    [s.room && ents[s.room] ? ents[s.room].name : null, s.storey && storeyBy.get(s.storey)?.name].filter(Boolean).join(' · ') ||
    (data.has_rooms === false ? NO_ROOMS : 'no room');
  // sensors the IFC does not model, placed by measurement (record 2.1)
  const placed = () => record.placed_devices || [];
  const placedDone = p => !!p.position?.point && (p.channels || []).some(c => c.sensor_type && c.unit);
  /* what is placed by measurement, by key: 'p:i' a placed device; a GlobalId
     an IFC sensor the IFC gives no point, whose record entry may carry one
     (record 2.2 — the IFC's point, when it has one, is never replaced) */
  const noIfcPoint = guid => { const s = sensorBy.get(guid); return !!s && !s.point; };
  const measuredOf = key => !key || key.startsWith('v:') ? null
    : key.startsWith('p:') ? placed()[+key.slice(2)] || null
    : noIfcPoint(key) ? deviceOf(key) || null : null;
  const measuredKeys = () => [...placed().map((p, i) => 'p:' + i),
    ...record.devices.filter(d => noIfcPoint(d.ifc_guid)).map(d => d.ifc_guid)];
  const storeyAt = z => { let st = null; for (const s of storeys) if (s.elevation <= z + 0.05) st = s.guid; return st; };
  const placedWhere = p => {
    if (!p.position?.point) return 'not placed yet';
    const room = scene3d?.roomAt(p.position.point), st = storeyAt(p.position.point[2]);
    const none = data.has_rooms === false ? NO_ROOMS : 'outside the rooms';
    if (scene3d && !room) return none;
    return [room && ents[room]?.name, st && storeyBy.get(st)?.name].filter(Boolean).join(' · ') || none;
  };
  // the side of the face each axis is measured from: -1, +1, or 0 (not yet)
  const sideOf = (p, a) => scene3d ? scene3d.sideOf(p, a) : 0;
  function save() { lastSent = JSON.stringify(outRecord()); model.set('record', JSON.parse(lastSent)); model.save_changes(); refresh(); }
  function edit(fn) { fn(); save(); }
  model.on('change:record', () => {
    const inc = model.get('record'), s = JSON.stringify(inc);
    if (s === lastSent) return;
    hadVirtual = 'virtual_sensors' in inc; scene3d?.closeEditor();
    record = inc; record.devices ||= []; record.virtual_sensors ||= []; lastSent = s; refresh();
  });
  /* open a saved record (26 Sep 2026): the JSON downloaded before, or
     written by hand, is read back to go on editing. Only a record of this
     building is taken; the form then checks it like before a download. */
  const opener = h('input', {type: 'file', accept: '.json,application/json', style: 'display:none'});
  const hasContent = r => (r.devices || []).length + (r.placed_devices || []).length + (r.virtual_sensors || []).length > 0;
  function refuse(title, text) {
    modal?.remove();
    modal = h('div', {class: 'spo-modal'}, h('div', {class: 'box'}, h('h2', {text: title}), h('span', {class: 'dim', text}),
      h('div', {class: 'acts'}, h('button', {class: 'spo-primary', text: 'Close', onclick: () => { modal.remove(); modal = null; }}))));
    frame.append(modal);
  }
  function openRecord(text, fileName) {
    let inc;
    try { inc = JSON.parse(text); } catch (err) { return refuse('Not a JSON file', `${fileName}: ${err.message}`); }
    if (!inc || typeof inc !== 'object' || Array.isArray(inc) || !RECORD_VERSIONS.includes(inc.schema_version))
      return refuse('Not an installation record', `${fileName} has no schema_version ${RECORD_VERSIONS.join(' or ')}.`);
    if (inc.ifc_project !== data.project)
      return refuse('A record of another building',
        `${fileName} was written for IfcProject ${inc.ifc_project}; this model is ${data.project} (${data.label}). It is not opened, so it cannot be applied to the wrong building.`);
    if (hasContent(record) && JSON.stringify(outRecord()) !== JSON.stringify(inc) &&
        !window.confirm(`Replace what is in the form with ${fileName}?`)) return;
    scene3d?.closeEditor();
    hadVirtual = 'virtual_sensors' in inc;
    record = inc; record.devices ||= []; record.virtual_sensors ||= [];
    ui.sel = null; ui.moving = null; ui.pick = null; ui.open = 0;
    if (!standalone) model.send({type: 'record-opened'});
    save();
    check(false);                              // what is still missing, with "Go to"
  }
  opener.addEventListener('change', () => {
    const f = opener.files && opener.files[0]; if (!f) return;
    f.text().then(t => openRecord(t, f.name)); opener.value = '';
  });
  // no unit is preselected: the provider states the unit the export is in
  const freshChannel = (cls = '', foi = null) => ({sensor_type: cls, unit: '',
    feature_of_interest: foi, timeseries: null, notes: null});

  /* ---- skeleton ---- */
  const frame = h('div', {class: 'spo', style: standalone ? 'height:100vh' : 'height:760px'});
  root.append(frame);
  frame.append(opener);
  const pill = h('span', {class: 'spo-pill'});
  const actionIcon = path => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('class', 'spo-btn-icon'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    s.innerHTML = `<path d="${path}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>`; return s; };
  const hdr = h('header', {class: 'spo-hdr'},
    h('div', {class: 'spo-brand'},
      (() => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        s.setAttribute('width', '28'); s.setAttribute('height', '28'); s.setAttribute('viewBox', '0 0 28 28'); s.setAttribute('aria-hidden', 'true');
        s.innerHTML = '<path d="M4 13 L14 5 L24 13 V24 H4 Z" fill="none" stroke="#5aa9e6" stroke-width="1.8" stroke-linejoin="round"/><circle cx="14" cy="17" r="2.6" fill="#5aa9e6"/>';
        return s; })(),
      h('div', {style: 'min-width:0;display:flex;flex-direction:column'},
        h('span', {class: 't', text: 'Installation record'}),
        h('span', {class: 's', text: `${data.label} · IfcProject ${data.project}`}))),
    h('div', {class: 'spo-hdr-actions'}, pill,
      h('button', {class: 'spo-hbtn spo-open', 'aria-label': 'Open record', title: 'Continue an installation record (JSON) you saved before', onclick: () => opener.click()},
        actionIcon('M3 19V6a2 2 0 0 1 2-2h5l2 2h10a2 2 0 0 1 2 2v2H7a2 2 0 0 0-2 2l-2 9Zm0 0 3-9h15l-3 9H3Z'), h('span', {class: 'spo-btn-label', text: 'Open record'})),
      h('button', {class: 'spo-hbtn spo-check', 'aria-label': 'Check', onclick: () => check(false)},
        actionIcon('M4 12l5 5L20 6'), h('span', {class: 'spo-btn-label', text: 'Check'})),
      h('button', {class: 'spo-primary spo-download', 'aria-label': 'Download record', title: 'Check the record, then save it as JSON', onclick: () => check(true)},
        actionIcon('M12 3v12m-4-4 4 4 4-4M4 18v3h16v-3'), h('span', {class: 'spo-btn-label', text: 'Download record'}))));
  const side = h('aside', {class: 'spo-side'});
  const view = h('div', {class: 'spo-view'});
  const insp = h('aside', {class: 'spo-insp', 'aria-live': 'polite'});
  frame.append(hdr, h('div', {class: 'spo-main'}, side, view, insp));
  const tip = h('div', {class: 'spo-tip'}); view.append(tip);

  /* ---- left: the to-do list ---- */
  const sensorHelp = h('details', {class: 'spo-more'},
    h('summary', {text: 'Which sensor should I add?'}),
    h('div', {class: 'dim'}, h('b', {text: 'Sensor not in the IFC'}),
      h('div', {text: 'Add a device missing from the model. Use distances measured on site to place it.'})),
    h('div', {class: 'dim'}, h('b', {text: 'Virtual sensor'}),
      h('div', {text: VIRTUAL_SENSOR_HINT})));

  function renderSide() {
    const total = sensors.length, done = sensors.filter(s => described(deviceOf(s.guid))).length;
    const full = `${done} of ${total} sensors described`; pill.title = full;
    pill.replaceChildren(h('span', {class: 'spo-dot', style: `background:${done === total ? '#5aa9e6' : '#e6d75a'}`}), h('span', {text: `${done}/${total}`}));
    const row = (key, title, sub, todo, man = false) => h('button', {
      class: 'spo-row' + (ui.sel === key ? ' sel' : ''), onclick: () => select(key)},
      h('span', {class: 'ring' + (todo ? ' todo' : '') + (man ? ' man' : '')}),
      h('span', {class: 'txt'}, h('b', {text: title}), h('span', {text: sub})));
    const todo = sensors.filter(s => !described(deviceOf(s.guid)));
    const doneL = sensors.filter(s => described(deviceOf(s.guid)));
    const groups = [];
    if (todo.length) groups.push(['Needs information', todo.map(s => row(s.guid, sensorName(s), where(s) + ' · nothing entered yet', true))]);
    if (doneL.length) groups.push(['Done', doneL.map(s => row(s.guid, sensorName(s),
      where(s) + ' · ' + deviceOf(s.guid).channels.length + (deviceOf(s.guid).channels.length === 1 ? ' quantity' : ' quantities'), false))]);
    if (placed().length) groups.push(['Placed by measurement', placed().map((p, i) =>
      row('p:' + i, p.sensor_id || 'New sensor', placedWhere(p), !placedDone(p), true))]);
    if (record.virtual_sensors.length) groups.push(['Virtual sensors', record.virtual_sensors.map((v, i) =>
      row('v:' + i, v.sensor_id || 'New virtual sensor', aboutText(v.channels[0]?.feature_of_interest), !v.channels.length || v.channels.some(c => !c.sensor_type || !c.unit || (c.sensor_type === 'Occupant' && !c.observes))))]);
    side.replaceChildren(
      h('div', {class: 'top'}, h('b', {style: 'font-size:14px', text: 'Sensors to describe'}),
        h('div', {class: 'spo-bar'}, h('i', {style: `width:${total ? Math.round(100 * done / total) : 0}%`})),
        h('span', {class: 'dim', style: 'font-size:12px', text: `${done} of ${total} done · click one here or in the view`})),
      h('div', {class: 'spo-list'}, groups.map(([name, rows]) => h('div', {}, h('div', {class: 'spo-grp-h', text: name}), rows))),
      h('div', {class: 'bottom'},
        h('button', {class: 'spo-wide', text: '+ Sensor not in the IFC', onclick: addPlaced}),
        h('button', {class: 'spo-wide', text: '+ Virtual sensor', onclick: addVirtual}),
        sensorHelp));
  }

  /* ---- right: the step-by-step form ---- */
  function aboutText(guid) {
    if (!guid) return 'not chosen yet';
    const e = ents[guid];
    if (!e) return guid;
    if (e.kind === 'site') return 'Outdoors — the site';
    return `${KIND_WORD[e.kind] || e.kind} ${e.name}`;
  }
  function defaultFeature(key) {
    const sensor = sensorBy.get(key);
    if (sensor?.outdoors) return site?.guid;
    const point = measuredOf(key)?.position?.point;
    return sensor?.room || (point && scene3d?.roomAt(point));
  }
  function effectiveFeature(channel, key) {
    if (!channel) return null;
    if (channel.feature_of_interest) return channel.feature_of_interest;
    const info = classes[channel.sensor_type];
    if (key.startsWith('v:') || !info?.registered || info.needs_foi) return null;
    return defaultFeature(key);
  }
  // Mark export requirements without blocking edits to an unfinished draft.
  function caption(label, required, control) {
    if (required == null) return label;
    if (required && control) control.setAttribute('aria-required', 'true');
    return h('span', {}, label, required
      ? h('span', {class: 'spo-required', title: 'Required for export', 'aria-hidden': 'true', text: ' *'})
      : ' (optional)');
  }
  function field(label, value, onchange, opts = {}) {
    const input = h('input', {value: value ?? '', placeholder: opts.placeholder, type: opts.type || 'text',
      step: opts.step, list: opts.list, pattern: opts.pattern, 'aria-label': label});
    input.addEventListener('change', () => onchange(input.value.trim()));
    return h('label', {class: 'spo-f'}, caption(opts.caption || label, opts.required, input), input);
  }
  function dateField(label, value, onchange, required = false) {
    const raw = value || '';
    const match = /^(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$/.exec(raw);
    const date = h('input', {type: 'date', value: match?.[1] || '', 'aria-label': label});
    const withTime = h('input', {type: 'checkbox', 'aria-label': `Specify time for ${label}`});
    withTime.checked = Boolean(match?.[2]);
    const time = h('input', {type: 'time', step: '60', value: match?.[2] || '00:00',
      'aria-label': `Time for ${label}`});
    time.hidden = !withTime.checked;
    const commit = () => {
      if (!date.value || (withTime.checked && !time.value)) return;
      const next = date.value + (withTime.checked ? `T${time.value}` : '');
      if (next !== raw) onchange(next);
    };
    date.addEventListener('change', () => {
      if (!date.value) onchange('');
      else commit();
    });
    withTime.addEventListener('change', () => { time.hidden = !withTime.checked; commit(); });
    time.addEventListener('change', commit);
    return h('div', {class: 'spo-f'}, h('label', {}, caption(label, required, date), date),
      h('label', {class: 'spo-date-time'}, withTime, 'Specify time'), time,
      raw && (!match || !date.value || (match[2] && !time.value))
        ? h('span', {class: 'spo-sub', text: `Invalid saved value: ${raw}. Choose a date to replace it.`}) : null);
  }
  function unitField(ch, onchange) {
    const info = classes[ch.sensor_type];
    if (info && info.units.length) {
      const opts = [...info.units.map(u => h('option', {value: u, text: u})),
        ...Object.entries(info.aliases).map(([a, u]) => h('option', {value: a, text: `${a} (= ${u})`}))];
      const sel = h('select', {'aria-label': 'Unit'}, opts);
      if (!info.units.includes(ch.unit) && !(ch.unit in info.aliases))
        sel.prepend(h('option', {value: ch.unit || '', text: ch.unit ? ch.unit + ' (not allowed)' : 'choose'}));
      sel.value = ch.unit || '';
      sel.addEventListener('change', () => onchange(sel.value));
      return h('label', {class: 'spo-f'}, caption('Unit', true, sel), sel);
    }
    // no allowed units known for this class: any QUDT unit, checked on save
    return field('Unit', ch.unit, onchange, {required: true, list: qudtList.id, placeholder: 'type to search, e.g. PA'});
  }
  const reports = data.occupant_reports || {};
  const brickOptions = Object.entries(classes).map(([key, info]) => ({
    key, label: info.label || key, search: [key, info.label, info.quantity].join(' ').toLowerCase()
  }));
  const occupantOption = {key: 'Occupant', label: 'Occupant', search: 'occupant'};
  const qudtList = h('datalist', {id: 'spo-qudt-' + Math.random().toString(36).slice(2)},
    (data.qudt_units || []).map(u => h('option', {value: u})));
  frame.append(qudtList);

  function sensorField(value, virtual, onchange) {
    const label = 'Sensor type';
    const options = virtual ? [occupantOption, ...brickOptions] : brickOptions;
    const display = key => classes[key]?.label || key;
    const id = 'spo-brick-' + Math.random().toString(36).slice(2);
    const input = h('input', {id: id + '-input', value: display(value) ?? '', placeholder: 'Search quantity or sensor',
      autocomplete: 'off', role: 'combobox', 'aria-label': label, 'aria-autocomplete': 'list',
      'aria-expanded': 'false', 'aria-controls': id});
    const list = h('div', {id, class: 'spo-quantity-options', role: 'listbox', 'aria-label': label, hidden: true, tabindex: '-1'});
    const toggle = h('button', {type: 'button', class: 'spo-quantity-toggle', tabindex: '-1',
      'aria-label': 'Show sensor types', 'aria-controls': id, 'aria-expanded': 'false', text: '▾'});
    const combo = h('div', {class: 'spo-quantity'}, input, toggle, list);
    let matches = [], active = -1, saved = value ?? '';
    const show = open => {
      list.hidden = !open;
      input.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-expanded', String(open));
      if (!open) input.removeAttribute('aria-activedescendant');
    };
    const choose = (next, keepFocus = false) => {
      input.value = display(next);
      show(false);
      if (next === saved) return;
      saved = next;
      onchange(next);
      if (keepFocus) insp.querySelector('.spo-quantity input')?.focus({preventScroll: true});
    };
    const fill = (query = '') => {
      matches = options.filter(option => option.search.includes(query.trim().toLowerCase()));
      active = -1;
      input.removeAttribute('aria-activedescendant');
      list.replaceChildren(...matches.map(({key, label}, i) => h('div', {
        id: `${id}-${i}`, class: 'spo-quantity-option', role: 'option', 'aria-selected': 'false',
        text: label, title: key, onclick: () => choose(key, true)})));
      if (!matches.length) list.append(h('div', {class: 'spo-quantity-empty', text: 'No matching sensor types'}));
      list.scrollTop = 0;
      show(true);
    };
    const typedKey = () => {
      const typed = input.value.trim();
      if (typed === display(saved)) return saved;
      if (!typed) return '';
      return options.find(o => o.key === typed || o.label.toLowerCase() === typed.toLowerCase())?.key ?? saved;
    };
    input.addEventListener('click', () => { if (list.hidden) { input.select(); fill(); } });
    input.addEventListener('input', () => fill(input.value));
    toggle.addEventListener('mousedown', e => e.preventDefault());
    toggle.addEventListener('click', () => {
      input.focus();
      if (list.hidden) fill();
      else show(false);
    });
    // Retain input focus when choosing an option. The scrollbar keeps its native behavior.
    list.addEventListener('mousedown', e => { if (e.target !== list) e.preventDefault(); });
    combo.addEventListener('focusout', e => {
      if (!combo.contains(e.relatedTarget)) choose(typedKey());
    });
    combo.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !list.hidden) {
        e.preventDefault();
        e.stopPropagation();
        show(false);
      } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        e.stopPropagation();
        if (list.hidden) fill();
        if (!matches.length) return;
        list.children[active]?.setAttribute('aria-selected', 'false');
        active = e.key === 'ArrowDown' ? Math.min(active + 1, matches.length - 1)
          : active === -1 ? matches.length - 1 : Math.max(0, active - 1);
        const option = list.children[active];
        option.setAttribute('aria-selected', 'true');
        input.setAttribute('aria-activedescendant', option.id);
        option.scrollIntoView({block: 'nearest'});
      } else if (e.key === 'Enter' && !list.hidden) {
        e.preventDefault();
        e.stopPropagation();
        choose(active === -1 ? typedKey() : matches[active].key, true);
      }
    });
    return h('div', {class: 'spo-f'}, h('label', {for: input.id}, caption(label, true, input)), combo);
  }

  function channelCard(owner, ch, j, ctx) {
    if (ui.open !== j) {
      const dotC = [0x5aa9e6, 0xf0a35e, 0xe6d75a, 0x3adbc0][j % 4];
      return h('button', {class: 'spo-chrow', onclick: () => { ui.open = j; renderInsp(); scene3d?.applyVisibility(); }},
        h('span', {class: 'spo-dot', style: `background:${hex(dotC)}`}),
        h('span', {class: 'c', text: reports[ch.observes] || ch.sensor_type || 'New quantity'}),
        h('span', {class: 'm', text: [ch.unit, ch.timeseries?.column].filter(Boolean).join(' · ') || 'not filled'}));
    }
    const needsFeature = ctx.virtual || !!classes[ch.sensor_type]?.needs_foi;
    const feature = effectiveFeature(ch, ctx.key);
    const about = feature
      ? h('span', {class: 'v', text: aboutText(feature) + (ch.feature_of_interest ? '' : ' (automatic)')})
      : h('span', {class: 'v need', text: needsFeature ? 'Choose an element' : 'Not specified'});
    const ts = ch.timeseries || {};
    const setTs = (k, v) => edit(() => {
      ch.timeseries ||= {path: '', column: ''}; ch.timeseries[k] = nullable(v);
      if (k === 'path') {
        if (selectedFiles.get(ch)?.name !== v.split(/[\\/]/).pop()) selectedFiles.delete(ch);
        if (/\.csv$/i.test(v)) ch.timeseries.sheet = null;
      }
      if (!ch.timeseries.path && !ch.timeseries.column) ch.timeseries = null;
    });
    const fileMeta = selectedFiles.get(ch);
    const picker = h('input', {type: 'file', accept: '.csv,.xlsx', 'aria-label': 'Choose readings file', style: 'display:none'});
    const fileError = h('span', {class: 'spo-sub'});
    picker.addEventListener('change', async () => {
      const file = picker.files?.[0];
      if (!file) return;
      try {
        const sheets = /\.xlsx$/i.test(file.name) ? await xlsxSheets(file)
          : /\.csv$/i.test(file.name) ? {'': csvHeaders(await file.text())}
          : (() => { throw new Error('Choose a CSV or XLSX file'); })();
        selectedFiles.set(ch, {name: file.name, sheets});
        edit(() => {
          ch.timeseries ||= {path: '', column: ''};
          if (ch.timeseries.path?.split(/[\\/]/).pop() !== file.name) ch.timeseries.path = '';
          if (!((ch.timeseries.sheet || '') in sheets)) ch.timeseries.sheet = null;
          if (!sheets[ch.timeseries.sheet || '']?.includes(ch.timeseries.column)) ch.timeseries.column = '';
          if (!sheets[ch.timeseries.sheet || '']?.includes(ch.timeseries.timestamp_column)) ch.timeseries.timestamp_column = null;
        });
      } catch (err) { fileError.textContent = err.message; }
    });
    const linked = Boolean(ch.timeseries);
    const csv = /\.csv$/i.test(fileMeta?.name || ts.path || '');
    const sheetNames = fileMeta ? Object.keys(fileMeta.sheets).filter(Boolean) : [];
    const sheetField = sheetNames.length ? (() => {
      const select = h('select', {'aria-label': 'Sheet (xlsx)'},
        h('option', {value: '', text: 'Choose a worksheet'}),
        sheetNames.map(name => h('option', {value: name, text: name})));
      select.value = ts.sheet || '';
      select.addEventListener('change', () => edit(() => {
        ch.timeseries.sheet = nullable(select.value);
        ch.timeseries.column = '';
        ch.timeseries.timestamp_column = null;
      }));
      return h('label', {class: 'spo-f'}, caption('Sheet', false, select), select);
    })() : field('Sheet (xlsx)', ts.sheet, v => setTs('sheet', v), {required: csv ? null : false, caption: 'Sheet'});
    if (csv) {
      const input = sheetField.querySelector('input, select');
      input.disabled = true;
      input.value = '';
      input.placeholder = 'Not applicable';
      input.title = 'CSV files have no worksheets';
    }
    const columns = fileMeta?.sheets[ts.sheet || ''] || [];
    const chooseColumn = (label, value, onchange, required, placeholder) => columns.length ? (() => {
      const select = h('select', {'aria-label': label},
        h('option', {value: '', text: placeholder || 'Choose a column'}),
        columns.map(name => h('option', {value: name, text: name})));
      select.value = value || '';
      select.addEventListener('change', () => onchange(select.value));
      return h('label', {class: 'spo-f'}, caption(label, required, select), select);
    })() : field(label, value, onchange, {placeholder, required});
    const columnField = chooseColumn('Column', ts.column, v => setTs('column', v), linked);
    const person = ctx.virtual && ch.sensor_type === 'Occupant';
    const lockedPerson = person && owner.channels.length > 1;
    const cls = sensorField(ch.sensor_type, ctx.virtual && (person || owner.channels.length === 1), v => edit(() => {
      ch.sensor_type = v;
      if (v === 'Occupant') {
        record.schema_version = RECORD_LATEST;
        ch.observes = '';
        ch.unit = 'UNITLESS';
        ch.feature_of_interest = 'Self';
        return;
      }
      if (person) {
        delete ch.observes;
        ch.feature_of_interest = null;
        ch.unit = '';
      }
      const info = classes[v];
      if (info && info.units.length && !info.units.includes(ch.unit) && !(ch.unit in info.aliases)) ch.unit = '';
    }));
    const fixed = (label, value) => h('label', {class: 'spo-f'}, label,
      h('input', {'aria-label': label, readonly: true, value, title: value}));
    const property = 'Observable property';
    const observable = person ? h('label', {class: 'spo-f'}, caption(property, true),
      h('select', {'aria-label': property, 'aria-required': 'true', onchange: e => edit(() => { ch.observes = e.target.value; })},
        h('option', {value: '', text: 'Choose property'}),
        Object.entries(reports).map(([value, text]) =>
          h('option', {value, text, selected: ch.observes === value,
            disabled: owner.channels.some(other => other !== ch && other.observes === value)}))))
      : fixed(property, classes[ch.sensor_type]?.quantity || (ch.sensor_type ? 'Unspecified' : ''));
    return h('div', {class: 'spo-card'}, lockedPerson ? fixed('Sensor type', 'Occupant') : cls,
      h('div', {class: 'spo-grid21 spo-quantity-unit'}, observable,
        person ? fixed('Unit', 'UNITLESS') : unitField(ch, v => edit(() => { ch.unit = v; }))),
      person ? h('div', {class: 'spo-about'}, h('span', {class: 'dim', text: 'About'}),
        h('span', {class: 'v', text: 'Self'})) :
      h('div', {class: 'spo-about'}, h('span', {class: 'dim'}, caption('About', needsFeature ? true : feature ? null : false)), about,
        h('button', {class: 'spo-small', text: 'Change', onclick: () => startPick({owner: ctx.key, ch: j})}),
        ch.feature_of_interest && !needsFeature ? h('button', {class: 'spo-small', text: 'Automatic',
          onclick: () => edit(() => { ch.feature_of_interest = null; })}) : null),
      h('details', {class: 'spo-more'}, h('summary', {text: ctx.virtual ? 'Notes (optional)' : 'Accuracy and notes (optional)'}),
        h('div', {style: 'display:flex;flex-direction:column;gap:8px'},
          ctx.virtual ? null : h('div', {class: 'spo-grid2'},
            field('Accuracy ±', ch.accuracy?.value ?? '', v => edit(() => {
              ch.accuracy = v === '' ? null : {value: Number(v), unit: ch.accuracy?.unit ?? null}; }), {type: 'number', step: 'any'}),
            field('Accuracy unit', ch.accuracy?.unit ?? '', v => edit(() => {
              if (ch.accuracy) ch.accuracy.unit = nullable(v); }), {placeholder: 'same as unit'})),
          field('Notes', ch.notes, v => edit(() => { ch.notes = nullable(v); })),
          h('a', {text: 'Remove this quantity', onclick: () => edit(() => { owner.channels.splice(j, 1); ui.open = 0; })}))),
      h('section', {class: 'spo-step spo-source'},
        h('b', {text: 'Where are the readings stored?'}),
        h('div', {class: 'spo-grid21'},
          h('div', {}, field('Readings file', ts.path, v => setTs('path', v), {required: linked, placeholder: 'Full path to the readings file'}),
            picker, h('button', {class: 'spo-small', type: 'button', text: 'Choose file…', onclick: () => picker.click()}), fileError),
          sheetField),
        fileMeta ? h('span', {class: 'spo-sub', text: 'File selection reads sheets and columns. Enter or update the full path in Readings file to link the channel to this table.'}) : null,
        h('div', {class: 'spo-grid2'}, columnField,
          chooseColumn('Timestamp column', ts.timestamp_column, v => setTs('timestamp_column', v), false, 'Auto-detect'))));
  }

  function renderInsp() {
    insp.replaceChildren();
    if (!ui.sel) {
      insp.append(h('h2', {text: 'Pick a sensor'}),
        h('div', {class: 'spo-sub', text: 'Click a sensor in the list or a blue dot in the view. Its position, room and nearby windows come from the IFC — you only say what it measures and where the readings are.'}),
        h('div', {class: 'spo-empty'},
          h('b', {style: 'color:var(--fg2)', text: 'Three steps'}),
          h('span', {text: '1 · Pick a sensor'}), h('span', {text: '2 · Say what it measures and where the readings are'}),
          h('span', {text: '3 · Download record (it is checked first)'})),
        // what the IFC does not have can be added here too (26 Sep 2026)
        h('div', {class: 'spo-empty'},
          h('b', {style: 'color:var(--fg2)', text: 'A sensor missing from the model?'}),
          h('span', {text: 'A device installed on site but not in the IFC: add it and place it in the view by the distances you measured.'}),
          h('button', {class: 'spo-primary', text: '+ Sensor not in the IFC', onclick: addPlaced}),
          h('span', {text: VIRTUAL_SENSOR_HINT}),
          h('button', {class: 'spo-ghost', text: '+ Virtual sensor', onclick: addVirtual})));
      return;
    }
    if (ui.sel.startsWith('v:')) return renderVirtual(+ui.sel.slice(2));
    if (ui.sel.startsWith('p:')) return renderPlaced(+ui.sel.slice(2));
    const s = sensorBy.get(ui.sel), d = deviceOf(s.guid);
    const ctx = {key: s.guid, virtual: false};
    const kindWord = (s.predefined_type || '').toLowerCase().replace('sensor', ' sensor').trim() || 'sensor';
    insp.append(h('div', {style: 'display:flex;flex-direction:column;gap:4px'},
      h('h2', {text: sensorName(s)}),
      h('span', {class: 'spo-sub', text: `${where(s)} · ${kindWord} in the IFC` +
        (s.point ? '' : d?.position?.point ? ' · position measured on site' : ' · no position in the IFC')})));
    if (!d) {
      insp.append(h('div', {class: 'spo-empty'},
        h('span', {text: 'Nothing entered for this sensor yet.'}),
        h('button', {class: 'spo-primary', text: 'Describe this sensor', onclick: () => edit(() => {
          record.devices.push({ifc_guid: s.guid, sensor_id: s.sensor_id, device_model: null, installed_by: null, notes: null,
            installation: {valid_from: null, valid_to: null}, channels: [freshChannel(s.brick_class || '')]});
          ui.open = 0; })})));
      insp.append(footer(s));
      return;
    }
    d.installation ||= {};
    // record 2.2: the IFC gives it no point, so it may be measured on site;
    // a point the IFC gives is never replaced
    let whereIt = null;
    if (!s.point) {
      d.position ||= {point: null, measurements: []};
      whereIt = whereStep(d, s.guid, '2 · Where is it? (optional)',
        d.position.point ? null : h('span', {class: 'spo-sub', text: 'The IFC places it in its room but gives no point. Measure it on site to get distances to windows, walls and floor.'}),
        d.position.point ? h('a', {text: 'Remove the measured position', onclick: () => edit(() => {
          delete d.position; if (ui.moving === s.guid) ui.moving = null; })}) : null);
    } else if (d.position) {
      whereIt = h('div', {class: 'spo-step'}, h('b', {text: 'Position'}),
        h('span', {class: 'spo-sub', text: 'The IFC now gives this sensor a position, so the one measured in this record is ignored.'}),
        h('button', {class: 'spo-ghost', text: 'Remove the measured position', onclick: () => edit(() => { delete d.position; })}));
    }
    // Node.append turns null into the text "null": an IFC sensor with a point has no where-step
    insp.append(...[
      h('div', {class: 'spo-step'}, h('b', {text: '1 · When was it installed here?'}),
        h('div', {class: 'spo-grid2'},
          dateField('From', d.installation.valid_from, v => edit(() => { d.installation.valid_from = nullable(v); })),
          dateField('Until', d.installation.valid_to, v => edit(() => { d.installation.valid_to = nullable(v); }))),
        h('details', {class: 'spo-more'}, h('summary', {text: 'Name, model, installer and notes (optional)'}),
          h('div', {class: 'spo-grid2'},
            field('sensor_id', d.sensor_id, v => edit(() => { d.sensor_id = nullable(v); })),
            field('Device model', d.device_model, v => edit(() => { d.device_model = nullable(v); })),
            field('Installed by', d.installed_by, v => edit(() => { d.installed_by = nullable(v); })),
            field('Notes', d.notes, v => edit(() => { d.notes = nullable(v); }))))),
      ...(whereIt ? [whereIt] : []),
      h('div', {class: 'spo-step'}, h('b', {text: (whereIt && !s.point ? '3' : '2') + ' · What does it measure?'}),
        d.channels.map((ch, j) => channelCard(d, ch, j, ctx)),
        h('button', {class: 'spo-dashed', text: '+ Another quantity', onclick: () => edit(() => {
          d.channels.push(freshChannel()); ui.open = d.channels.length - 1; })})),
      footer(s, d)].filter(Boolean));
  }
  function footer(s, d) {
    return h('div', {class: 'spo-foot'},
      s.point ? null : h('span', {class: 'dim', style: 'font-size:12px',
        text: 'Its room comes from the IFC; a position is only needed for distances.'}),
      h('div', {class: 'acts'},
        h('button', {class: 'spo-primary', text: 'Next sensor', onclick: nextSensor}),
        d ? h('button', {class: 'spo-ghost', text: 'Clear', onclick: () => edit(() => {
          record.devices.splice(record.devices.indexOf(d), 1); })}) : null));
  }
  function addPlaced() {
    record.schema_version = RECORD_LATEST;
    record.placed_devices ||= [];
    record.placed_devices.push({sensor_id: '', device_model: null, installed_by: null, notes: null,
      installation: {valid_from: null, valid_to: null}, position: {point: null, measurements: []},
      channels: [freshChannel()]});
    ui.sel = 'p:' + (record.placed_devices.length - 1); ui.open = 0; save();
  }
  function axisText(m, a) {
    const e = ents[m.reference], what = e ? `${KIND_WORD[e.kind] || e.kind} ${e.name}` : 'a face';
    return `from ${what}`;
  }
  /* where a device measured on site is: placed_devices, and an IFC sensor
     the IFC gives no point (record 2.2) */
  function whereStep(p, key, title, intro = null, extra = null) {
    const ms = p.position.measurements, pt = p.position.point, moving = ui.moving === key;
    const axes = scene3d?.axesOf(p) || [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    const rows = [0, 1, 2].map(a => {
      const m = ms.find(m => Math.abs(V.dot(m.direction, axes[a])) > 0.99);
      const choose = h('button', {class: 'spo-x', title: 'Measure to a face you choose, extended beyond its edges',
        'aria-label': `Choose the reference face along ${'xyz'[a]}`, text: '⌖', onclick: () => startPick({refAxis: a})});
      if (!m) return h('div', {class: 'spo-mrow'}, h('span', {class: 'k', style: `color:${['#e0605a', '#6cc070', '#5aa9e6'][a]}`, text: 'xyz'[a]}),
        h('span', {class: 't need', text: 'no face along this axis — choose one'}), choose);
      const fixed = scene3d?.isFixed(p, a), pinned = scene3d?.pinned(p, a);
      const inp = h('input', {type: 'number', step: 'any', value: m.distance.toFixed(3), 'aria-label': `Distance along ${'xyz'[a]} in metres`,
        style: 'width:84px;height:30px;padding:0 6px;background:var(--panel);color:var(--fg);border:1px solid var(--edge);border-radius:6px'});
      const s = -Math.sign(V.dot(m.direction, axes[a]));
      inp.addEventListener('change', () => { if (inp.value !== '') scene3d?.setDistance(a, s, Number(inp.value)); });
      return h('div', {class: 'spo-mrow'}, h('span', {class: 'k', style: `color:${['#e0605a', '#6cc070', '#5aa9e6'][a]}`, text: 'xyz'[a]}),
        h('span', {class: 't', text: (pinned?.side ? `to the ${pinned.outer ? 'outer' : 'inner'} face of ` : fixed ? 'to the extended face of ' : '')
          + axisText(m, a).replace(/^from /, fixed ? '' : 'from ')}),
        inp, h('span', {class: 'dim', text: 'm'}), choose,
        pinned ? h('button', {class: 'spo-x', title: 'Back to the nearest face', 'aria-label': `Release the chosen face along ${'xyz'[a]}`, text: '×',
                   onclick: () => scene3d?.releaseFace(a)})
               : fixed ? null : h('button', {class: 'spo-x', title: 'Measure from the face on the other side', 'aria-label': `Other side along ${'xyz'[a]}`, text: '⇄',
                   onclick: () => scene3d?.flipSide(a)}));
    });
    return h('div', {class: 'spo-step'}, h('b', {}, title), intro,
        pt && moving ? [h('span', {class: 'spo-sub', text: 'Drag the coloured arrows in the view. The distances to the nearest faces update as you move; on a wall its distance is 0. Click a distance (here or in the view) to type what you measured on site.'}),
               ...rows,
               h('div', {class: 'spo-grid3'}, [0, 1, 2].map(a => field('xyz'[a] + ' (m)', pt[a].toFixed(3), v => {
                 if (v === '' || !Number.isFinite(+v)) return refresh();
                 const q = pt.slice(); q[a] = +v; scene3d?.movePoint(q); }, {type: 'number', step: 'any'}))),
               h('span', {class: 'spo-ok', text: placedWhere(p)}),
               h('div', {class: 'acts', style: 'display:flex;gap:6px'},
                 h('button', {class: 'spo-primary', style: 'flex:1', text: 'Confirm position', onclick: () => { ui.moving = null; refresh(); }}),
                 h('button', {class: 'spo-ghost', text: 'Click a new spot', onclick: () => startPick({place: key})}))]
        : pt ? [h('span', {class: 'spo-ok', text: `At ${pt.map(x => x.toFixed(3)).join(', ')} m · ${placedWhere(p)}`}),
               ...ms.map((m, k) => h('span', {class: 'spo-sub', text: `${m.distance.toFixed(3)} m ${axisText(m, k)}`})),
               h('button', {class: 'spo-dashed', text: 'Reposition', onclick: () => { ui.moving = key; refresh(); }})]
           : [h('span', {class: 'spo-sub', text: 'Click where it is in the view — on a wall, floor, ceiling or window. Then drag the arrows or type the distances.'}),
              h('button', {class: 'spo-primary', text: 'Place it in the view', onclick: () => startPick({place: key})})],
      extra);
  }
  function renderPlaced(i) {
    const p = placed()[i];
    if (!p) { ui.sel = null; return renderInsp(); }
    p.installation ||= {}; p.position ||= {point: null, measurements: []};
    const ctx = {key: 'p:' + i, virtual: false};
    insp.append(
      h('div', {style: 'display:flex;flex-direction:column;gap:4px'}, h('h2', {text: p.sensor_id ? 'Sensor ' + p.sensor_id : 'New sensor'}),
        h('span', {class: 'spo-sub', text: 'Not in the IFC · placed by measurement · ' + placedWhere(p)})),
      h('div', {class: 'spo-step'}, h('b', {text: '1 · Name and installation'}),
        h('div', {class: 'spo-grid2'},
          field('sensor_id', p.sensor_id, v => edit(() => { p.sensor_id = v; }), {required: true, placeholder: 'e.g. CO2_R4_2'}),
          dateField('From', p.installation.valid_from, v => edit(() => { p.installation.valid_from = nullable(v); }))),
        h('details', {class: 'spo-more'}, h('summary', {text: 'End date, model, installer and notes (optional)'}),
          h('div', {class: 'spo-grid2'},
            dateField('Until', p.installation.valid_to, v => edit(() => { p.installation.valid_to = nullable(v); })),
            field('Device model', p.device_model, v => edit(() => { p.device_model = nullable(v); })),
            field('Installed by', p.installed_by, v => edit(() => { p.installed_by = nullable(v); })),
            field('Notes', p.notes, v => edit(() => { p.notes = nullable(v); }))))),
      whereStep(p, 'p:' + i, caption('2 · Where is it?', true)),
      h('div', {class: 'spo-step'}, h('b', {text: '3 · What does it measure?'}),
        p.channels.map((ch, j) => channelCard(p, ch, j, ctx)),
        h('button', {class: 'spo-dashed', text: '+ Another quantity', onclick: () => edit(() => {
          p.channels.push(freshChannel()); ui.open = p.channels.length - 1; })})),
      h('div', {class: 'spo-foot'}, h('div', {class: 'acts'},
        h('button', {class: 'spo-primary', text: 'Done', onclick: () => { ui.sel = null; refresh(); }}),
        h('button', {class: 'spo-ghost', text: 'Remove', onclick: () => edit(() => {
          record.placed_devices.splice(i, 1); ui.sel = null;
          if (!record.placed_devices.length) delete record.placed_devices; })}))));
  }
  function addVirtual() {
    record.virtual_sensors.push({sensor_id: '', notes: null, channels: [freshChannel()]});
    ui.sel = 'v:' + (record.virtual_sensors.length - 1);
    ui.open = 0;
    save();
  }
  function renderVirtual(i) {
    const v = record.virtual_sensors[i];
    if (!v) { ui.sel = null; return renderInsp(); }
    const ctx = {key: 'v:' + i, virtual: true};
    const person = v.channels[0]?.sensor_type === 'Occupant';
    const complete = person && Object.keys(reports).every(token =>
      v.channels.some(channel => channel.observes === token));
    insp.append(
      h('div', {style: 'display:flex;flex-direction:column;gap:4px'}, h('h2', {text: v.sensor_id || 'New virtual sensor'}),
        h('span', {class: 'spo-sub', text: person ? 'Occupant · self-reported observations' : 'Virtual sensor · no physical placement'})),
      h('div', {class: 'spo-step'}, h('b', {text: '1 · Give it a name'}),
        field('sensor_id', v.sensor_id, val => edit(() => { v.sensor_id = val; }), {required: true, placeholder: 'e.g. OCC_SCHEDULE_R4'})),
      /* record 2.3: a period; the same sensor_id again is another period, e.g.
         a BMS point reassigned to another room (same series, new subject) */
      h('div', {class: 'spo-step'}, h('b', {text: 'Validity period'}),
        dateField('From', v.installation?.valid_from, val => edit(() => {
          v.installation ||= {}; v.installation.valid_from = nullable(val); record.schema_version = RECORD_LATEST; }), needsStart(record, v)),
        dateField('Until', v.installation?.valid_to, val => edit(() => {
          v.installation ||= {}; v.installation.valid_to = nullable(val); record.schema_version = RECORD_LATEST; })),
        h('button', {class: 'spo-dashed', text: person ? '+ New period' : '+ New period (reassigned)', onclick: () => edit(() => {
          record.schema_version = RECORD_LATEST;
          record.virtual_sensors.push({sensor_id: v.sensor_id, notes: null,
            installation: {valid_from: null, valid_to: null},
            channels: JSON.parse(JSON.stringify(v.channels))});
          ui.sel = 'v:' + (record.virtual_sensors.length - 1); ui.open = 0; })})),
      h('div', {class: 'spo-step'}, h('b', {text: '2 · What does it record?'}),
        v.channels.map((ch, j) => channelCard(v, ch, j, ctx)),
        complete ? null : h('button', {class: 'spo-dashed', text: '+ Another quantity', onclick: () => edit(() => {
          v.channels.push(person
            ? {...freshChannel('Occupant', 'Self'), observes: '', unit: 'UNITLESS'}
            : freshChannel('', v.channels[0]?.feature_of_interest || null)); ui.open = v.channels.length - 1; })})),
      h('div', {class: 'spo-foot'}, h('div', {class: 'acts'},
        h('button', {class: 'spo-primary', text: 'Done', onclick: () => { ui.sel = null; refresh(); }}),
        h('button', {class: 'spo-ghost', text: 'Remove', onclick: () => edit(() => {
          record.virtual_sensors.splice(i, 1); ui.sel = null; })}))));
  }
  function nextSensor() {
    const order = sensors.map(s => s.guid), start = Math.max(0, order.indexOf(ui.sel));
    for (let k = 1; k <= order.length; k++) {
      const g = order[(start + k) % order.length];
      if (!described(deviceOf(g))) return select(g);
    }
    select(order[(start + 1) % order.length]);
  }

  /* ---- selection and picking ---- */
  function select(key) {
    scene3d?.closeEditor(); if (ui.moving !== key) ui.moving = null; ui.sel = key; ui.open = 0; ui.pick = null;
    const s = key && !key.startsWith('v:') && !key.startsWith('p:') ? sensorBy.get(key) : null, before = ui.storey;
    const pt = measuredOf(key)?.position?.point || null;
    if (pt && ui.storey !== 'ALL' && ui.storey !== 'OUT' && storeyAt(pt[2]) && storeyAt(pt[2]) !== ui.storey) ui.storey = storeyAt(pt[2]);
    else if (s && s.outdoors && ui.storey !== 'OUT' && ui.storey !== 'ALL') ui.storey = 'OUT';
    else if (s && s.storey && ui.storey !== 'ALL' && ui.storey !== s.storey) ui.storey = s.storey;
    refresh();
    // like the old viewer: selecting does not move the camera; only a storey change refits
    if (ui.storey !== before) scene3d?.fit();
  }
  function startPick(pick) { ui.pick = pick; refresh(); }
  function finishPick(guid) {
    if (ui.pick && ui.pick.place !== undefined) { ui.pick = null; return refresh(); }
    const p = ui.pick; ui.pick = null;
    if (!p || !guid) return refresh();
    const owner = p.owner.startsWith('v:') ? record.virtual_sensors[+p.owner.slice(2)]
      : p.owner.startsWith('p:') ? placed()[+p.owner.slice(2)] : deviceOf(p.owner);
    if (owner && owner.channels[p.ch]) edit(() => { owner.channels[p.ch].feature_of_interest = guid; });
    else refresh();
  }

  /* ---- check and download ---- */
  let modal = null;
  function showProblems(items, doDownload, exportedRecord) {
    modal?.remove(); modal = null;
    if (!items.length) {
      if (doDownload) download(exportedRecord);
      else { modal = h('div', {class: 'spo-modal'}, h('div', {class: 'box'}, h('h2', {text: 'Everything checks out'}),
        h('span', {class: 'dim', text: 'The record matches the IFC. Download it when you are ready.'}),
        h('div', {class: 'acts'}, h('button', {class: 'spo-ghost', text: 'Close', onclick: () => { modal.remove(); modal = null; }}),
          h('button', {class: 'spo-primary', text: 'Download record', onclick: () => { modal.remove(); modal = null; check(true); }})))); frame.append(modal); }
      return;
    }
    const n = items.length;
    modal = h('div', {class: 'spo-modal'}, h('div', {class: 'box'},
      h('h2', {text: n === 1 ? 'One thing to fix' + (doDownload ? ' before download' : '') : `${n} things to fix` + (doDownload ? ' before download' : '')}),
      h('span', {class: 'dim', text: 'The record is checked against the IFC. Nothing is downloaded until it passes.'}),
      h('div', {style: 'display:flex;flex-direction:column;gap:8px'}, items.map((p, i) => h('div', {class: 'spo-prob'},
        h('span', {class: 'n', text: String(i + 1)}), h('span', {class: 'x', text: p.text}),
        p.target ? h('a', {text: 'Go to', onclick: () => { modal.remove(); modal = null;
          select(p.target.type === 'device' ? p.target.guid : (p.target.type === 'placed' ? 'p:' : 'v:') + p.target.index); }}) : null))),
      h('div', {class: 'acts'}, h('button', {class: 'spo-ghost', text: 'Back to the form', onclick: () => { modal.remove(); modal = null; }}),
        h('button', {class: 'spo-primary', text: 'Download record', disabled: true}))));
    frame.append(modal);
  }
  function check(doDownload) {
    if (standalone) return showProblems(checkItems(record, data, true), doDownload, outRecord());
    model.send({type: doDownload ? 'validate-download' : 'validate'});
  }
  if (!standalone) model.on('msg:custom', msg => {
    if (msg?.type !== 'validated') return;
    // Python is the authority; "Go to" finds the sensor its message names
    const targetFor = t => {
      for (const d of record.devices) {
        const sid = d.sensor_id || sensorBy.get(d.ifc_guid)?.sensor_id;
        if (t.includes(d.ifc_guid) || (sid && t.startsWith(sid + '/'))) return {type: 'device', guid: d.ifc_guid};
      }
      const pi = placed().findIndex(p => p.sensor_id && (t.startsWith(p.sensor_id + '/') || t.includes(`(${p.sensor_id})`)));
      if (pi >= 0) return {type: 'placed', index: pi};
      const vi = record.virtual_sensors.findIndex(v => v.sensor_id && t.startsWith(v.sensor_id + '/'));
      return vi >= 0 ? {type: 'virtual', index: vi} : null;
    };
    const items = (msg.problems || []).map(t => ({text: t, target: targetFor(t)}));
    showProblems(items, !!msg.download, msg.record);
  });

  /* ---- view controls ---- */
  const controls = h('div');
  view.append(controls);
  frame.addEventListener('pointerdown', e => {
    const open = controls.querySelector('.spo-storey-toggle[aria-expanded="true"]');
    if (open && !open.parentElement.contains(e.target)) open.click();
  });
  function renderControls() {
    const oneStorey = ui.storey !== 'ALL' && ui.storey !== 'OUT';
    const canCut = ui.storey !== 'OUT', cutting = canCut && (ui.cutOn || (oneStorey && ui.mode === 'plan'));
    const [, cutMax] = scene3d?.cutRange() || [0, 3];
    ui.cut = Math.min(Math.max(ui.cut, 0), cutMax);
    // while picking anything, storeys and the wall cut stay at hand below the
    // banner (26 Sep 2026: rooms inside a storey must be reachable)
    const measuring = !!ui.pick && (ui.pick.place !== undefined || ui.pick.refAxis !== undefined);
    function filterStorey(key, focusClass) {
      ui.storey = key;
      if (ui.pick) ui.pick.face = null;
      refresh();
      scene3d?.fit();
      controls.querySelector(focusClass)?.focus();
    }
    const listId = 'spo-storeys-' + Math.random().toString(36).slice(2);
    const name = storeyBy.get(ui.storey)?.name;
    const storeyLabel = name ? `Storey · ${name}` : 'Storey';
    const storeyList = h('div', {id: listId, class: 'spo-storey-options', role: 'group', 'aria-label': 'Storeys', hidden: true},
      storeys.map(({guid, name}) => h('button', {class: 'spo-storey-choice', text: name, title: name,
        'aria-pressed': String(ui.storey === guid), onclick: () => filterStorey(guid, '.spo-storey-toggle')})));
    const toggleStoreys = open => {
      storeyList.hidden = !open;
      storeyButton.setAttribute('aria-expanded', String(open));
    };
    const storeyButton = h('button', {class: 'spo-tab spo-storey-toggle', text: storeyLabel + ' ▾', title: storeyLabel, 'aria-label': storeyLabel,
      disabled: !storeys.length, 'aria-controls': listId, 'aria-expanded': 'false', 'aria-pressed': String(oneStorey),
      onclick: () => toggleStoreys(storeyList.hidden)});
    const tabsBar = h('div', {class: 'spo-float spo-storeys', role: 'group', 'aria-label': 'Storey filter'},
      h('button', {class: 'spo-tab spo-storey-all', text: 'All', 'aria-pressed': String(ui.storey === 'ALL'),
        onclick: () => filterStorey('ALL', '.spo-storey-all')}),
      storeyButton, storeyList, h('button', {class: 'spo-tab spo-storey-out', text: 'Outdoor', disabled: !site,
        'aria-pressed': String(ui.storey === 'OUT'), onclick: () => filterStorey('OUT', '.spo-storey-out')}));
    tabsBar.addEventListener('focusout', e => {
      if (e.relatedTarget && !tabsBar.contains(e.relatedTarget)) toggleStoreys(false);
    });
    tabsBar.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !storeyList.hidden) {
        e.stopPropagation();
        toggleStoreys(false);
        storeyButton.focus();
      }
    });
    const layerRows = Object.entries(scene3d?.catCount || {}).map(([id, n]) => h('button', {
      class: 'spo-lyr' + (ui.hidden.has(id) ? ' off' : ''),
      onclick: () => { ui.hidden.has(id) ? ui.hidden.delete(id) : ui.hidden.add(id); refresh(); }},
      h('span', {class: 'sw', style: `background:${hex(CATS[id].c)}`}), CATS[id].name, h('span', {class: 'n', text: String(n)})));
    const cameraBar = h('div', {class: 'spo-float spo-cam'},
        h('button', {'aria-pressed': String(ui.mode === '3d'), text: '3D', onclick: () => { ui.mode = '3d'; refresh(); scene3d?.fit(); }}),
        h('button', {'aria-pressed': String(ui.mode === 'plan'), text: 'Plan', onclick: () => { ui.mode = 'plan'; refresh(); scene3d?.top(); }}),
        h('button', {text: 'Fit all', onclick: () => scene3d?.fit()}),
        h('button', {text: 'Zoom to selection', disabled: !ui.sel || ui.sel.startsWith('v:'), onclick: () => scene3d?.zoomTo(ui.sel)}));
    controls.replaceChildren(
      measuring ? h('div', {class: 'spo-float spo-pick'},
        ui.pick.refAxis !== undefined
          ? h('div', {class: 't'}, h('b', {text: `Click the face to measure along ${'xyz'[ui.pick.refAxis]} to`}),
              h('span', {text: 'Its plane is extended beyond its edges — e.g. an outer wall for a sensor outdoors.'}))
          : h('div', {class: 't'}, h('b', {text: 'Click where the sensor is'}),
              h('span', {text: 'On a wall, floor, ceiling, window or door. Cut the building to reach the inside faces.'})),
        h('button', {text: 'Cancel', onclick: () => finishPick(null)}))
      : ui.pick ? h('div', {class: 'spo-float spo-pick wrap'},
        h('div', {class: 't'}, h('b', {text: 'Click what this series is about'}),
          h('span', {text: 'A wall, window, door, slab or roof in the view; for a room, click its floor (room volumes are see-through). Or, below, the whole building, a storey or the site.'})),
        h('button', {text: 'Cancel', onclick: () => finishPick(null)}),
        // a storey or the building has no shape to click (26 Sep 2026)
        h('div', {class: 'chips'}, h('span', {class: 'spo-lbl', text: 'Or'}),
          bldg ? h('button', {text: 'Whole building', title: bldg.name, onclick: () => finishPick(bldg.guid)}) : null,
          storeys.filter(st => ents[st.guid]?.foi).map(st => h('button', {text: st.name, title: 'Storey ' + st.name, onclick: () => finishPick(st.guid)})),
          site ? h('button', {text: 'Outdoors (site)', onclick: () => finishPick(site.guid)}) : null))
      : null,
      h('div', {class: 'spo-view-tools'}, h('div', {class: 'spo-view-tools-row'}, tabsBar, cameraBar),
      h('div', {class: 'spo-float spo-cutbar'},
        h('button', {class: 'spo-toggle', 'aria-pressed': String(cutting), disabled: !canCut || (oneStorey && ui.mode === 'plan'),
          title: canCut ? 'Cut the building to look inside' : 'Cut is unavailable outdoors',
          text: cutting ? 'Building cut' : 'Cut building', onclick: () => { ui.cutOn = !ui.cutOn; refresh(); }}),
        cutting ? h('label', {}, 'at',
          (() => { const r = h('input', {type: 'range', min: '0', max: String(cutMax), step: 'any', value: String(ui.cut),
            'aria-label': 'Cut height above the base'});
            r.addEventListener('input', () => { ui.cut = +r.value; r.nextSibling.textContent = ui.cut.toFixed(2) + ' m'; scene3d?.applyVisibility(); });
            return r; })(),
          h('span', {class: 'mono', text: ui.cut.toFixed(2) + ' m'})) : null)),
      // collapsed by default so it does not cover the rooms (26 Sep 2026)
      !ui.layersOpen ? h('button', {class: 'spo-float spo-layers-btn', 'aria-expanded': 'false', text: 'Layers ▸',
        onclick: () => { ui.layersOpen = true; refresh(); }}) :
      h('div', {class: 'spo-float spo-layers'},
        h('div', {class: 'h'}, h('span', {text: 'Show · click to toggle'}),
          h('a', {role: 'button', 'aria-expanded': 'true', text: 'Hide ▾', onclick: () => { ui.layersOpen = false; refresh(); }})), layerRows,
        h('div', {class: 'spo-key'}, h('span', {class: 'spo-dot', style: 'background:#f0a35e'}), 'selected',
          h('span', {class: 'spo-dot', style: 'background:#9aa2af'}), 'to describe',
          h('span', {class: 'spo-dot', style: 'background:#b48cf0'}), 'added by hand',
          h('span', {class: 'spo-dot', style: `background:${hex(FOUND)}`}), 'search match')),
      h('div', {class: 'spo-float spo-hint', text: 'Drag to rotate · Right-drag to pan · Scroll to zoom'}));
  }

  const viewToolsResize = new ResizeObserver(() => { if (controls.firstChild) stackBelowBanner(); });
  viewToolsResize.observe(view);
  function stackBelowBanner() {
    const banner = controls.querySelector('.spo-pick'), tools = controls.querySelector('.spo-view-tools');
    const top = banner ? banner.offsetTop + banner.offsetHeight + 8 : 16;
    tools.style.top = top + 'px';
    const cubeEl = view.querySelector('.spo-cube');                 // the view cube too
    if (cubeEl) cubeEl.style.top = (top + tools.firstChild.offsetHeight + 16) + 'px';
  }
  // #37, 2026-10-23: only the chosen hit lights up in FOUND
  // while choosing or measuring, the view shows only what a click would pick
  const found = () => new Set(ui.pick ? [] : pickedSearchHit(searchHits(ui.search, data, record), ui.searchPick)?.highlight || []);
  function searchBox() {
    const list = h('div', {class: 'spo-hits'});
    // #47: keep input focus through a hit click, including Safari's null relatedTarget.
    list.addEventListener('pointerdown', e => { if (e.target.closest('.spo-hit')) e.preventDefault(); });
    list.addEventListener('mousedown', e => { if (e.target.closest('.spo-hit')) e.preventDefault(); });
    const choose = x => {
      ui.searchPick = x.key;
      if (!x.key.startsWith('e:')) select(x.key);
      else { if (ui.pick) { ui.pick = null; refresh(); } else scene3d?.applyVisibility(); }
      scene3d?.flyTo(x);
      fill();
    };
    const fill = () => {
      const hits = searchHits(ui.search, data, record);
      const count = `${hits.length} ${hits.length === 1 ? 'match' : 'matches'}`;
      list.replaceChildren(...(!ui.search.trim() ? [] : hits.length ? [h('div', {class: 'spo-hit-count', text: count}),
        h('div', {role: 'listbox', 'aria-label': `Search results, ${count}`}, ...hits.map(x => h('button', {class: 'spo-hit', role: 'option',
        'aria-selected': String(ui.searchPick === x.key),
        onclick: () => choose(x)},
        h('span', {text: x.name}), h('span', {class: 'k', text: x.kind || ''}))))] : [h('div', {class: 'none', text: 'No match'})]));
    };
    const box = h('input', {type: 'search', value: ui.search, 'aria-label': 'Search by GlobalId, sensor_id or name',
      placeholder: 'Find GlobalId, sensor_id or name'});
    box.addEventListener('input', () => { ui.search = box.value; ui.searchPick = null; fill(); scene3d?.applyVisibility(); });
    const submit = () => {
      const hits = searchHits(ui.search, data, record), q = ui.search.trim();
      const exact = hits.find(x => x.key === 'e:' + q || x.key === q ||
        (['sensor', 'placed sensor'].includes(x.kind) && x.name === 'Sensor ' + q) ||
        (x.kind === 'virtual sensor' && x.name === q));
      const hit = hits.length === 1 ? hits[0] : exact;
      if (hit) choose(hit); else box.focus();
    };
    box.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); submit(); }
    });
    // #47: the button and Enter use the same hit selection
    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = '<circle cx="10.8" cy="10.8" r="6.8" fill="none" stroke="currentColor" stroke-width="2"/><path d="m16 16 5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>';
    const trigger = h('button', {class: 'spo-search-btn', 'aria-label': 'Search', 'aria-expanded': 'false'}, icon);
    const element = h('div', {class: 'spo-search'}, h('div', {class: 'spo-search-unit'}, box, trigger), list);
    const close = () => { element.classList.remove('is-open'); trigger.setAttribute('aria-expanded', 'false'); };
    const open = () => { element.classList.add('is-open'); trigger.setAttribute('aria-expanded', 'true'); box.focus(); };
    trigger.addEventListener('click', () => getComputedStyle(box).display === 'none' ? open() : submit());
    box.addEventListener('keydown', e => { if (e.key === 'Escape' && element.classList.contains('is-open')) { e.preventDefault(); close(); trigger.focus(); } });
    element.addEventListener('focusout', e => { if (!element.contains(e.relatedTarget)) close(); });
    fill();
    return {element, box, open, fill};
  }
  const search = searchBox(); hdr.insertBefore(search.element, hdr.querySelector('.spo-hdr-actions')); // #47: keep focus across refreshes
  const headerResize = new ResizeObserver(() => { if (frame.clientWidth <= 760 && document.activeElement === search.box) search.open(); });
  headerResize.observe(frame);
  function refresh() { renderSide(); renderInsp(); renderControls(); stackBelowBanner(); search.fill(); scene3d?.applyVisibility(); }

  /* ---- 3D: the old viewer's scene ---- */
  let scene3d = null, disposed = false;
  refresh();
  ensureThree().then(THREE => { if (disposed) return; scene3d = build3d(THREE); refresh(); scene3d.fit(); })
    .catch(err => view.append(h('div', {class: 'spo-err', text: '3D view unavailable: ' + err.message})));

  function build3d(THREE) {
    const renderer = new THREE.WebGLRenderer({antialias: true});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.localClippingEnabled = true;
    view.prepend(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x1b1e24);
    const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 5000);
    camera.up.set(0, 0, 1);                                   // IFC is Z-up
    scene.add(new THREE.AmbientLight(0xffffff, 0.55));
    const sun = new THREE.DirectionalLight(0xffffff, 0.75); sun.position.set(1, 0.6, 1.4); scene.add(sun);
    const sun2 = new THREE.DirectionalLight(0xffffff, 0.25); sun2.position.set(-1, -0.8, 0.5); scene.add(sun2);
    const cutPlane = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e9);

    const group = new THREE.Group(), bbox = new THREE.Box3(), catCount = {}, meshOf = {}, storeyTops = new Map();
    for (const m of data.meshes || []) {
      if (!m.verts?.length || !m.faces?.length) continue;
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(m.verts, 3));
      geo.setIndex(m.faces); geo.computeVertexNormals();
      const e = ents[m.guid], catId = e ? e.cat : 'context', cat = CATS[catId] || CATS.elem;
      const clip = CUT_CATS.has(catId) ? [cutPlane] : [];
      const mat = new THREE.MeshLambertMaterial({color: cat.c, transparent: cat.o < 1, opacity: cat.o,
        depthWrite: cat.o >= 0.5, side: THREE.DoubleSide, clippingPlanes: clip});
      const mesh = new THREE.Mesh(geo, mat);
      mesh.userData = {guid: m.guid, cat: catId, baseColor: cat.c, baseOp: cat.o, src: m, clip};
      mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo, 30),
        new THREE.LineBasicMaterial({color: 0x14161c, transparent: true, opacity: 0.35, clippingPlanes: clip})));
      group.add(mesh); meshOf[m.guid] = mesh; catCount[catId] = (catCount[catId] || 0) + 1;
      if (catId !== 'site' && catId !== 'context') bbox.expandByObject(mesh);
      if (e?.storey) storeyTops.set(e.storey, Math.max(storeyTops.get(e.storey) ?? -Infinity,
        new THREE.Box3().setFromObject(mesh).max.z));
    }
    for (const s of sensors) {
      if (!s.point) continue;
      const mk = new THREE.Mesh(new THREE.SphereGeometry(MARKER_R, 20, 14),
        new THREE.MeshLambertMaterial({color: MARKER_C, emissive: MARKER_C, emissiveIntensity: 0.35}));
      mk.position.set(s.point[0], s.point[1], s.point[2]);
      mk.userData = {sensor: s.guid, isMarker: true};
      group.add(mk); meshOf['s:' + s.guid] = mk;
    }
    scene.add(group);
    /* room names on the floor of each room, for the storey in view (26
       Sep 2026: with room volumes hidden, which space is which room
       must still be readable) */
    const roomLabels = [];
    for (const [guid, e] of Object.entries(ents)) {
      if (e.kind !== 'room' || !meshOf[guid]) continue;
      const b = new THREE.Box3().setFromObject(meshOf[guid]);
      const p = b.getCenter(new THREE.Vector3()); p.z = b.min.z + 0.05;
      // clickable only while choosing a feature of interest (.pick): the label
      // stays see-through for orbit and picking, and a long name cut by the
      // width cap reads in full in the tooltip there (#45)
      const el = h('div', {class: 'spo-rlabel', text: e.name, title: `Click to choose: ${e.name}`}); view.append(el);
      el.addEventListener('click', () => { if (ui.pick && ui.pick.place === undefined && ui.pick.refAxis === undefined) finishPick(guid); });
      roomLabels.push({guid, storey: e.storey, p, el});
    }
    function placeRoomLabels() {
      const st = ui.storey, choosing = !!ui.pick && ui.pick.place === undefined && ui.pick.refAxis === undefined;
      const show = st !== 'ALL' && st !== 'OUT' && (!ui.pick || choosing);
      const w = view.clientWidth, hh = view.clientHeight;
      const selS = ui.sel && !ui.sel.startsWith('v:') ? sensorBy.get(ui.sel) : null;
      for (const L of roomLabels) {
        if (!show || L.storey !== st) { L.el.style.display = 'none'; continue; }
        const q = L.p.clone().project(camera);
        if (q.z > 1) { L.el.style.display = 'none'; continue; }
        L.el.style.display = 'block';
        L.el.style.left = ((q.x + 1) / 2 * w) + 'px'; L.el.style.top = ((1 - q.y) / 2 * hh) + 'px';
        L.el.classList.toggle('hl', !!selS && selS.room === L.guid);
        L.el.classList.toggle('pick', choosing);
      }
    }
    /* overlay: the selected sensor shows through walls (old viewer) */
    const overlay = new THREE.Scene();
    const halo = new THREE.Mesh(new THREE.SphereGeometry(MARKER_R * 1.4, 20, 14), new THREE.MeshBasicMaterial({color: SEL}));
    halo.visible = false; overlay.add(halo);
    renderer.autoClear = false;

    const lineMat = (c, op = 1) => new THREE.LineBasicMaterial({color: c, depthTest: false, transparent: true, opacity: op});
    function segs(list, color, op = 1) {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(list.flatMap(([a, b]) => [...a, ...b]), 3));
      return new THREE.LineSegments(g, lineMat(color, op));
    }
    // redrawn objects give their GPU buffers back
    function empty(grp) {
      grp.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
      grp.clear();
    }

    /* distances from a point to the nearest face along +-x, +-y, +-z (26
       Sep 2026: drag the sensor freely, read the distances live; on a
       wall the distance along that axis is 0). Faces are those of rooms'
       and elements' meshes, visible or not (a ceiling may be the next
       storey's slab); room volumes are not surfaces. */
    const refMeshes = group.children.filter(m => m.userData.src && ents[m.userData.guid]?.foi && m.userData.cat !== 'space');
    const probeRay = new THREE.Raycaster(), EPS = 0.002;
    /* each placed sensor has three axes (26 Sep 2026: like AutoCAD's
       push/pull): the normal of the face it was put on and two directions
       in that face, the second as vertical as the face allows. A floor or
       ceiling gives the project's x, y, z. Axes are ordered and signed like
       x, y, z, so a wall of an axis-aligned building gives x, y, z too. */
    const WORLD = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    function canon(axes) {
      const out = [null, null, null], left = axes.map(V.unit);
      for (const a of [2, 0, 1]) {                              // z first: keep "up" up
        let best = 0; left.forEach((d, i) => { if (Math.abs(d[a]) > Math.abs(left[best][a])) best = i; });
        const d = left.splice(best, 1)[0]; out[a] = d[a] < 0 ? V.mul(d, -1) : d;
      }
      return out;
    }
    function frameOfNormal(n) {
      n = V.unit(n);
      if (Math.abs(n[2]) > 0.999) return WORLD;                 // a level floor or ceiling
      const u = V.unit(V.cross([0, 0, 1], n));
      return canon([n, u, V.cross(n, u)]);
    }
    const frameCache = new WeakMap();                           // placed device -> axes
    function axesOf(p) {
      if (frameCache.has(p)) return frameCache.get(p);
      const ds = (p?.position?.measurements || []).map(m => V.unit(m.direction));
      // the most independent three directions, as the loader picks them
      let axes = WORLD, best = 1e-3;
      for (let i = 0; i < ds.length; i++) for (let j = i + 1; j < ds.length; j++) {
        const c = V.cross(ds[i], ds[j]);
        if (V.len(c) > 1e-3 && best === 1e-3) axes = canon([ds[i], ds[j], V.unit(c)]);
        for (let k = j + 1; k < ds.length; k++) {
          const d = Math.abs(det3([ds[i], ds[j], ds[k]]));
          if (d > best) { best = d; axes = canon([ds[i], ds[j], ds[k]]); }
        }
      }
      if (ds.length === 1) axes = frameOfNormal(ds[0]);
      frameCache.set(p, axes); return axes;
    }
    function sideOf(p, a) {
      const ax = axesOf(p)[a], m = (p?.position?.measurements || []).find(m => Math.abs(V.dot(V.unit(m.direction), ax)) > 0.99);
      return m ? -Math.sign(V.dot(m.direction, ax)) : 0;
    }
    // a point on a face: rays along that face start 1 mm off it, or they graze it
    function offFaces(pt, axes) {
      let q = pt;
      for (const ax of axes) for (const s of [-1, 1]) {
        const dir = V.mul(ax, s);
        probeRay.set(new THREE.Vector3(...V.sub(pt, V.mul(dir, EPS))), new THREE.Vector3(...dir));
        const hh = probeRay.intersectObjects(refMeshes, false)[0];
        if (hh && hh.distance - EPS < 1e-4 && hh.face && V.dot(hh.face.normal.toArray(), dir) <= 0) q = V.sub(q, V.mul(dir, 0.001));
      }
      return q;
    }
    function probe(pt, ax, s, axes = null) {
      const dir = V.mul(ax, s);
      if (axes) {                                  // start off the faces the point sits on, except along this axis
        const q = offFaces(pt, axes.filter(b => Math.abs(V.dot(b, ax)) < 0.5));
        pt = V.add(q, V.mul(ax, V.dot(V.sub(pt, q), ax)));
      }
      probeRay.set(new THREE.Vector3(...V.sub(pt, V.mul(dir, EPS))), new THREE.Vector3(...dir));
      for (const hh of probeRay.intersectObjects(refMeshes, false)) {
        const d = hh.distance - EPS;
        const n = hh.face ? hh.face.normal.toArray() : [0, 0, 0];
        if (d < -1e-4) continue;                   // behind the sensor
        // a face the point sits on counts only on the side it faces
        if (d < 1e-4 && V.dot(n, dir) > 0) continue;
        return {d: Math.max(0, d), point: hh.point.toArray(), guid: hh.object.userData.guid};
      }
      return null;
    }
    // one measurement per axis, on the side chosen (0 = the nearer face)
    /* a face the installer chose for one axis (26 Sep 2026: outdoors
       nothing may lie along an axis, so an outer wall is extended): its
       plane, unbounded, is that axis' reference until it is released */
    const pins = new WeakMap();
    const pinsOf = p => { if (!pins.has(p)) pins.set(p, [null, null, null]); return pins.get(p); };
    function planeHit(pt, ax, pl) {
      const den = V.dot(pl.normal, ax);
      if (Math.abs(den) < 0.3) return null;                     // the plane runs along this axis
      const t = V.dot(pl.normal, V.sub(pl.point, pt)) / den;
      return {s: Math.abs(t) < 1e-6 ? -Math.sign(den) : Math.sign(t), d: Math.abs(t), guid: pl.guid, plane: pl};
    }
    // the record's own plane for an axis, when no face lies along it any more
    function recordPlane(p, ax) {
      const m = (p?.position?.measurements || []).find(m => Math.abs(V.dot(V.unit(m.direction), ax)) > 0.99);
      return m ? {guid: m.reference, point: m.origin, normal: V.unit(m.face_normal || m.direction)} : null;
    }
    // the fixed plane of axis a, if any: chosen by hand, or kept from the record
    function fixedPlane(p, pt, a, axes) {
      const pin = p && pinsOf(p)[a];
      if (pin) return pin;
      if (probe(pt, axes[a], -1, axes) || probe(pt, axes[a], 1, axes)) return null;
      return recordPlane(p, axes[a]);
    }
    function measureAround(pt, sides, axes, p = null) {
      const r6 = x => Math.round(x * 1e6) / 1e6, out = [];
      for (let a = 0; a < 3; a++) {
        const pl = fixedPlane(p, pt, a, axes), ph = pl && planeHit(pt, axes[a], pl);
        if (ph) {
          const direction = V.mul(axes[a], -ph.s).map(r6), origin = V.add(pt, V.mul(axes[a], ph.s * ph.d)).map(r6);
          out.push({reference: ph.guid, edge: null, face_normal: pl.normal.map(r6), origin, direction,
                    distance: r6(V.dot(direction, V.sub(pt, origin)))});
          continue;
        }
        const hits = [-1, 1].map(s => [s, probe(pt, axes[a], s, axes)]).filter(([, h]) => h);
        if (!hits.length) continue;
        const want = hits.find(([s]) => s === sides[a]);
        const [s, hit] = want || hits.sort((x, y) => x[1].d - y[1].d)[0];
        const dir = V.mul(axes[a], -s);                         // from the face towards the sensor
        const origin = V.add(pt, V.mul(axes[a], s * hit.d)).map(r6), direction = dir.map(r6);
        out.push({reference: hit.guid, edge: null, face_normal: direction, origin, direction,
                  distance: r6(V.dot(direction, V.sub(pt, origin)))});
      }
      return out;
    }

    /* the move tool: three axis arrows on the selected placed sensor */
    const AX_C = [0xe0605a, 0x6cc070, 0x5aa9e6], AX_N = ['x', 'y', 'z'];
    const gizmo = new THREE.Group(); gizmo.visible = false; gizmo.matrixAutoUpdate = false; overlay.add(gizmo);
    let gizmoAxes = WORLD;
    const handles = [];
    for (let a = 0; a < 3; a++) {
      const dir = new THREE.Vector3(...[0, 1, 2].map(i => i === a ? 1 : 0));
      const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
      const mat = new THREE.MeshBasicMaterial({color: AX_C[a], depthTest: false, transparent: true});
      for (const sgn of [1, -1]) {
        const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 1, 10), mat);
        shaft.position.copy(dir.clone().multiplyScalar(0.5 * sgn)); shaft.quaternion.copy(q);
        const tip = new THREE.Mesh(new THREE.ConeGeometry(0.1, 0.28, 14), mat);
        tip.position.copy(dir.clone().multiplyScalar(1.1 * sgn)); tip.quaternion.copy(q);
        if (sgn < 0) tip.rotateX(Math.PI);
        const grab = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 1.3, 8), new THREE.MeshBasicMaterial({visible: false}));
        grab.position.copy(dir.clone().multiplyScalar(0.65 * sgn)); grab.quaternion.copy(q); grab.userData.axis = a;
        gizmo.add(shaft, tip, grab); handles.push(grab);
      }
    }

    /* placed sensors: a diamond each; for the selected one the arrows and
       the six distances, the chosen side of each axis bold */
    const placedGrp = new THREE.Group(); scene.add(placedGrp);
    const dims = new THREE.Group(); overlay.add(dims);
    let dimLabels = [], live = null;          // live: the point while an arrow is dragged
    const editor = h('input', {class: 'spo-dimedit', type: 'number', step: 'any', 'aria-label': 'Distance in metres'});
    editor.style.display = 'none'; view.append(editor);
    let editing = null;                        // {a, s, p: THREE.Vector3}
    function openEditor(a, s, at, value) {
      editing = {a, s, p: at}; editor.value = value.toFixed(3); editor.style.display = 'block';
      placeDimLabels(); editor.focus(); editor.select();
    }
    function closeEditor(apply) {
      if (!editing) return;
      const e = editing; editing = null; editor.style.display = 'none';
      if (apply && editor.value !== '' && Number.isFinite(+editor.value)) setDistance(e.a, e.s, +editor.value);
    }
    editor.addEventListener('keydown', ev => { if (ev.key === 'Enter') closeEditor(true); else if (ev.key === 'Escape') closeEditor(false); });
    editor.addEventListener('blur', () => closeEditor(true));

    function selPlaced() { return measuredOf(ui.sel); }
    function drawPlaced() {
      empty(placedGrp); empty(dims); dimLabels.forEach(L => L.el.remove()); dimLabels = [];
      const st = ui.storey, lit = found();
      measuredKeys().forEach(key => {
        const p = measuredOf(key), pt = key === ui.sel && live ? live : p?.position?.point; if (!pt) return;
        const sel = ui.sel === key;
        const onSt = st === 'ALL' || (st === 'OUT' ? !roomAt(pt) : storeyAt(pt[2]) === st);
        const c = lit.has(key) ? FOUND : sel ? SEL : PLACED_C;
        const mk = new THREE.Mesh(new THREE.SphereGeometry(MARKER_R, 20, 14),
          new THREE.MeshLambertMaterial({color: c, emissive: c, emissiveIntensity: placedDone(p) || sel ? 0.35 : 0.1}));
        mk.position.set(...pt); mk.userData = {placed: key, isMarker: true}; mk.visible = (onSt || lit.has(key)) && !ui.pick;
        placedGrp.add(mk);
      });
      const p = selPlaced(), pt = live || p?.position?.point;
      const moving = !!(pt && !ui.pick && ui.moving === ui.sel);
      gizmo.visible = moving;
      if (pt && !ui.pick) { halo.visible = true; halo.position.set(...pt); }
      if (!moving) return;
      const axes = gizmoAxes = axesOf(p);
      gizmo.position.set(...pt);
      for (let a = 0; a < 3; a++) {
        const pl = fixedPlane(p, pt, a, axes), ph = pl && planeHit(pt, axes[a], pl);
        if (ph) {
          const foot = V.add(pt, V.mul(axes[a], ph.s * ph.d));
          dims.add(segs([[pt, foot]], AX_C[a]));
          // a 1.6 m patch of the extended plane around the foot
          const n = pl.normal, u = V.unit(Math.abs(n[2]) > 0.9 ? V.cross(n, [1, 0, 0]) : V.cross([0, 0, 1], n)), w = V.cross(n, u);
          const c = (i, j) => V.add(foot, V.add(V.mul(u, 0.8 * i), V.mul(w, 0.8 * j)));
          const g = new THREE.BufferGeometry();
          g.setAttribute('position', new THREE.Float32BufferAttribute([c(-1, -1), c(1, -1), c(1, 1), c(-1, -1), c(1, 1), c(-1, 1)].flat(), 3));
          dims.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({color: AX_C[a], transparent: true, opacity: 0.18, side: THREE.DoubleSide, depthTest: false})));
          dims.add(segs([[c(-1, -1), c(1, -1)], [c(1, -1), c(1, 1)], [c(1, 1), c(-1, 1)], [c(-1, 1), c(-1, -1)]], AX_C[a], 0.6));
          const k = camera.position.distanceTo(new THREE.Vector3(...pt)) * 0.06;
          const at = new THREE.Vector3(...V.add(pt, V.mul(axes[a], ph.s * Math.max(ph.d - Math.min(0.1, ph.d / 2), 1.6 * k))));
          const e = ents[ph.guid];
          const el = h('div', {class: 'spo-dimlabel', text: ph.d.toFixed(2) + ' m ⟂',
            title: `${AX_N[a]}: to the ${pl.side ? (pl.outer ? 'outer' : 'inner') : 'extended'} face of ${e ? (KIND_WORD[e.kind] || '') + ' ' + e.name : 'a face'} · click to type the measured distance`,
            style: `border-color:${hex(AX_C[a])}`});
          el.addEventListener('mousedown', ev => ev.stopPropagation());
          el.addEventListener('click', () => openEditor(a, ph.s, at, ph.d));
          view.append(el); dimLabels.push({p: at, el});
          continue;
        }
        const chosen = sideOf(p, a);
        const near = [-1, 1].map(s => probe(pt, axes[a], s, axes));
        for (const s of [-1, 1]) {
          const hit = near[(s + 1) / 2]; if (!hit) continue;
          const other = near[(1 - s) / 2];
          const bold = chosen ? s === chosen : !other || hit.d <= other.d;
          const foot = V.add(pt, V.mul(axes[a], s * hit.d));
          dims.add(segs([[pt, foot]], AX_C[a], bold ? 1 : 0.35));
          const el = h('div', {class: 'spo-dimlabel' + (bold ? '' : ' faint'), text: hit.d.toFixed(2) + ' m',
            title: `${s < 0 ? '−' : '+'}${AX_N[a]}: to ${ents[hit.guid] ? (KIND_WORD[ents[hit.guid].kind] || '') + ' ' + ents[hit.guid].name : 'a face'} · click to type the measured distance`,
            style: `border-color:${hex(AX_C[a])}`});
          // the label sits near the face it measures to, beyond the arrow tips
          const k = camera.position.distanceTo(new THREE.Vector3(...pt)) * 0.06;
          const along = Math.max(hit.d - Math.min(0.1, hit.d / 2), 1.6 * k);
          const at = new THREE.Vector3(...(hit.d < 1.6 * k
            ? V.add(pt, V.add(V.mul(axes[a], s * 1.6 * k), V.mul(V.unit(V.add(axes[(a + 1) % 3], axes[(a + 2) % 3])), 0.5 * k)))
            : V.add(pt, V.mul(axes[a], s * along))));
          el.addEventListener('mousedown', ev => ev.stopPropagation());
          el.addEventListener('click', () => openEditor(a, s, at, hit.d));
          view.append(el); dimLabels.push({p: at, el});
        }
      }
    }
    function placeDimLabels() {
      const w = view.clientWidth, hh = view.clientHeight;
      const put = (el, v3) => { const q = v3.clone().project(camera);
        el.style.display = q.z > 1 ? 'none' : 'block';
        el.style.left = ((q.x + 1) / 2 * w) + 'px'; el.style.top = ((1 - q.y) / 2 * hh) + 'px'; };
      for (const L of dimLabels) put(L.el, L.p);
      if (editing) put(editor, editing.p);
      if (gizmo.visible) {
        const k = camera.position.distanceTo(gizmo.position) * 0.06, [x, y, z] = gizmoAxes.map(d => new THREE.Vector3(...d).multiplyScalar(k));
        gizmo.matrix.makeBasis(x, y, z).setPosition(gizmo.position); gizmo.scale.setScalar(k);
      }
    }
    // typed distance: move along the axis so the chosen face is that far
    function setDistance(a, s, v) {
      const p = selPlaced(), pt = p?.position?.point; if (!pt) return;
      const axes = axesOf(p), ax = axes[a], pl = fixedPlane(p, pt, a, axes);
      if (pl) { const ph = planeHit(pt, ax, pl); if (ph) commitPoint(p, V.add(pt, V.mul(ax, ph.s * (ph.d - v))), a, ph.s, axes); return; }
      const hit = probe(pt, ax, s, axes); if (!hit) return;
      // the face the installer measured from stays the reference, even if the
      // move brings another face nearer along that axis
      const r6 = x => Math.round(x * 1e6) / 1e6, direction = V.mul(ax, -s).map(r6);
      const keep = {reference: hit.guid, edge: null, face_normal: direction,
                    origin: V.add(pt, V.mul(ax, s * hit.d)).map(r6), direction, distance: r6(v)};
      commitPoint(p, V.add(pt, V.mul(ax, s * (hit.d - v))), a, s, axes, keep);
    }
    function commitPoint(p, q, a = null, s = null, axes = axesOf(p), keep = null) {
      const sides = [0, 1, 2].map(i => sideOf(p, i)); if (a !== null) sides[a] = s;
      p.position.point = q.map(x => Math.round(x * 1e6) / 1e6);
      p.position.measurements = measureAround(p.position.point, sides, axes, p);
      if (keep) {
        const ms = p.position.measurements.filter(m => Math.abs(V.dot(m.direction, axes[a])) < 0.99);
        ms.splice(a, 0, keep); p.position.measurements = ms;
      }
      frameCache.set(p, axes);
      save();
    }
    // The wall's two main faces are used to determine the installation side.
    function wallFaces(mesh) {
      const {verts, faces} = mesh.userData.src, area = new Map();
      const P = i => [verts[3 * i], verts[3 * i + 1], verts[3 * i + 2]], tris = [];
      for (let t = 0; t < faces.length / 3; t++) {
        const [a, b, c] = [0, 1, 2].map(j => P(faces[3 * t + j])), n = V.cross(V.sub(b, a), V.sub(c, a)), A = V.len(n);
        if (A < 1e-9 || Math.abs(n[2]) / A > 0.1) continue;
        let u = V.unit(n); if (u[0] < -1e-6 || (Math.abs(u[0]) <= 1e-6 && u[1] < 0)) u = V.mul(u, -1);
        const k = u.map(x => x.toFixed(2)).join(',');
        area.set(k, (area.get(k) || 0) + A); tris.push([k, u, a]);
      }
      if (!area.size) return null;
      const key = [...area].sort((x, y) => y[1] - x[1])[0][0];
      const main = tris.filter(([k]) => k === key), n = main[0][1], offs = main.map(([, , a]) => V.dot(n, a));
      return {n, lo: Math.min(...offs), hi: Math.max(...offs)};
    }
    function clickedFace(hit) {
      return {guid: hit.object.userData.guid, point: hit.point.toArray(),
              normal: V.unit(hit.face?.normal.toArray() || [0, 0, 1])};
    }
    function referenceFace(hit, pt) {
      const mesh = hit.object, clicked = clickedFace(hit);
      const {guid, point: at} = clicked, e = ents[guid];
      const opening = e?.kind === 'door' || e?.kind === 'win';
      const wall = e?.kind === 'wall' ? guid : opening ? e.host : null;
      const f = wall && meshOf[wall] && wallFaces(meshOf[wall]);
      if (!f || f.hi - f.lo < 0.01) return clicked;

      const sides = [[f.lo, V.mul(f.n, -1)], [f.hi, f.n]].map(([off, normal]) => {
        const point = V.add(at, V.mul(f.n, off - V.dot(f.n, at)));
        return {point, normal, room: roomAt(V.add(point, V.mul(normal, 0.05)))};
      });
      const [lo, hi] = sides;
      const room = ui.storey === 'OUT' || !pt ? null : roomAt(pt);
      const roomSide = room && sides.find(s => s.room === room && sides.some(other => other.room !== room));
      const exterior = ents[wall]?.outer && Boolean(lo.room) !== Boolean(hi.room)
        ? sides.find(s => !s.room) : null;
      const offset = pt ? V.dot(f.n, pt) : null;
      const clickedSide = V.dot(clicked.normal, f.n) < 0 ? lo : hi;
      const facing = offset != null && offset < f.lo - 1e-4 ? lo
        : offset != null && offset > f.hi + 1e-4 ? hi : clickedSide;
      const side = (ui.storey === 'OUT' && exterior) || roomSide || facing;
      const outer = side === exterior;
      if (!opening) return {guid, point: side.point, normal: side.normal, outer, side: true};

      // The wall establishes the side. The opening's actual surface establishes zero.
      const dir = side.normal;
      if (V.dot(clicked.normal, dir) > 0.99) return {...clicked, outer, side: true};
      const start = V.add(at, V.mul(dir, mesh.geometry.boundingSphere.radius * 2 + EPS));
      probeRay.set(new THREE.Vector3(...start), new THREE.Vector3(...V.mul(dir, -1)));
      const surface = probeRay.intersectObject(mesh, false).find(h => Math.abs(V.dot(h.face.normal.toArray(), dir)) > 0.99);
      return surface ? {guid, point: surface.point.toArray(), normal: dir, outer, side: true} : null;
    }
    function chooseFace(a, hit) {
      const p = selPlaced(), pt = p?.position?.point; if (!pt) return;
      const axes = axesOf(p), face = referenceFace(hit, pt);
      if (!face || Math.abs(V.dot(face.normal, axes[a])) < 0.3) {
        tip.style.display = 'block'; tip.textContent = `Choose a face across ${AX_N[a]} on the installation side`; return;
      }
      pinsOf(p)[a] = face;
      ui.pick = null; commitPoint(p, pt);
    }
    function releaseFace(a) {
      const p = selPlaced(), pt = p?.position?.point; if (!pt) return;
      pinsOf(p)[a] = null; commitPoint(p, pt);
    }
    const isFixed = (p, a) => { const pt = p?.position?.point; return !!(pt && fixedPlane(p, pt, a, axesOf(p))); };
    function flipSide(a) {
      const p = selPlaced(), pt = p?.position?.point; if (!pt) return;
      const s = -(sideOf(p, a) || -1);
      if (probe(pt, axesOf(p)[a], s, axesOf(p))) commitPoint(p, pt, a, s);
    }
    // Put the sensor on its mounting face at zero distance.
    function placeAt(key, face) {
      const p = measuredOf(key); ui.pick = null; if (!p) return refresh();
      ui.moving = key;
      p.position ||= {point: null, measurements: []};
      if (!key.startsWith('p:')) record.schema_version = RECORD_LATEST;   // devices[].position is record 2.2
      p.position.measurements = [];
      pins.delete(p);
      const axes = frameOfNormal(face.normal), kind = ents[face.guid]?.kind;
      if (kind === 'door' || kind === 'win') {
        const axis = axes.findIndex(dir => Math.abs(V.dot(dir, face.normal)) > 0.99);
        if (axis >= 0) pinsOf(p)[axis] = face;
      }
      commitPoint(p, face.point, null, null, axes);
    }
    /* which room a point is in: a ray from it crosses the room's closed
       surface an odd number of times (for the form only; spo derives it) */
    const upRay = new THREE.Raycaster(), roomCache = new Map();
    const roomMeshes = Object.entries(ents).filter(([guid, e]) => e.kind === 'room' && meshOf[guid]);
    function roomAt(pt) {
      const ck = pt.join(',');
      if (!roomCache.has(ck)) roomCache.set(ck, roomAtUncached(pt));
      return roomCache.get(ck);
    }
    function roomAtUncached(pt) {
      const dir = new THREE.Vector3(0.123, 0.217, 0.968).normalize();
      const inside = point => {
        upRay.set(new THREE.Vector3(...point), dir);
        return roomMeshes.filter(([guid]) => upRay.intersectObject(meshOf[guid], false).length % 2 === 1);
      };
      const exact = inside(pt);
      if (exact.length) return exact.length === 1 ? exact[0][0] : null;
      // A point on a boundary can be nudged inward if the resulting room is unique.
      const offsets = [[0, 0, 0.01], [0, 0, -0.01], [0.01, 0, 0], [-0.01, 0, 0], [0, 0.01, 0], [0, -0.01, 0]];
      const nearby = new Set(offsets.flatMap(off => inside(V.add(pt, off)).map(([guid]) => guid)));
      return nearby.size === 1 ? nearby.values().next().value : null;
    }

    /* view cube (26 Sep 2026, as AutoCAD's): it turns with the camera;
       a face gives that view straight on, a corner the view from that corner.
       Front looks from -y, Right from +x, Top from +z (IFC project axes). */
    const CUBE_H = 30, cube = h('div', {class: 'spo-cube', 'aria-label': 'View cube'}), rig = h('div', {class: 'rig'});
    cube.append(rig); view.append(cube);
    const FACES = [['TOP', [1, 0, 0], [0, 1, 0], [0, 0, 1]], ['BOTTOM', [1, 0, 0], [0, -1, 0], [0, 0, -1]],
                   ['FRONT', [1, 0, 0], [0, 0, 1], [0, -1, 0]], ['BACK', [-1, 0, 0], [0, 0, 1], [0, 1, 0]],
                   ['RIGHT', [0, 1, 0], [0, 0, 1], [1, 0, 0]], ['LEFT', [0, -1, 0], [0, 0, 1], [-1, 0, 0]]];
    const m3 = cols => 'matrix3d(' + cols.flat().join(',') + ')';
    for (const [name, r, u, n] of FACES) {
      const f = h('div', {class: 'f', text: name, title: `View from ${name.toLowerCase()}`, role: 'button'});
      f.style.transform = m3([[...r, 0], [...V.mul(u, -1), 0], [...n, 0], [...V.mul(n, CUBE_H), 1]]);
      f.addEventListener('click', () => lookFrom(n));
      rig.append(f);
    }
    const corners = [];
    for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) {
      const c = h('div', {class: 'c', title: 'View from this corner', role: 'button'});
      c.style.transform = m3([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [x * CUBE_H, y * CUBE_H, z * CUBE_H, 1]]);
      c.addEventListener('click', () => lookFrom([x, y, z]));
      rig.append(c); corners.push({c, d: [x, y, z]});
    }
    // AutoCAD's arrows: turn 90 degrees, so a face seen edge-on can be reached
    for (const [txt, css, dth, dph, lbl] of [['◀', 'left:-18px;top:37px', -Math.PI / 2, 0, 'Turn left'],
                                            ['▶', 'right:-18px;top:37px', Math.PI / 2, 0, 'Turn right'],
                                            ['▲', 'top:-18px;left:37px', 0, -Math.PI / 2, 'Tilt up'],
                                            ['▼', 'bottom:-18px;left:37px', 0, Math.PI / 2, 'Tilt down']])
      cube.append(h('button', {class: 'ar', style: css, text: txt, title: lbl, 'aria-label': lbl, onclick: () => {
        tween = {t0: performance.now(), th0: theta, ph0: phi, th: theta + dth,
                 ph: Math.min(Math.PI - 0.05, Math.max(0.02, phi + dph))}; }}));
    // dragging the cube turns the view like dragging the model (26 Sep
    // 2026); a click without a drag still jumps to that face or corner
    let cdrag = null;
    cube.addEventListener('mousedown', e => {
      if (e.button !== 0 || e.target.classList.contains('ar')) return;
      e.preventDefault(); cdrag = {x: e.clientX, y: e.clientY, moved: false}; tween = null;
    });
    const onCubeMove = e => {
      if (!cdrag) return;
      const dx = e.clientX - cdrag.x, dy = e.clientY - cdrag.y;
      if (!cdrag.moved && Math.abs(dx) + Math.abs(dy) < 3) return;
      cdrag.moved = true; cdrag.x = e.clientX; cdrag.y = e.clientY;
      theta -= dx * 0.02; phi = Math.min(Math.PI - 0.05, Math.max(0.02, phi - dy * 0.02)); applyCam();
      cube.style.cursor = 'grabbing';
    };
    const onCubeUp = () => { if (cdrag) setTimeout(() => { cdrag = null; }, 0); cube.style.cursor = ''; };
    window.addEventListener('mousemove', onCubeMove); window.addEventListener('mouseup', onCubeUp);
    // after a drag, the click that ends it does not jump to a view
    cube.addEventListener('click', e => { if (cdrag?.moved) { e.stopPropagation(); e.preventDefault(); } }, true);
    function syncCube() {
      camera.updateMatrixWorld();
      const e = camera.matrixWorldInverse.elements;          // world -> camera; CSS has y down
      rig.style.transform = m3([0, 1, 2].map(j => [e[4 * j], -e[4 * j + 1], e[4 * j + 2], 0]).concat([[0, 0, 0, 1]]));
      const toCam = camera.position.clone().sub(target).normalize().toArray();
      for (const {c, d} of corners) c.style.display = V.dot(V.unit(d), toCam) > 0.2 ? 'block' : 'none';
    }
    let tween = null;
    function lookFrom(d) {
      d = V.unit(d);
      let ph = Math.acos(Math.max(-1, Math.min(1, d[2]))), th = Math.atan2(d[1], d[0]);
      if (ph < 0.03 || ph > Math.PI - 0.06) th = -Math.PI / 2;              // top/bottom: +y up the screen
      ph = Math.min(Math.PI - 0.05, Math.max(0.02, ph));
      while (th - theta > Math.PI) th -= 2 * Math.PI;
      while (theta - th > Math.PI) th += 2 * Math.PI;
      tween = {t0: performance.now(), th0: theta, ph0: phi, th, ph};
    }
    function stepTween() {
      if (!tween) return;
      const k = Math.min(1, (performance.now() - tween.t0) / 350), e = k * k * (3 - 2 * k);
      theta = tween.th0 + (tween.th - tween.th0) * e; phi = tween.ph0 + (tween.ph - tween.ph0) * e;
      applyCam(); if (k >= 1) tween = null;
    }

    /* orbit controls: the old viewer's, same directions; start from the south-west */
    const ctr0 = bbox.isEmpty() ? new THREE.Vector3() : bbox.getCenter(new THREE.Vector3());
    const rad = bbox.isEmpty() ? 10 : Math.max(bbox.getSize(new THREE.Vector3()).length() / 2, 1);
    let target = ctr0.clone(), dist = rad * 2.2, theta = -3 * Math.PI / 4, phi = Math.PI / 3;
    function applyCam() {
      camera.position.set(target.x + dist * Math.sin(phi) * Math.cos(theta),
                          target.y + dist * Math.sin(phi) * Math.sin(theta),
                          target.z + dist * Math.cos(phi));
      camera.lookAt(target);
    }
    function storeyBox() {
      const box = new THREE.Box3();
      for (const mesh of group.children) if (mesh.visible && mesh.userData.cat !== 'site' && mesh.userData.cat !== 'context') box.expandByObject(mesh);
      return box.isEmpty() ? bbox : box;
    }
    function fit() {
      const b = storeyBox(); target = b.getCenter(new THREE.Vector3());
      dist = Math.max(b.getSize(new THREE.Vector3()).length() / 2, 1) * 2.2;
      if (ui.mode === 'plan') { phi = 0.02; theta = -Math.PI / 2; }       // plan: model +Y up the screen
      else { phi = Math.PI / 3; theta = -3 * Math.PI / 4; }
      applyCam();
    }
    function top() { fit(); }
    function zoomTo(key) {
      const mk = key && (meshOf['s:' + key] || placedGrp.children.find(m => m.userData.placed === key));
      if (!mk || !mk.visible) return;
      target = mk.position.clone(); dist = Math.max(rad * 1.6, 12); applyCam();
    }
    // #37: a sensor flies like Zoom to selection; anything else to the box of
    // what it lights up (a virtual sensor: its features of interest)
    function flyTo(hit) {
      if (!hit.key.startsWith('e:') && !hit.key.startsWith('v:')) return zoomTo(hit.key);
      const box = new THREE.Box3();
      for (const g of hit.highlight) if (meshOf[g]) box.expandByObject(meshOf[g]);
      if (box.isEmpty()) return;
      target = box.getCenter(new THREE.Vector3());
      dist = Math.max(box.getSize(new THREE.Vector3()).length() * 1.5, 4); applyCam();
    }
    let drag = null, gdrag = null;
    function handleAt(e) {
      if (!gizmo.visible) return null;
      setRay(e); gizmo.updateMatrixWorld(true);
      const hh = ray.intersectObjects(handles, false)[0];
      return hh ? hh.object.userData.axis : null;
    }
    renderer.domElement.addEventListener('mousedown', e => {
      const a = e.button === 0 ? handleAt(e) : null;
      if (a !== null) {
        // pixels per metre of the axis on screen, so the sensor follows the mouse
        const pt = selPlaced().position.point, r = renderer.domElement.getBoundingClientRect();
        const scr = v => { const q = new THREE.Vector3(...v).project(camera); return [(q.x + 1) / 2 * r.width, (1 - q.y) / 2 * r.height]; };
        const ax = axesOf(selPlaced())[a], end = V.add(pt, ax);
        const [x0, y0] = scr(pt), [x1, y1] = scr(end);
        gdrag = {a, ax, p0: pt.slice(), mx: e.clientX, my: e.clientY, sx: x1 - x0, sy: y1 - y0};
        return;
      }
      drag = {x: e.clientX, y: e.clientY, b: e.button, moved: false};
    });
    const onMove = e => {
      if (gdrag) {
        const {ax, p0, sx, sy} = gdrag, len2 = sx * sx + sy * sy;
        // an axis pointing at the camera has no screen length: move it with the mouse's height instead
        const t = len2 > 400 ? ((e.clientX - gdrag.mx) * sx + (e.clientY - gdrag.my) * sy) / len2
                             : -(e.clientY - gdrag.my) * dist / 600;
        let q = V.add(p0, V.mul(ax, t));
        // within 2 cm of a face, it sits on the face (distance 0)
        gdrag.snap = undefined;
        const sp = selPlaced(), a0 = gdrag.a, pl0 = sp && fixedPlane(sp, q, a0, gizmoAxes), ph0 = pl0 && planeHit(q, ax, pl0);
        if (ph0 && ph0.d < 0.02) q = V.add(q, V.mul(ax, ph0.s * ph0.d));
        else
        for (const s of [-1, 1]) { const hit = probe(q, ax, s, gizmoAxes); if (hit && hit.d < 0.02) { q = V.add(q, V.mul(ax, s * hit.d)); gdrag.snap = s; break; } }
        live = q; drawPlaced();
        return;
      }
      if (!drag) {
        if (e.target !== renderer.domElement) { tip.style.display = 'none'; return; }
        const a = handleAt(e);
        if (a !== null) {
          const r = view.getBoundingClientRect();
          tip.style.display = 'block'; tip.textContent = `drag to move along ${AX_N[a]}`;
          tip.style.left = (e.clientX - r.left + 12) + 'px'; tip.style.top = (e.clientY - r.top + 8) + 'px';
          renderer.domElement.style.cursor = 'grab'; return;
        }
        renderer.domElement.style.cursor = '';
        const hit = pick(e);
        if (hit) {
          const r = view.getBoundingClientRect();
          tip.style.display = 'block';
          tip.style.left = (e.clientX - r.left + 12) + 'px'; tip.style.top = (e.clientY - r.top + 8) + 'px';
          tip.textContent = hitLabel(hit);
        } else tip.style.display = 'none';
        return;
      }
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      if (drag.b === 2 || e.shiftKey) {
        const s = dist / 600;
        const right = new THREE.Vector3().subVectors(camera.position, target).cross(camera.up).normalize();
        target.addScaledVector(right, dx * s).addScaledVector(camera.up, dy * s);
      } else { theta -= dx * 0.008; phi = Math.min(Math.PI - 0.05, Math.max(0.02, phi - dy * 0.008)); }
      drag.x = e.clientX; drag.y = e.clientY; applyCam();
    };
    const onUp = e => {
      if (gdrag) {
        const g = gdrag; gdrag = null;
        const q = live; live = null;
        if (q) commitPoint(selPlaced(), q, g.snap !== undefined ? g.a : null, g.snap ?? null); else drawPlaced();
        return;
      }
      if (drag && !drag.moved && e.button === 0 && e.target === renderer.domElement) {
        if (ui.pick && ui.pick.refAxis !== undefined) {
          const hit = pickHit(e); if (hit) chooseFace(ui.pick.refAxis, hit);
          drag = null; return;
        }
        if (ui.pick && ui.pick.place !== undefined) {
          const hit = pickHit(e);
          if (hit) {
            const kind = ents[hit.object.userData.guid]?.kind;
            const face = ui.storey === 'OUT' && (kind === 'door' || kind === 'win')
              ? referenceFace(hit, null) : clickedFace(hit);
            if (face) placeAt(ui.pick.place, face);
          }
          drag = null; return;
        }
        const hit = pick(e);
        if (ui.pick) { const g = hit && !hit.userData.isMarker ? hit.userData.guid : null;
          if (g && ents[g] && ents[g].foi) finishPick(g); }
        else if (hit && hit.userData.isMarker) select(hit.userData.placed || hit.userData.sensor);
      }
      drag = null;
    };
    window.addEventListener('mousemove', onMove); window.addEventListener('mouseup', onUp);
    renderer.domElement.addEventListener('contextmenu', e => e.preventDefault());
    renderer.domElement.addEventListener('wheel', e => { e.preventDefault(); dist *= (e.deltaY > 0 ? 1.12 : 0.9); applyCam(); }, {passive: false});

    const ray = new THREE.Raycaster(), mou = new THREE.Vector2();
    function setRay(e) {
      const r = renderer.domElement.getBoundingClientRect();
      mou.x = ((e.clientX - r.left) / r.width) * 2 - 1; mou.y = -((e.clientY - r.top) / r.height) * 2 + 1;
      ray.setFromCamera(mou, camera);
    }
    function hitsAt(e) {
      const r = renderer.domElement.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return [];
      setRay(e);
      const cut = cutPlane.constant < 1e8 ? cutPlane.constant : Infinity;
      return ray.intersectObjects([...group.children, ...placedGrp.children].filter(m => m.visible), false)
        .filter(hh => !CUT_CATS.has(hh.object.userData.cat) || hh.point.z <= cut);   // clipped parts are not there
    }
    // placing: the first element surface under the mouse
    const pickHit = e => hitsAt(e).find(hh => refMeshes.includes(hh.object)) || null;
    function pick(e) {
      const hits = hitsAt(e);
      if (ui.pick && (ui.pick.place !== undefined || ui.pick.refAxis !== undefined)) return (pickHit(e) || {}).object || null;
      if (ui.pick) {
        const own = hits.filter(hh => !hh.object.userData.isMarker);
        const i = foiPick(own.map(hh => ({guid: hh.object.userData.guid, cat: hh.object.userData.cat, distance: hh.distance})), ents);
        return i === null ? null : own[i].object;
      }
      return (hits.find(hh => hh.object.userData.isMarker) || hits[0] || {}).object || null;
    }
    function hitLabel(o) {
      if (o.userData.placed && !o.userData.placed.startsWith('p:')) { const s = sensorBy.get(o.userData.placed); return sensorName(s) + ' · ' + where(s) + ' · measured on site'; }
      if (o.userData.placed) { const p = placed()[+o.userData.placed.slice(2)]; return (p?.sensor_id ? 'Sensor ' + p.sensor_id : 'New sensor') + ' · placed by measurement'; }
      if (o.userData.isMarker) { const s = sensorBy.get(o.userData.sensor); return sensorName(s) + ' · ' + where(s); }
      const e = ents[o.userData.guid];
      if (!e) return 'surroundings';
      return (KIND_WORD[e.kind] || e.kind) + ' ' + e.name + (ui.pick && e.foi ? ' · click to choose' : '');
    }
    function resize() {
      const w = view.clientWidth, hgt = view.clientHeight;
      if (!w || !hgt) return;
      renderer.setSize(w, hgt); camera.aspect = w / hgt; camera.updateProjectionMatrix();
    }
    new ResizeObserver(resize).observe(view);

    function applyVisibility() {
      const st = ui.storey, oneStorey = st !== 'ALL' && st !== 'OUT';
      const [base, max] = cutRange(st, storeyBy, storeyTops, bbox);
      ui.cut = Math.min(Math.max(ui.cut, 0), max);
      // Plan forces a storey cut; All can cut the whole building (20 Oct 2026)
      const cutting = st !== 'OUT' && (ui.cutOn || (oneStorey && ui.mode === 'plan'));
      cutPlane.constant = cutting ? base + ui.cut : 1e9;
      const selS = ui.sel && !ui.sel.startsWith('v:') ? sensorBy.get(ui.sel) : null;
      const lit = found();
      const owner = ui.pick || !ui.sel ? null : ui.sel.startsWith('v:')
        ? record.virtual_sensors[+ui.sel.slice(2)] : measuredOf(ui.sel) || deviceOf(ui.sel);
      const selectedFeatures = new Set(featureMeshes(effectiveFeature(owner?.channels[ui.open], ui.sel), ents));
      for (const mesh of group.children) {
        const u = mesh.userData;
        if (u.isMarker) {
          const s = sensorBy.get(u.sensor);
          let v = st === 'ALL' || (st === 'OUT' ? s.outdoors : (s.storey === st || (!s.storey && !s.outdoors)));
          mesh.visible = !!v && !ui.pick;
          const c = lit.has(u.sensor) ? FOUND : ui.sel === u.sensor ? SEL : (described(deviceOf(u.sensor)) ? MARKER_C : TODO_C);
          if (lit.has(u.sensor)) mesh.visible = !ui.pick;
          mesh.material.color.setHex(c); mesh.material.emissive.setHex(c);
          mesh.scale.setScalar(ui.sel === u.sensor || lit.has(u.sensor) ? 1.5 : 1);
          continue;
        }
        const e = ents[u.guid];
        // strict booleans: three.js hides an object only when visible === false
        let v = !ui.hidden.has(u.cat) || (!!ui.pick && ui.pick.place === undefined && ui.pick.refAxis === undefined && u.cat === 'space');
        // the roof is part of the building — hidden only while its own storey
        // is viewed, so the rooms under it can be seen (26 Sep 2026)
        if (u.cat === 'roof' && oneStorey && e && e.storey === st) v = false;
        let ghost = false;
        if (oneStorey) { if (!e || e.storey !== st) v = false; }
        else if (st === 'OUT') { if (u.cat !== 'site') ghost = true; }          // the building fades, the site stays
        const selected = selectedFeatures.has(u.guid), matched = lit.has(u.guid);
        const emphasized = selected || matched;
        // Search matches and the selected channel's feature stay visible across layers and storeys.
        mesh.visible = !!v || emphasized;
        const roomHi = selected && u.cat === 'space';
        const color = roomHi ? ROOM_HI : selected ? SEL : matched ? FOUND : u.baseColor;
        mesh.material.color.setHex(color);
        const op = roomHi ? ROOM_HI_OP : selected ? 0.85 : ghost ? Math.min(u.baseOp, 0.15) : matched ? 0.85 : u.baseOp;
        if (mesh.material.transparent !== op < 1) mesh.material.needsUpdate = true;
        mesh.material.opacity = op; mesh.material.transparent = op < 1; mesh.material.depthWrite = op >= 0.5 && !roomHi;
        // Highlighted geometry stays visible through walls and building cuts.
        mesh.material.depthTest = !emphasized; mesh.renderOrder = roomHi ? -1 : selected ? 11 : matched ? 10 : 0;
        const planes = emphasized ? [] : u.clip;
        for (const m of [mesh.material, ...mesh.children.map(c => c.material)])
          if (m.clippingPlanes?.length !== planes.length) { m.clippingPlanes = planes; m.needsUpdate = true; }
      }
      const mk = selS && meshOf['s:' + selS.guid];
      halo.visible = !!(mk && mk.visible); if (mk) halo.position.copy(mk.position);
      drawPlaced();
    }
    /* a detached root only pauses the loop: Jupyter renders a widget before
       attaching it and detaches outputs scrolled out of view (20 Oct 2026:
       disposing here left the 3D view blank for good). The view's owner
       ends it through dispose(), anywidget's cleanup. */
    let frame = 0, ended = false;
    (function loop() {
      if (ended) return;
      frame = requestAnimationFrame(loop);
      if (!root.isConnected) return;
      renderer.clear(); renderer.render(scene, camera); renderer.clearDepth(); renderer.render(overlay, camera);
      stepTween(); syncCube(); placeRoomLabels(); placeDimLabels();
    })();
    function dispose() {
      ended = true; cancelAnimationFrame(frame);
      window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp);
      window.removeEventListener('mousemove', onCubeMove); window.removeEventListener('mouseup', onCubeUp);
      renderer.dispose();
    }
    resize(); applyCam();
    view.__spo3d = {group, ents, scene, camera, renderer, placedGrp, dims, gizmo, meshOf, probe, cutPlane};   // inspection hook for tests
    const pinned = (p, a) => (p && pinsOf(p)[a]) || null;
    const movePoint = q => { const p = selPlaced(); if (p?.position?.point) commitPoint(p, q); };
    return {fit, top, zoomTo, flyTo, applyVisibility, cutRange: () => cutRange(ui.storey, storeyBy, storeyTops, bbox), catCount, roomAt, setDistance, flipSide, axesOf, sideOf, movePoint,
            releaseFace, pinned, isFixed, dispose,
            closeEditor: () => closeEditor(false)};
  }
  return () => { disposed = true; headerResize.disconnect(); viewToolsResize.disconnect(); scene3d?.dispose(); };
}
