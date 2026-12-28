/* The dashboard: adds up whatever part of the numbers a person picks. It works in the browser, on what the Dashboard maker packed, and sends nothing anywhere.
   A board is one number. Its `ways` are the ways to split it, with the `names` in each and the `code` of the name that each thing has. Its `values` hold every thing and date. */
const make = (tag, set = {}, ...inside) => {
  const e = document.createElement(tag);
  for (const k in set) k in e ? e[k] = set[k] : e.setAttribute(k, set[k]);
  e.append(...inside.filter(x => x != null));
  return e;
};
const unpack = async (text, Kind) => {
  const raw = Uint8Array.from(atob(text), c => c.charCodeAt(0));
  return new Kind(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer());
};
const many = (v, whole) => v == null ? '' : Math.abs(v) >= 1e7 ? (v / 1e6).toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + 'M' : Math.abs(v) >= (whole ? 10 : 100) || v === Math.round(v) ? Math.round(v).toLocaleString('en') : (+v.toPrecision(3)).toLocaleString('en');
const change = (now, was) => was > 0 && now != null ? now / was - 1 : null;
const same = c => Math.abs(c) < .005;
const arrow = c => c == null ? '' : same(c) ? 'the same' : `${c > 0 ? '▲' : '▼'} ${Math.abs(c) > 9.99 ? 'over 999' : Math.round(Math.abs(100 * c))}%`;
const capital = x => x[0].toUpperCase() + x.slice(1);
const byName = (a, b) => a.localeCompare(b, 'en', {numeric: true});

async function dashboard(root, boards, focus) {
  const FEW = 12, MOST = 300, LISTED = 200;                    // rows in a table at first, rows at most, and names in a filter
  for (const b of boards) {
    b.steps = b.real.length + b.ahead.length;
    b.values = await unpack(b.values, Float32Array);
    const code = await unpack(b.codes, Int32Array), own = b.ways.filter(w => w.own);
    b.ways.forEach((w, k) => { w.code = code.subarray(k * b.things, (k + 1) * b.things); });
    if (own.length > 1) b.ways.push({key: '*', name: own.map(w => w.name).join(' and '), names: Array.from({length: b.things}, (_, i) => own.map(w => w.names[w.code[i]]).join(', ')), code: Int32Array.from({length: b.things}, (_, i) => i)});
    b.whole = b.values.every((v, k) => k % b.steps >= b.real.length || v === Math.round(v));     // nobody expects 69.3 deliveries
    b.year = Math.round((b.step <= 7 ? 364 : 365.25) / Math.max(b.step, 7));
  }
  const ways = new Map();                                      // what can be picked, over all numbers
  for (const b of boards) for (const w of b.ways) if (w.key !== '*') {
    const at = ways.get(w.key) || {key: w.key, name: w.name, file: w.file, boards: 0};
    at.boards++; ways.set(w.key, at);
  }
  const kinds = [...ways.values()].sort((a, b) => b.boards - a.boards), twice = kinds.filter(w => kinds.some(x => x !== w && x.name === w.name));
  for (const w of twice) w.name += ` (${w.file})`;

  // What a person picked. It is also in the address, so that a view can be kept as a bookmark
  const at = {pick: new Map(), number: boards[0].number, days: 28, split: null, next: null, sort: 'now', up: false, all: false, draw: []};
  const readAddress = () => {
    at.pick.clear();
    for (const [k, v] of new URLSearchParams(location.hash.slice(1))) {
      if (k === 'number') at.number = boards.some(b => b.number === v) ? v : at.number;
      else if (k === 'days') at.days = +v || 28;
      else if (ways.has(k)) at.pick.set(k, new Set([...(at.pick.get(k) || []), v]));
    }
  };
  const writeAddress = () => {
    const say = new URLSearchParams();
    for (const [k, names] of at.pick) for (const n of names) say.append(k, n);
    if (at.number !== boards[0].number) say.set('number', at.number);
    if (at.days !== 28) say.set('days', at.days);
    try { history.replaceState(null, '', `#${say}`); } catch { /* some viewers do not allow it, and nothing depends on it */ }
  };
  const list = (key, names) => { const all = [...names], kind = ways.get(key).name; return all.length > 3 ? `${kind} (${all.length} of them)` : all.every(n => n.startsWith(kind)) ? all.join(', ') : `${kind} ${all.join(', ')}`; };
  const picked = b => [...at.pick].filter(([key]) => b.ways.some(w => w.key === key));
  const lacks = b => [...at.pick.keys()].filter(key => !b.ways.some(w => w.key === key)).map(key => ways.get(key).name);

  // Sums
  const inside = (b, but) => {                                 // which things belong to what is picked. A number that knows nothing about stores is not cut by store
    const use = new Uint8Array(b.things).fill(1);
    for (const [key, names] of at.pick) {
      const mine = b.ways.filter(w => w.key === key), yes = mine.map(w => w.names.map(n => names.has(n)));
      if (key !== but && mine.length) for (let i = 0; i < b.things; i++) if (use[i] && !mine.some((w, k) => yes[k][w.code[i]])) use[i] = 0;
    }
    return use;
  };
  const total = (b, use) => {
    const out = new Float64Array(b.steps);
    for (let i = 0; i < b.things; i++) if (use[i]) for (let t = 0, p = i * b.steps; t < b.steps; t++) out[t] += b.values[p + t];
    return out;
  };
  const period = b => Math.max(1, Math.round(at.days / Math.max(b.step, 7)));
  const figures = (b, x, p = 0) => {                           // now, before, a year ago, and next: added up over the period, or how it is at the end of it
    const n = b.real.length, k = period(b);
    const over = end => {
      if (end < (b.level ? 1 : k) || end > b.steps) return null;
      let sum = b.level ? x[p + end - 1] : 0;
      for (let t = end - k; !b.level && t < end; t++) sum += x[p + t];
      return sum;
    };
    return {now: over(n), before: over(n - k), year: over(n - b.year), next: over(n + k)};
  };
  const words = b => {
    const k = period(b), s = b.step, one = s <= 7 ? 'week' : s > 27 && s < 32 ? 'month' : s > 80 && s < 100 ? 'quarter' : s > 360 && s < 370 ? 'year' : '';
    return one ? k === 1 ? one : `${k} ${one}s` : `${Math.round(s * k)} days`;
  };
  const whole = w => /^\d/.test(w) ? w : `a ${w}`;             // a month, and 4 weeks
  const usual = (b, use, miss) => {                            // how far off the forecast usually is, or how far its range reaches, if that was measured for exactly these things
    const p = picked(b), pair = b.ways.find(w => w.key === '*');
    if (!p.length) return Object.values(miss[''] || {})[0] ?? null;
    if (pair && miss['*'] && use.reduce((s, v) => s + v, 0) === 1) return miss['*'][pair.names[use.indexOf(1)]] ?? null;
    return p.length === 1 && p[0][1].size === 1 && b.ways.filter(w => w.key === p[0][0]).length === 1 ? (miss[p[0][0]] || {})[[...p[0][1]][0]] ?? null : null;
  };
  const empty = (b, use) => Object.entries(b.out).filter(([i]) => use[i]).sort((x, y) => x[1] < y[1] ? -1 : 1);

  // The filters
  const row = make('div', {className: 'filters'}), shut = () => row.querySelectorAll('.panel').forEach(p => { p.hidden = true; p.previousSibling.setAttribute('aria-expanded', false); });
  const choose = (key, names) => { names.size ? at.pick.set(key, names) : at.pick.delete(key); show(); };
  const filter = w => {
    const button = make('button', {type: 'button', 'aria-expanded': false}), find = make('input', {type: 'search', placeholder: `Find a ${w.name}`, 'aria-label': `Find a ${w.name}`});
    const names = make('div', {className: 'names'}), panel = make('div', {className: 'panel', hidden: true}, find, names);
    const tick = (name, on) => { const now = new Set(at.pick.get(w.key)); on ? now.add(name) : now.delete(name); choose(w.key, now); };
    find.oninput = () => {                                     // only the names that are left with the other filters, and what is picked already
      const mine = at.pick.get(w.key) || new Set(), there = new Set(mine), part = find.value.trim().toLowerCase();
      for (const b of boards) for (const x of b.ways) if (x.key === w.key) inside(b, w.key).forEach((yes, i) => yes && there.add(x.names[x.code[i]]));
      const all = [...there].filter(n => n.toLowerCase().includes(part)).sort((a, b) => mine.has(b) - mine.has(a) || byName(a, b));
      names.replaceChildren(...all.slice(0, LISTED).map(n => make('label', {}, make('input', {type: 'checkbox', checked: mine.has(n), onchange: e => tick(n, e.target.checked)}), n)),
        all.length > LISTED ? make('p', {className: 'quiet'}, `${all.length - LISTED} more. Type a part of the name.`) : all.length ? '' : make('p', {className: 'quiet'}, 'There is none with that name.'));
    };
    button.onclick = () => { const open = panel.hidden; shut(); if (open) { panel.hidden = false; button.setAttribute('aria-expanded', true); find.value = ''; find.oninput(); find.focus(); } };
    w.show = () => { const n = [...(at.pick.get(w.key) || [])]; button.textContent = `${capital(w.name)}: ${n.length === 0 ? 'all' : n.length === 1 ? n[0] : `${n.length} picked`}`; button.classList.toggle('on', n.length > 0); };
    return make('div', {className: 'pick'}, button, panel);
  };
  const far = Math.max(28, ...boards.map(b => 7 * Math.round(b.ahead.length * Math.max(b.step, 7) / 7))), spans = [...new Set([28, 84, 182].filter(d => d < far).concat(far))].sort((a, b) => a - b);
  const monthly = boards.every(b => b.step >= 28);
  const span = make('select', {'aria-label': 'Over how long', onchange: e => { at.days = +e.target.value; show(); }}, ...spans.map(d => make('option', {value: d}, monthly ? `${Math.round(d / 28) > 1 ? `${Math.round(d / 28)} months` : '1 month'} at a time` : `${d / 7} weeks at a time`)));
  const clear = make('button', {type: 'button', className: 'link', onclick: () => { at.pick.clear(); show(); }}, 'Show everything');
  row.append(...kinds.map(filter), span, clear);
  document.addEventListener('click', e => { if (document.contains(e.target) && !e.target.closest('.pick')) shut(); });
  document.addEventListener('keydown', e => { const open = e.key === 'Escape' && row.querySelector('.panel:not([hidden])'); if (open) { shut(); open.previousSibling.focus(); } });

  // One card for each number
  const tiles = make('div', {className: 'tiles'});
  const spark = (b, x) => {
    const n = b.real.length, from = Math.max(0, n - Math.round(b.year / 2)), part = [...x.slice(from)], high = Math.max(...part, 1e-9), low = Math.min(...part, 0), W = 200, H = 38;
    const s = document.createElementNS(NS, 'svg'), look = {fill: 'none', stroke: 'var(--blue)', 'stroke-width': 2, 'vector-effect': 'non-scaling-stroke'};
    for (const [k, v] of Object.entries({viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', 'aria-hidden': true})) s.setAttribute(k, v);
    const path = (a, z) => part.slice(a, z).map((v, i) => `${i ? 'L' : 'M'}${((i + a) / (part.length - 1 || 1) * W).toFixed(1)} ${(H - 3 - (v - low) / (high - low || 1) * (H - 6)).toFixed(1)}`).join('');
    add(s, 'path', {d: path(0, n - from), ...look});
    if (b.ahead.length) add(s, 'path', {d: path(n - from - 1), ...look, 'stroke-dasharray': '4 3'});
    return s;
  };
  const tile = b => {
    const use = inside(b), f = figures(b, total(b, use)), w = words(b), out = empty(b, use).length, small = (...x) => make('span', {className: 'small'}, ...x);
    const against = (was, name) => { const c = change(f.now, was); return c == null ? null : small(make('b', {}, arrow(c)), ` ${same(c) ? 'as' : 'vs'} ${name}`); }, then = change(f.next, f.now);
    return make('button', {type: 'button', className: 'tile', 'aria-pressed': b.number === at.number, onclick: () => { at.number = b.number; at.next = null; show(); if (closer.getBoundingClientRect().top > .8 * innerHeight) closer.scrollIntoView({behavior: 'smooth'}); }},
      make('span', {className: 'what'}, capital(b.name)), make('span', {className: 'big'}, many(f.now) || '-'), small(b.level ? `on ${day(Date.parse(b.today))}` : `in the last ${w}`),
      against(f.before, b.level ? `${whole(w)} ago` : `the ${w} before`), against(f.year, 'a year ago'), spark(b, total(b, use)),
      f.next == null ? null : small(b.level ? `In ${whole(w)}: ` : `Next ${w}: `, make('b', {}, many(f.next, b.whole)), then == null ? '' : ` (${arrow(then)})`),
      out ? make('span', {className: 'flag'}, `${out} should run out within 4 weeks`) : null,
      lacks(b).length ? small(`Not split by ${lacks(b).join(' or ')}`) : null);
  };

  // A closer look at one of them
  const closer = document.getElementById('closer');
  const plot = (b, use) => {
    const x = total(b, use), n = b.real.length, from = Math.max(0, n - b.year), dates = [...b.real, ...b.ahead], ago = [], box = make('div', {className: 'chart'}), miss = usual(b, use, b.miss), off = usual(b, use, b.reach);
    for (let t = Math.max(from, b.year); t < b.steps; t++) ago.push([dates[t], x[t - b.year]]);
    const points = (a, z) => dates.slice(a, z).map((d, i) => [d, x[a + i]]);
    at.draw.push(() => draw(box, {title: b.name, real: points(from, n), ahead: points(n), off: off || [0, 0], ago}));
    return {box, miss, off, ago: ago.length};
  };
  const split = (b, use) => {
    const some = b.ways.filter(w => new Set(w.names).size > 1), way = some.find(w => w.key + w.name === at.split) || some.find(w => !at.pick.has(w.key)) || some[0];
    if (!way) return null;
    const got = new Map(), all = new Map(), kept = ['now', 'before', 'year', 'next'];
    for (let i = 0; i < b.things; i++) {
      const name = way.names[way.code[i]];
      all.set(name, (all.get(name) || 0) + 1);
      if (!use[i]) continue;
      const f = figures(b, b.values, i * b.steps), r = got.get(name) || {name, count: 0, now: 0, before: 0, year: 0, next: 0, out: 0};
      for (const k of kept) r[k] = r[k] == null || f[k] == null ? null : r[k] + f[k];
      r.count++; r.out += b.out[i] ? 1 : 0; got.set(name, r);
    }
    const rows = [...got.values()], w = words(b), off = b.miss[way.key] || {}, pct = v => v == null ? '' : `${Math.round(100 * v)}%`;
    for (const r of rows) Object.assign(r, {was: change(r.now, r.before), ago: change(r.now, r.year), then: change(r.next, r.now), off: r.count === all.get(r.name) ? off[r.name] ?? null : null});
    const columns = [['name', capital(way.name)], ['now', b.level ? 'Now' : `Last ${w}`, many], ['was', b.level ? `vs ${whole(w)} ago` : `vs the ${w} before`, arrow], ['ago', 'vs a year ago', arrow], ['next', b.level ? `In ${whole(w)}` : `Next ${w}`, v => many(v, b.whole)],
      ['then', 'Change', arrow], ['off', 'Forecast usually off by', pct], ['out', 'Run out', v => v ? many(v) : '']].filter(([k]) => k === 'name' || rows.some(r => k === 'out' ? r.out : r[k] != null));
    const sort = columns.some(([k]) => k === at.sort) ? at.sort : 'now', turn = at.up ? 1 : -1, high = Math.max(...rows.map(r => r.now || 0), 1e-9);
    rows.sort((x, y) => sort === 'name' ? turn * byName(x.name, y.name) : (x[sort] == null) - (y[sort] == null) || turn * (x[sort] - y[sort]));
    const first = r => make('td', {}, way.key === '*' || r.name.startsWith('(') ? r.name : make('button', {type: 'button', title: `Only ${way.name} ${r.name}`, onclick: () => choose(way.key, new Set([r.name]))}, r.name), make('span', {className: 'bar', style: `width:${100 * Math.max(r.now || 0, 0) / high}%`}));
    const head = ([k, text]) => make('th', {'aria-sort': sort !== k ? 'none' : at.up ? 'ascending' : 'descending'}, make('button', {type: 'button', onclick: () => { at.up = sort === k ? !at.up : k === 'name'; at.sort = k; show(); }}, text));
    const save = () => {
      const quote = v => v == null ? '' : typeof v === 'number' ? +v.toPrecision(6) : `"${v.replaceAll('"', '""')}"`, text = [columns.map(([, h]) => quote(h)), ...rows.map(r => columns.map(([k]) => quote(r[k])))].map(r => r.join(',')).join('\r\n');
      const a = make('a', {href: URL.createObjectURL(new Blob(['\ufeff' + text.replaceAll('\u00a0', ' ')], {type: 'text/csv'})), download: `${b.name} by ${way.name}.csv`.replace(/[^\w ().-]/g, '')});
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    };
    return make('div', {className: 'box'},
      make('div', {className: 'row'}, make('select', {'aria-label': 'Split by', onchange: e => { at.split = e.target.value; at.all = false; show(); }}, ...some.map(x => make('option', {value: x.key + x.name, selected: x === way}, `Split by ${x.name}`))),
        make('button', {type: 'button', className: 'link', onclick: save}, 'Save these rows for Excel')),
      make('div', {className: 'scroll'}, make('table', {className: 'split'}, make('tr', {}, ...columns.map(head)), ...rows.slice(0, at.all ? MOST : FEW).map(r => make('tr', {}, first(r), ...columns.slice(1).map(([k, , say]) => make('td', {}, say(r[k]))))))),
      rows.length > FEW ? make('button', {type: 'button', className: 'link', onclick: () => { at.all = !at.all; show(); }}, at.all ? `Only the first ${FEW}` : rows.length > MOST ? `Show the first ${MOST} of ${many(rows.length)}` : `Show all ${rows.length}`) : null);
  };
  const look = () => {
    at.draw = [];
    const b = boards.find(x => x.number === at.number), use = inside(b), main = plot(b, use), others = boards.filter(o => o !== b && o.real.length > 1), next = others.find(o => o.number === (at.next ?? b.near.find(n => others.some(x => x.number === n))));
    const every = b.step <= 7 ? 'week' : b.step > 27 && b.step < 32 ? 'month' : 'step', key = (name, text) => make('span', {className: name}, text), quiet = text => make('p', {className: 'quiet'}, text);
    const nextTo = others.length ? make('label', {}, 'Next to ', make('select', {onchange: e => { at.next = e.target.value; show(); }}, make('option', {value: '-', selected: !next}, 'nothing'), ...others.map(o => make('option', {value: o.number, selected: o === next}, o.name)))) : null;
    const inBox = [make('div', {className: 'row'}, make('h2', {}, [capital(b.name), ...picked(b).map(p => list(...p))].join(', ')), nextTo), main.box,
      make('div', {className: 'keys'}, key('', `${b.level && b.step < 7 ? 'at the end of' : 'for'} each ${every}`), b.ahead.length ? key('ahead', `forecast${main.miss ? `, usually off by ${Math.round(100 * main.miss)}%` : ''}`) : null, main.off && Math.max(...main.off) > .005 ? key('range', `about 8 out of 10 ${every}s should end up in here`) : null, main.ago ? key('ago', 'a year before') : null)];
    if (b.ahead.length && main.miss == null && picked(b).length) inBox.push(quiet('For this part it was not measured how far off the forecast usually is.'));
    if (next) inBox.push(quiet(`${capital(next.name)}${lacks(next).length ? `, not split by ${lacks(next).join(' or ')}` : ''}`), plot(next, inside(next)).box);
    const out = empty(b, use), pair = b.ways.find(w => w.key === '*') || b.ways[0];
    const soon = out.length ? make('div', {className: 'box'}, make('h2', {}, `Should run out within 4 weeks: ${out.length}`),
      make('table', {}, ...out.slice(0, FEW).map(([i, d]) => make('tr', {}, make('td', {}, pair.names[pair.code[i]]), make('td', {}, day(Date.parse(d)))))), out.length > FEW ? quiet(`These are the first ${FEW}. Use the filters to see the others.`) : null) : null;
    closer.replaceChildren(make('div', {className: 'box'}, ...inBox.filter(Boolean)), ...[soon, split(b, use)].filter(Boolean));
    at.draw.forEach(f => f());
  };

  // The lines of the story that are about what is picked
  const lines = [...document.querySelectorAll('[data-number]')], note = document.getElementById('about'), folds = new Set(lines.map(e => e.parentElement.closest('details')).filter(Boolean));
  const fits = e => {                                          // is everything in the group of this line part of what is picked?
    const b = e.dataset.by && boards.find(x => x.number === e.dataset.number), cut = e.dataset.by.split('|'), values = cut.length > 1 ? e.dataset.group.split(', ') : [e.dataset.group];
    const mine = b ? cut.map(c => b.ways.find(w => w.column === c)) : [];
    if (!b || !mine.every(Boolean) || picked(b).length < at.pick.size) return false;
    const use = inside(b), group = [...use.keys()].filter(i => mine.every((w, k) => w.names[w.code[i]] === values[k]));
    return group.length > 0 && group.every(i => use[i]);
  };
  const about = () => {
    lines.forEach(e => { e.hidden = at.pick.size > 0 && !fits(e); });
    const left = lines.filter(e => !e.hidden).length;
    document.getElementById('whole').hidden = at.pick.size > 0;           // that part is about everything
    for (const f of folds) { const some = [...f.querySelectorAll('[data-number]')].some(e => !e.hidden); f.hidden = !some; f.open = at.pick.size > 0 && some; }
    note.hidden = !at.pick.size;
    note.textContent = `${left || 'None'} of the ${lines.length} lines ${left > 1 ? 'are' : 'is'} about ${[...at.pick].map(p => list(...p)).join(', ')}. The cards and the table show how it is going there.`;
  };

  const show = () => {
    const held = [tiles, closer].find(x => x.contains(document.activeElement)), parts = () => [...held.querySelectorAll('button, select')], place = held && parts().indexOf(document.activeElement);
    kinds.forEach(w => w.show()); span.value = at.days; clear.hidden = !at.pick.size;
    tiles.replaceChildren(...boards.map(tile)); look(); about(); writeAddress();
    if (held) parts()[place]?.focus({preventScroll: true});    // so that it also works without a mouse
  };
  readAddress();
  if (!at.pick.size) for (const [k, v] of focus) if (ways.has(k)) at.pick.set(k, new Set([...(at.pick.get(k) || []), v]));           // what a person wants to see first
  if (!spans.includes(at.days)) at.days = 28;
  root.append(row, tiles); show();
  addEventListener('hashchange', () => { readAddress(); show(); });
  addEventListener('resize', () => at.draw.forEach(f => f()));
}
const packed = document.getElementById('boards');
if (packed) dashboard(document.getElementById('dashboard'), JSON.parse(packed.textContent), JSON.parse(document.getElementById('focus').textContent)).catch(error => {
  console.error(error);
  document.getElementById('dashboard').textContent = 'This browser cannot show the dashboard. A newer one can. Everything else is on this page.';
});
