/* Next to your own plan: only the lines that would be different, with the reason, and step by step if one is opened.
   D.lines: [what, item, place, in the plan, instead, which reason, batch, dates, the plan for each date, instead for each date]. D.why: {number: reason} */
if (document.getElementById('theirs') && document.getElementById('own-lines')) {
  const D = JSON.parse(document.getElementById('theirs').textContent), $ = id => document.getElementById('own-' + id), FEW = 40, at = {what: '', why: '', place: '', sort: 'much', open: null, all: false};
  const make = (tag, set = {}, ...inside) => {
    const e = document.createElement(tag);
    for (const k in set) k in e ? e[k] = set[k] : e.setAttribute(k, set[k]);
    e.append(...inside.flat().filter(x => x != null));
    return e;
  };
  const num = x => (Math.abs(x) >= 100 || x % 1 === 0 ? Math.round(x) : +x.toPrecision(3)).toLocaleString('en');
  const day = t => new Date(t).toLocaleDateString('en-GB', D.step === 'month' ? {month: 'short', year: 'numeric', timeZone: 'UTC'} : {day: 'numeric', month: 'short', timeZone: 'UTC'});
  const change = l => l[3] ? `${l[4] > l[3] ? '+' : '\u2212'}${Math.round(100 * Math.abs(l[4] / l[3] - 1))}%` : 'new';
  const WHAT = {send: 'What to send', make: 'What to make', buy: 'What to buy'}, sort = (a, b) => a.localeCompare(b, 'en', {numeric: true});

  const chart = (box, l) => {                                  // both added up from step to step, so that a batch that moves a week does not look like a change
    const NS = 'http://www.w3.org/2000/svg', sum = x => x.reduce((out, v) => [...out, out[out.length - 1] + v], [0]), a = sum(l[8]), b = sum(l[9]), n = l[7].length;
    const wide = Math.max(box.clientWidth, 260), H = 190, L = 56, R = 74, T = 12, B = 24, top = Math.max(...a, ...b, 1), ten = 10 ** Math.floor(Math.log10(top)), step = [.2, .5, 1, 2, 5].map(k => k * ten).find(k => top / k <= 4.5);
    const add = (to, tag, set, text) => { const e = document.createElementNS(NS, tag); for (const k in set) e.setAttribute(k, set[k]); if (text != null) e.textContent = text; to.append(e); return e; };
    const x = k => L + k / n * (wide - L - R), y = v => H - B - v / top * (H - T - B), path = v => v.map((q, k) => `${k ? 'L' : 'M'} ${x(k)} ${y(q)}`).join(' ');
    box.textContent = '';
    const s = add(box, 'svg', {viewBox: `0 0 ${wide} ${H}`, height: H, role: 'img', 'aria-label': `${l[1]}, your plan and instead, added up`});
    for (let v = 0; v <= top; v += step) { add(s, 'line', {x1: L, x2: wide - R, y1: y(v), y2: y(v), stroke: 'var(--line)'}); add(s, 'text', {x: L - 6, y: y(v) + 4, 'text-anchor': 'end'}, num(v)); }
    for (let k = 0; k < n; k += Math.ceil(n / (wide < 460 ? 3 : 6))) add(s, 'text', {x: x(k), y: H - 6}, day(l[7][k]));
    add(s, 'path', {d: path(a), fill: 'none', stroke: 'var(--ago)', 'stroke-width': 2});
    add(s, 'path', {d: path(b), fill: 'none', stroke: 'var(--blue)', 'stroke-width': 2});
    const [ya, yb] = [y(a[n]), y(b[n])], apart = Math.max(0, 14 - Math.abs(ya - yb)) / 2 * (ya < yb ? -1 : 1);
    add(s, 'text', {x: wide - R + 6, y: ya + 4 + apart}, 'Your plan');
    add(s, 'text', {x: wide - R + 6, y: yb + 4 - apart}, 'Instead');
    const line = add(s, 'line', {y1: T, y2: H - B, stroke: 'var(--quiet)', visibility: 'hidden'}), tip = make('div', {className: 'tip', hidden: true});
    box.append(tip);
    box.onpointermove = box.onpointerdown = e => {
      const k = Math.min(n - 1, Math.max(0, Math.floor((e.clientX - box.getBoundingClientRect().left - L) / (wide - L - R) * n))), px = x(k + 1);
      line.setAttribute('x1', px); line.setAttribute('x2', px); line.setAttribute('visibility', 'visible');
      tip.hidden = false;
      tip.textContent = `${D.step === 'month' ? '' : 'Week of '}${day(l[7][k])}: your plan ${num(l[8][k])}, instead ${num(l[9][k])}. Until then ${num(a[k + 1])} and ${num(b[k + 1])}`;
      tip.style.left = `${Math.min(Math.max(px - 90, 0), wide - 200)}px`;
    };
    box.onpointerleave = () => { tip.hidden = true; line.setAttribute('visibility', 'hidden'); };
  };

  const more = l => [
    make('p', {}, `${D.why[l[5]]}. ${l[6] > 1 ? `It goes in batches of ${num(l[6])}. ` : ''}${l[10] ? `There is ${num(Math.abs(l[10]))} ${l[10] > 0 ? 'more' : 'less'} in your plan than its own rules would give, so somebody may have changed it by hand.` : ''}`),
    make('div', {className: 'chart'}),
    make('p', {className: 'quiet'}, `Added up from ${D.step} to ${D.step}.`),
    make('div', {className: 'scroll'}, make('table', {}, make('tr', {}, ...[D.step === 'month' ? 'Month' : 'From', 'Your plan', 'Instead'].map(h => make('th', {}, h))),
      ...l[7].map((t, k) => [t, l[8][k], l[9][k]]).filter(r => r[1] || r[2]).map(r => make('tr', {}, make('td', {}, day(r[0])), make('td', {}, num(r[1])), make('td', {}, num(r[2])))))),
  ];

  const fits = l => (!at.what || l[0] === at.what) && (!at.why || String(l[5]) === at.why) && (!at.place || l[2] === at.place);
  const show = () => {
    const kinds = Object.keys(WHAT).filter(k => D.lines.some(l => l[0] === k)), mine = D.lines.map((l, k) => [l, k]).filter(([l]) => fits(l));
    if (at.sort === 'name') mine.sort((a, b) => sort(a[0][1], b[0][1]) || sort(a[0][2], b[0][2]));
    if (at.sort === 'change') mine.sort((a, b) => Math.abs(b[0][4] - b[0][3]) / Math.max(b[0][3], b[0][4], 1e-9) - Math.abs(a[0][4] - a[0][3]) / Math.max(a[0][3], a[0][4], 1e-9));
    $('what').replaceChildren(...[['', 'All'], ...kinds.map(k => [k, WHAT[k]])].map(([v, t]) => make('button', {type: 'button', 'aria-pressed': at.what === v, onclick: () => { at.what = v; at.place = ''; at.open = null; show(); }}, t)));
    const there = D.lines.filter(l => !at.what || l[0] === at.what), options = (box, on, list) => { box.replaceChildren(...list.map(([v, t]) => make('option', {value: v, selected: v === on}, t))); box.parentElement.hidden = list.length < 3; };
    options($('why'), at.why, [['', 'All reasons'], ...[...new Set(there.map(l => String(l[5])))].map(k => [k, D.why[k]])]);
    options($('place'), at.place, [['', 'All places'], ...[...new Set(there.map(l => l[2]))].filter(Boolean).sort(sort).map(p => [p, p])]);
    const rows = [];
    for (const [l, k] of mine.slice(0, at.all ? 3000 : FEW)) {
      const open = at.open === k, under = [{send: 'send', make: 'make', buy: 'buy'}[l[0]], l[2] && `to ${l[2]}`].filter(Boolean).join(' ');
      rows.push(make('tr', {className: open ? 'on' : ''}, make('td', {className: 'a'}, make('button', {type: 'button', 'aria-expanded': open, onclick: () => { at.open = open ? null : k; show(); }}, l[1]), make('div', {className: 'quiet'}, under)),
        make('td', {}, num(l[3])), make('td', {}, num(l[4])), make('td', {}, change(l)), make('td', {className: 'd words'}, D.why[l[5]])));
      if (open) rows.push(make('tr', {className: 'in'}, make('td', {colSpan: innerWidth > 560 ? 5 : 4}, ...more(l))));
    }
    $('lines').replaceChildren(make('table', {className: 'buy own'}, make('tr', {}, ...['', 'Your plan', 'Instead', 'Change', 'Because of'].map((h, k) => make('th', {className: k === 4 ? 'd words' : k ? 'b' : 'a'}, h))), ...rows),
      ...(mine.length > FEW ? [make('button', {type: 'button', className: 'more-of-it', onclick: () => { at.all = !at.all; show(); }}, at.all ? `Only the first ${FEW}` : `Show all ${mine.length}`)] : []));
    const plot = document.querySelector('.own .in .chart');
    if (plot) chart(plot, D.lines[at.open]);
  };
  for (const k of ['why', 'place', 'sort']) $(k).onchange = e => { at[k] = e.target.value; at.open = null; show(); };
  $('save').onclick = () => {
    const rows = [['what', 'item', 'place', 'your plan', 'instead', 'because of'], ...D.lines.filter(fits).map(l => [l[0], l[1], l[2], l[3], l[4], D.why[l[5]]])];
    const cell = x => /[",\n]/.test(x) ? `"${String(x).replace(/"/g, '""')}"` : x;
    const a = make('a', {href: URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(',')).join('\r\n').replaceAll('\u00a0', ' ')], {type: 'text/csv'})), download: 'next to your own plan.csv'});
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  addEventListener('resize', () => { const plot = document.querySelector('.own .in .chart'); if (plot) chart(plot, D.lines[at.open]); });
  show();
}
