/* The map of the network: who sends what to whom. Pick a split of the work, a plant that stands still, a place or an item. It works in the browser, on what the agents wrote down.
   D.places: [code, what a list says about it, role]. D.items: names. D.legs: [from, to, way, low, usual, high, price]. D.splits: {name: {cost, saves, day, slow, links: [item, from, to, pieces a week, way], made, stops}} */
if (document.getElementById('network')) {
  const D = JSON.parse(document.getElementById('network').textContent), $ = id => document.getElementById(id), KINDS = ['supplier', 'plant', 'warehouse', 'store'].filter(r => D.places.some(p => p[2] === r));
  const HEAD = {supplier: 'Suppliers', plant: 'Plants', warehouse: 'Warehouses', store: 'Places that sell or use it'}, COLOURS = ['sea', 'air', 'rail', 'road'];
  const make = (tag, set = {}, ...inside) => { const e = document.createElement(tag); for (const k in set) k in e ? e[k] = set[k] : e.setAttribute(k, set[k]); e.append(...inside.flat().filter(x => x != null)); return e; };
  const role = k => D.places[k][2], short = k => D.places[k][0], full = k => D.places[k][1] ? `${short(k)}, ${D.places[k][1]}` : short(k), num = x => x >= 10 || x === Math.round(x) ? Math.round(x).toLocaleString('en') : x.toFixed(1);
  const pc = x => x < .001 ? 'less than 0.1%' : x < .0995 ? `${(100 * x).toFixed(1)}%` : `${Math.round(100 * x)}%`, names = Object.keys(D.splits), sum = (a, f) => a.reduce((s, x) => s + f(x), 0);
  const known = {sea: /sea|ship|ocean|vessel|boat|fcl|lcl/i, air: /air|plane|fly|courier/i, rail: /rail|train/i, road: /road|truck|lorry|van/i}, colour = {};
  D.ways.forEach(w => { colour[w] = Object.keys(known).find(k => known[k].test(w) && !Object.values(colour).includes(k)); });
  D.ways.forEach(w => { colour[w] ||= COLOURS.find(c => !Object.values(colour).includes(c)) || 'road'; });
  const legs = {};
  D.legs.forEach(l => { ((legs[`${l[0]}>${l[1]}`] ||= {})[l[2]] = l); });
  const parts = {}, usedIn = {};
  D.recipe.forEach(([i, j]) => { (parts[i] ||= []).push(j); (usedIn[j] ||= []).push(i); });
  const at = {split: names[0], stop: null, item: null, place: null};
  const now = () => D.splits[at.split], makes = (i, p) => now().made.some(m => m[0] === i && m[1] === p);

  const chain = start => {                                     // everything before and after these links, also through what goes into what
    const L = now().links, on = new Set(start), up = [...start], down = [...start];
    const add = (k, list) => { if (!on.has(k)) { on.add(k); list.push(k); } };
    while (up.length) { const [i, a] = L[up.shift()], want = new Set(makes(i, a) ? parts[i] || [] : [i]); for (const j of [...want]) if (makes(j, a)) (parts[j] || []).forEach(x => want.add(x)); L.forEach((l, k) => l[2] === a && want.has(l[0]) && add(k, up)); }
    while (down.length) { const [i, , b] = L[down.shift()], out = new Set([i]); for (const j of usedIn[i] || []) if (makes(j, b)) { out.add(j); (usedIn[j] || []).forEach(x => makes(x, b) && out.add(x)); } L.forEach((l, k) => l[1] === b && out.has(l[0]) && add(k, down)); }
    return on;
  };
  const shown = () => {
    const L = now().links, all = L.map((_, k) => k);
    return at.item != null ? chain(all.filter(k => L[k][0] === at.item)) : at.place != null ? chain(all.filter(k => L[k][1] === at.place || L[k][2] === at.place)) : new Set(all);
  };

  const map = () => {
    const box = $('map'), W = box.clientWidth - 4;
    if (!W) return;                                            // it is in a fold that is still closed
    const small = W < 620, n = Math.max(KINDS.length - 1, 1), nw = small ? Math.min(82, W / KINDS.length - 14) : Math.min(140, W * .17), cols = KINDS.map(r => D.order.filter(k => role(k) === r)), most = Math.max(...cols.map(c => c.length));
    const tall = most <= 14, nh = tall ? 38 : 22, gap = tall ? 12 : 6, top = 28, H = top + most * (nh + gap), pos = {};
    box.textContent = '';
    const s = add(box, 'svg', {viewBox: `-2 0 ${W + 4} ${H + 2}`, height: H + 2, role: 'group', 'aria-label': 'Map of the network'});
    cols.forEach((c, i) => { const x = i * (W - nw) / n; add(s, 'text', {x: i === n ? W : x, y: 14, class: 'h', 'text-anchor': i === n ? 'end' : 'start'}, small ? HEAD[KINDS[i]].split(' ')[0] : HEAD[KINDS[i]]); c.forEach((k, j) => { pos[k] = [x, top + (H - top) * (j + .5) / c.length - nh / 2]; }); });
    const L = now().links, on = shown(), some = at.item != null || at.place != null, lines = {}, size = {};
    L.forEach(([i, a, b, v, way], k) => { const o = lines[`${a}>${b}>${way}`] ||= {a, b, way, all: 0, mine: 0, items: []}; o.all += v; if (on.has(k)) { o.mine += v; o.items.push([i, v]); } });
    const list = Object.values(lines).sort((x, y) => (x.mine > 0) - (y.mine > 0)), kind = o => role(o.a) + role(o.b);
    list.forEach(o => { size[kind(o)] = Math.max(size[kind(o)] || 0, o.all); });
    const back = add(s, 'g', {}), hits = add(s, 'g', {});
    for (const o of list) {
      const [x1, y1] = pos[o.a], [x2, y2] = pos[o.b], a = y1 + nh / 2, b = y2 + nh / 2, m = (x1 + nw + x2) / 2, side = small ? 22 : 56, cut = at.stop === o.a, yes = o.mine > 0;
      const d = x1 === x2 ? `M${x1} ${a}C${x1 - side} ${a} ${x2 - side} ${b} ${x2} ${b}` : `M${x1 + nw} ${a}C${m} ${a} ${m} ${b} ${x2} ${b}`, w = 1 + (small || !tall ? 5 : 9) * Math.sqrt((yes ? o.mine : o.all) / (size[kind(o)] || 1));
      add(back, 'path', {d, class: 'leg', stroke: `var(--${colour[o.way]})`, 'stroke-width': w.toFixed(1), opacity: yes ? cut ? .35 : some ? .9 : .6 : .06, ...(cut ? {'stroke-dasharray': '2 10'} : {})});
      if (yes && !cut && some) Object.keys(legs[`${o.a}>${o.b}`] || {}).filter(x => x !== o.way).forEach(x => add(back, 'path', {d, class: 'leg', stroke: `var(--${colour[x]})`, 'stroke-width': 2.5, 'stroke-dasharray': '1 7', transform: `translate(0 ${-w / 2 - 3})`}));
      if (yes) { const h = add(hits, 'path', {d, class: 'hit'}); h.onpointermove = h.onpointerdown = e => tip(e, o); h.onpointerleave = () => $('maptip')?.remove(); }
    }
    const hurt = at.stop != null ? now().stops[at.stop].stores : {};
    for (const k of cols.flat()) {
      const [x, y] = pos[k], h = hurt[k], stops = at.stop === k, g = add(s, 'g', {class: `node${at.place === k ? ' on' : ''}${stops ? ' stop' : ''}`, tabindex: 0, role: 'button', 'aria-pressed': at.place === k, 'aria-label': full(k)});
      add(g, 'rect', {class: 'b', x, y, width: nw, height: nh, rx: 6});
      const second = h ? `${small ? '' : 'misses '}${pc(h[0])}` : stops ? small ? 'stopped' : 'stands still' : D.places[k][1], two = tall && second;
      add(g, 'text', {x: x + 8, y: y + (two ? 16 : nh / 2 + 5), class: 'h'}, short(k).slice(0, small ? 10 : 18));
      if (two) add(g, 'text', {x: x + 8, y: y + 31, class: h ? 'bad' : 'q'}, second.slice(0, small ? 11 : 20));
      if (h) add(g, 'rect', {x, y: y + nh - 4, width: Math.max(nw * Math.min(2 * h[0], 1), 3), height: 4, fill: 'var(--bad)'});
      g.onclick = () => { at.place = at.place === k ? null : k; at.item = null; show(); };
      g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); g.onclick(); [...document.querySelectorAll('.node')].find(x => x.getAttribute('aria-label') === full(k))?.focus(); } };
    }
  };
  const price = l => l[6] == null ? '' : `, ${l[6].toFixed(2)} a piece`, way = l => `${l[2] ? `by ${l[2]}, ` : ''}${l[3]} to ${l[5]} days${price(l)}`;
  const tip = (e, o) => {
    let t = $('maptip');
    if (!t) $('map').append(t = make('div', {id: 'maptip', className: 'tip'}));
    const box = $('map').getBoundingClientRect(), all = legs[`${o.a}>${o.b}`] || {}, others = Object.keys(all).filter(x => x !== o.way), top = o.items.sort((x, y) => y[1] - x[1]);
    t.replaceChildren(make('b', {}, `${short(o.a)} to ${short(o.b)}`), all[o.way] ? way(all[o.way]) : '', ...others.flatMap(x => [make('br'), `also ${way(all[x])}`]), make('br'), `${num(o.mine)} a week: ${top.slice(0, 3).map(x => D.items[x[0]]).join(', ')}${top.length > 3 ? ` and ${top.length - 3} more` : ''}`);
    t.style.whiteSpace = 'normal'; t.style.maxWidth = '270px'; t.style.left = `${Math.min(Math.max(e.clientX - box.left - 120, 0), box.width - Math.min(270, box.width))}px`; t.style.top = `${e.clientY - box.top + 16}px`;
  };

  // The side: what is picked
  const bars = o => { const all = sum(Object.values(o), x => x); return Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, v]) => make('div', {className: 'share'}, make('span', {}, short(k)), make('i', {style: `width:${v / all * 100}%`}), make('span', {}, `${Math.round(v / all * 100)}%`))); };
  const quiet = text => make('p', {className: 'quiet'}, text), pick = i => make('button', {type: 'button', onclick: () => { at.item = i; at.place = null; show(); }}, D.items[i]);
  const table = (title, L, other, word) => L.length ? [make('h3', {}, title), make('div', {className: 'scroll'}, make('table', {}, ...[...L].sort((a, b) => b[3] - a[3]).slice(0, 12).map(l => make('tr', {}, make('td', {}, pick(l[0])), make('td', {className: 'words'}, other == null ? `${short(l[1])} to ${short(l[2])}` : `${word} ${short(l[other])}`), make('td', {}, `${num(l[3])} a week`))))), L.length > 12 ? quiet(`These are the largest 12 of ${L.length}.`) : null] : [];
  const madeIn = (p, i) => { const L = now().links, out = {}; L.filter(l => l[2] === p && (i == null || l[0] === i)).forEach(l => { if (role(l[1]) === 'warehouse') { const from = L.filter(z => z[2] === l[1] && z[0] === l[0]), all = sum(from, z => z[3]); from.forEach(z => { out[z[1]] = (out[z[1]] || 0) + l[3] * z[3] / all; }); } else out[l[1]] = (out[l[1]] || 0) + l[3]; }); return out; };
  const side = () => {
    const L = now().links, one = $('one'), p = at.place, i = at.item;
    if (p != null) {
      const into = L.filter(l => l[2] === p), out = L.filter(l => l[1] === p), made = now().made.filter(m => m[1] === p).sort((a, b) => b[2] - a[2]), all = sum(made, m => m[2]), was = sum(D.splits[names[0]].made.filter(m => m[1] === p), m => m[2]);
      one.replaceChildren(make('h2', {}, short(p)), quiet([`A ${role(p)}`, D.places[p][1]].filter(Boolean).join(' in ')), ...(made.length ? [make('p', {}, `Makes ${num(all)} pieces a week of ${made.length} things${at.split !== names[0] ? `, and ${num(was)} today` : ''}.`), make('h3', {}, 'What it makes'), make('div', {className: 'scroll'}, make('table', {}, ...made.slice(0, 12).map(m => make('tr', {}, make('td', {}, pick(m[0])), make('td', {}, `${num(m[2])} a week`)))))] : []),
        ...(at.stop != null && now().stops[at.stop].stores[p] ? [make('p', {className: 'bad'}, `Misses ${pc(now().stops[at.stop].stores[p][0])} if ${short(at.stop)} stands still.`)] : []), ...(role(p) === 'store' && Object.keys(madeIn(p)).length > 1 ? [make('h3', {}, 'Where its things come from'), ...bars(madeIn(p))] : []), ...table('What it gets', into, 1, 'from'), ...table('What it sends', out, 2, 'to'));
    } else if (i != null) {
      const made = now().made.filter(m => m[0] === i), all = sum(made, m => m[2]);
      one.replaceChildren(make('h2', {}, D.items[i]), ...(made.length ? [make('h3', {}, 'Where it is made'), ...bars(Object.fromEntries(made.map(m => [m[1], m[2]]))), quiet(`${num(all)} pieces a week`)] : []), ...(parts[i] ? [make('h3', {}, 'What goes into one'), make('p', {}, D.recipe.filter(r => r[0] === i).map(r => `${r[2]} ${D.items[r[1]]}`).join(', '))] : []),
        ...(usedIn[i] ? [make('h3', {}, 'What it is used for'), make('p', {}, [...new Set(usedIn[i])].map(j => D.items[j]).join(', '))] : []), ...table('Its way', L.filter(l => l[0] === i)));
    } else one.replaceChildren(make('h2', {}, 'Tap a place'), make('p', {}, 'You then see everything before and after it, from the suppliers to where it is sold or used. Point at a line to see how long that way takes.'), D.ways.length > 1 ? quiet('A dotted line is another way that was used on that leg.') : '');
  };

  const say = () => {
    const s = now(), text = [];
    if (at.stop != null) { const x = s.stops[at.stop], hit = Object.entries(x.stores).sort((a, b) => b[1][0] - a[1][0]); text.push(`If ${short(at.stop)} stands still for six weeks, customers miss ${pc(x.all)} of what they want in that time and the nine weeks after it.${hit.length ? ` ${short(hit[0][0])} is hit most, with ${pc(hit[0][1][0])}.` : ''}`); }
    else if (at.split !== names[0]) text.push(`This split costs ${pc(s.saves)} less. If it changes in a day, customers miss ${pc(s.day)} in the first half year, and ${pc(s.slow)} if it takes 13 weeks.`);
    else if (names.length > 1) text.push(`This is how it is today. The same things could reach the same places for ${pc(Math.max(...names.map(n => D.splits[n].saves)))} less.`);
    $('say').textContent = text.join(' '); $('say').hidden = !text.length;
  };
  const buttons = (box, list, on, go) => $(box)?.replaceChildren(...list.map(([v, t]) => make('button', {type: 'button', 'aria-pressed': on === v, onclick: () => { go(v); show(); document.querySelector(`#${box} [aria-pressed=true]`)?.focus(); }}, t)));
  const show = () => {
    buttons('splits', names.map(n => [n, n[0].toUpperCase() + n.slice(1)]), at.split, v => { at.split = v; });
    buttons('stopped', [[null, 'None'], ...Object.keys(D.splits[names[0]].stops).map(k => [+k, short(k)])], at.stop, v => { at.stop = v; });
    $('follow').value = at.item ?? ''; $('maptip')?.remove(); say(); map(); side();
  };
  $('follow').append(make('option', {value: ''}, 'Everything'), ...D.items.map((x, i) => [x, i]).sort((a, b) => a[0].localeCompare(b[0], 'en', {numeric: true})).map(([x, i]) => make('option', {value: i}, x)));
  $('follow').onchange = e => { at.item = e.target.value === '' ? null : +e.target.value; at.place = null; show(); };
  $('ways').append(...D.ways.filter(Boolean).map(w => make('span', {}, make('i', {style: `border-color:var(--${colour[w]})`}), w[0].toUpperCase() + w.slice(1))), make('span', {}, 'A thicker line is more pieces'));
  let last = innerWidth;
  addEventListener('resize', () => { if (Math.abs(innerWidth - last) > 2) { last = innerWidth; map(); } });
  $('map').closest('details')?.addEventListener('toggle', map);
  show();
}
