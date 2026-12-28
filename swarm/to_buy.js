/* What to buy and what to make: a line for each, with what is surely needed, what may be needed, and by when to decide on the rest.
   D.lines: [what, item, from, to, way, low, middle, high (added up for each week to come), the last 26 weeks, the share that goes the fast way, the same weeks a year ago or null]. D.coming: {item|to: [[pieces, from, way, low, middle, high]]} */
if (document.getElementById('tobuy')) {
  const D = JSON.parse(document.getElementById('tobuy').textContent), $ = id => document.getElementById(id), W = D.lines[0][5].length, begin = Date.parse(D.begin), FEW = 40;
  const make = (tag, set = {}, ...inside) => { const e = document.createElement(tag); for (const k in set) k in e ? e[k] = set[k] : e.setAttribute(k, set[k]); e.append(...inside.flat().filter(x => x != null)); return e; };
  const num = x => Math.round(x).toLocaleString('en'), when = w => new Date(begin + 6048e5 * w).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'}), date = t => new Date(t).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'});
  const kinds = ['buy', 'make'].filter(k => D.lines.some(l => l[0] === k)), at = {kind: kinds[0], weeks: 4, from: '', open: null, all: false, sort: 'much'};
  const spans = [4, 8, 13, 26].filter(w => w <= W), usual = l => l[10] ? l[10][at.weeks - 1] : l[8] / 26 * at.weeks, LAST = D.lines.some(l => l[10]) ? 'A year ago' : 'As in the last half year', name = x => x.startsWith('(') ? '' : x;
  const decide = l => { const sure = l[5][at.weeks - 1], w = l[7].findIndex(v => v > sure + .5); return w < 0 || w >= at.weeks ? at.weeks - 1 : w; };           // the first week in which the busiest futures ask for more than what is surely needed
  const bar = (l, most) => { const [a, m, z] = [5, 6, 7].map(k => l[k][at.weeks - 1]), x = v => `${Math.min(v / most, 1) * 100}%`; return make('span', {className: 'span', title: `at least ${num(a)}, likely ${num(m)}, at most ${num(z)}`}, make('i', {className: 'may', style: `left:0;width:${x(z)}`}), make('i', {className: 'sure', style: `left:0;width:${x(a)}`}), make('i', {className: 'mid', style: `left:${x(m)}`}), make('i', {className: 'was', style: `left:${x(usual(l))}`})); };

  const chart = (box, l) => {                                  // added up from week to week: the range, what is likely, and the usual amount
    const wide = box.clientWidth, H = 200, L = 52, R = 12, T = 10, B = 24, top = Math.max(...l[7], ...(l[10] || []), l[8] / 26 * W, 1), ten = 10 ** Math.floor(Math.log10(top)), step = [.2, .5, 1, 2, 5].map(k => k * ten).find(k => top / k <= 5) || 5 * ten;
    box.textContent = '';
    const s = add(box, 'svg', {viewBox: `0 0 ${wide} ${H}`, height: H, role: 'img', 'aria-label': `${l[1]}, added up`}), x = w => L + w / W * (wide - L - R), y = v => H - B - v / top * (H - T - B), path = v => ['M', x(0), y(0), ...v.flatMap((q, k) => ['L', x(k + 1), y(q)])].join(' ');
    for (let v = 0; v <= top; v += step) { add(s, 'line', {x1: L, x2: wide - R, y1: y(v), y2: y(v), stroke: 'var(--line)'}); add(s, 'text', {x: L - 6, y: y(v) + 4, 'text-anchor': 'end'}, short(v)); }
    for (let w = 0; w < W; w += wide < 460 ? 8 : 4) if (x(w) < wide - 40) add(s, 'text', {x: x(w), y: H - 6}, when(w));
    add(s, 'path', {d: `${path(l[7])} ${[...l[5]].map((q, k) => ['L', x(k + 1), y(q)].join(' ')).reverse().join(' ')} Z`, fill: 'var(--wash)'});
    if (l[10]) add(s, 'path', {d: path(l[10]), fill: 'none', stroke: 'var(--ago)', 'stroke-width': 2});
    add(s, 'line', {x1: x(0), y1: y(0), x2: x(W), y2: y(l[8] / 26 * W), stroke: 'var(--quiet)', 'stroke-width': 2, 'stroke-dasharray': '1 5', 'stroke-linecap': 'round'});
    add(s, 'path', {d: path(l[5]), fill: 'none', stroke: 'var(--blue)', 'stroke-width': 2}); add(s, 'path', {d: path(l[6]), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 3});
    const line = add(s, 'line', {y1: T, y2: H - B, stroke: 'var(--quiet)', visibility: 'hidden'}), t = make('div', {className: 'tip', hidden: true});
    box.append(t);
    box.onpointermove = box.onpointerdown = e => { const w = Math.min(W - 1, Math.max(0, Math.round((e.clientX - box.getBoundingClientRect().left - L) / (wide - L - R) * W) - 1)), px = x(w + 1); line.setAttribute('x1', px); line.setAttribute('x2', px); line.removeAttribute('visibility'); t.hidden = false; t.replaceChildren(make('b', {}, `${num(l[6][w])} until ${when(w + 1)}`), `between ${num(l[5][w])} and ${num(l[7][w])}`, make('br'), `as in the last half year: ${num(l[8] / 26 * (w + 1))}`, ...(l[10] ? [make('br'), `a year ago: ${num(l[10][w])}`] : [])); t.style.top = '4px'; t.style.left = `${Math.min(px + 8, wide - t.offsetWidth - 4)}px`; };
    box.onpointerleave = () => { t.hidden = true; line.setAttribute('visibility', 'hidden'); };
  };
  const more = l => {
    const [a, m, z] = [5, 6, 7].map(k => l[k][at.weeks - 1]), come = D.coming[`${l[1]}|${l[3]}`] || [], text = [], what = at.kind === 'buy' ? 'order' : 'make';
    if (z > 0) text.push(a > .5 ? `${num(a)} is needed in nearly every future, so that is safe to ${what}.` : `In some futures nothing is needed.`, z > a + .5 ? `It can go up to ${num(z)}. In the busiest futures more is needed in the week of ${when(decide(l))}, so decide on the rest by then.` : '');
    else text.push(`Nothing is needed in the next ${at.weeks} weeks.`);
    if (l[9] > .005) text.push(`About ${Math.round(100 * l[9])}% of it will have to come the fast way.`);
    if (l[10]) text.push(`In the same weeks a year ago it was ${num(l[10][at.weeks - 1])}, and in the last half year ${num(l[8] / 26 * at.weeks)} in ${at.weeks} weeks.`);
    const plot = make('div', {className: 'chart'});
    return [make('p', {}, text.filter(Boolean).join(' ')), plot, make('p', {className: 'quiet'}, 'Added up from week to week, by the week in which it has to be ordered. The strong line is likely, and the blue one is needed in nearly every future. The dotted one goes on as in the last half year' + (l[10] ? ', and the grey one is a year ago.' : '.')),
      come.length ? make('div', {className: 'scroll'}, make('table', {}, make('tr', {}, ...['On the way', 'From', 'Should come', 'Early', 'Late'].map(h => make('th', {}, h))), ...come.slice(0, 8).map(c => make('tr', {}, make('td', {}, num(c[0])), make('td', {}, [name(c[1]), c[2] && `by ${c[2]}`].filter(Boolean).join(' ')), make('td', {}, date(c[4])), make('td', {}, date(c[3])), make('td', {}, date(c[5])))))) : null];
  };
  const show = () => {
    const mine = D.lines.map((l, k) => [l, k]).filter(([l]) => l[0] === at.kind && (!at.from || l[2] === at.from || l[3] === at.from)), key = {much: ([l]) => -l[6][at.weeks - 1], change: ([l]) => -Math.abs(l[6][at.weeks - 1] - usual(l)) / Math.max(usual(l), l[6][at.weeks - 1], 1), name: null}[at.sort];
    mine.sort(key ? (a, b) => key(a) - key(b) : (a, b) => a[0][1].localeCompare(b[0][1], 'en', {numeric: true}));
    const button = (list, on, go) => list.map(([v, t]) => make('button', {type: 'button', 'aria-pressed': on === v, onclick: () => { go(v); show(); }}, t));
    $('kind')?.replaceChildren(...button(kinds.map(k => [k, k === 'buy' ? 'What to buy' : 'What to make']), at.kind, v => { at.kind = v; at.from = ''; at.open = null; }));
    $('span').replaceChildren(...button(spans.map(w => [w, `${w} weeks`]), at.weeks, v => { at.weeks = v; }));
    const places = [...new Set(D.lines.filter(l => l[0] === at.kind).flatMap(l => [l[2], l[3]]))].filter(name).sort();
    $('from').parentElement.hidden = places.length < 2;
    $('from').replaceChildren(make('option', {value: ''}, 'All places'), ...places.map(p => make('option', {value: p, selected: p === at.from}, p)));
    const rows = [];
    for (const [l, k] of mine.slice(0, at.all ? 2000 : FEW)) {
      const m = l[6][at.weeks - 1], open = at.open === k, under = [name(l[2]) && `from ${l[2]}`, name(l[3]) && `${at.kind === 'buy' ? 'for' : 'in'} ${l[3]}`, l[4] && `by ${l[4]}`].filter(Boolean).join(' ');
      rows.push(make('tr', {className: open ? 'on' : ''}, make('td', {className: 'a'}, make('button', {type: 'button', 'aria-expanded': open, onclick: () => { at.open = open ? null : k; show(); }}, l[1]), under ? make('div', {className: 'quiet'}, under) : null), make('td', {}, num(m)), make('td', {}, bar(l, Math.max(l[7][at.weeks - 1], usual(l), 1) * 1.03)), make('td', {className: 'd'}, num(usual(l))), make('td', {}, l[7][at.weeks - 1] > l[5][at.weeks - 1] + .5 ? when(decide(l)) : '')));
      if (open) { const cell = make('td', {colSpan: innerWidth > 560 ? 5 : 4}, ...more(l)); rows.push(make('tr', {className: 'in'}, cell)); }
    }
    $('lines').replaceChildren(make('table', {className: 'buy'}, make('tr', {}, ...['', 'Likely', 'Range', LAST, 'Decide by'].map((h, k) => make('th', {className: 'abcde'[k]}, h))), ...rows), ...(mine.length > FEW ? [make('button', {type: 'button', className: 'more-of-it', onclick: () => { at.all = !at.all; show(); }}, at.all ? `Only the first ${FEW}` : `Show all ${mine.length}`)] : []));
    const plot = document.querySelector('.in .chart');
    if (plot) chart(plot, D.lines[at.open]);
  };
  $('from').onchange = e => { at.from = e.target.value; show(); };
  $('sort').onchange = e => { at.sort = e.target.value; show(); };
  $('save').onclick = () => {
    const rows = [['what', 'item', 'from', 'to', 'by', 'weeks', 'at least', 'likely', 'at most', LAST.toLowerCase()], ...D.lines.filter(l => l[0] === at.kind).map(l => [l[0], l[1], l[2], l[3], l[4], at.weeks, ...[5, 6, 7].map(k => Math.round(l[k][at.weeks - 1])), Math.round(usual(l))])];
    const a = make('a', {href: URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(x => /[",\n]/.test(x) ? `"${String(x).replace(/"/g, '""')}"` : x).join(',')).join('\r\n').replaceAll('\u00a0', ' ')], {type: 'text/csv'})), download: `to ${at.kind}.csv`});
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  addEventListener('resize', () => { const plot = document.querySelector('.in .chart'); if (plot) chart(plot, D.lines[at.open]); });
  $('last').textContent = LAST;
  show();
}
