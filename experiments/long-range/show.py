"""A page that shows one made-up company: from a yearly forecast down to what to make and which raw materials to buy.

    python show.py --seed 107               writes out/page.html
"""
import argparse
import sys
from html import escape
from pathlib import Path

import numpy as np

from company import AHEAD, FIRST, GROUPS, PAST, W, make
from looking_ahead import Directions, LookingAhead, by_year, production
from test_long_range import as_known, directions

sys.path.insert(0, str(Path(__file__).parents[2]))
from swarm.look import STYLE                                                        # noqa: E402

NAMES = ["Juices", "Snacks", "Soups", "Sauces", "Cereals", "Biscuits", "Coffee", "Tea", "Pasta", "Smoothies", "Protein bars"]
MORE = """:root{--two:light-dark(#f47230,#e76624);--three:light-dark(#00b894,#00a888)}
.key{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;color:var(--quiet);margin:8px 0}.key i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:8px 0}svg{display:block;width:100%;height:auto}svg text{fill:var(--quiet);font-size:12px}
.row{display:grid;grid-template-columns:minmax(84px,120px) 1fr minmax(118px,150px);gap:12px;align-items:center;font-size:14px;padding:5px 0;border-bottom:1px solid var(--line)}
.bar{position:relative;height:14px}.bar b{position:absolute;top:4px;height:6px;border-radius:3px;background:var(--blue);opacity:.35}.bar i{position:absolute;top:2px;width:3px;height:10px;margin-left:-1px;background:var(--blue)}
.bar u{position:absolute;top:2px;width:10px;height:10px;margin-left:-5px;border:2px solid var(--ink);border-radius:50%}.row span:last-child{text-align:right;font-variant-numeric:tabular-nums}
@media(max-width:480px){svg text{font-size:19px}.row{grid-template-columns:76px 1fr 104px;font-size:13px;gap:8px}}"""
WIDE, HIGH, LEFT = 700, 220, 64


def short(x):
    return f"{x / 1e6:.1f}M" if x >= 1e6 else f"{x / 1e3:.0f}k" if x >= 1e4 else f"{x / 1e3:.1f}k" if x >= 1e3 else f"{x:.0f}"


def axis(top, labels):
    """Lines at round numbers, and what stands under them. Returns the picture so far, and where a number goes."""
    step = next(s for s in (m * 10 ** e for e in range(2, 8) for m in (1, 2, 2.5, 5)) if top / s <= 5)
    up = lambda v: HIGH - 26 - v / top * (HIGH - 40)
    lines = "".join(f'<line x1="{LEFT}" x2="{WIDE}" y1="{up(v):.1f}" y2="{up(v):.1f}" stroke="var(--line)"/><text x="{LEFT - 8}" y="{up(v) + 4:.1f}" text-anchor="end">{short(v) if v else 0}</text>' for v in np.arange(0, top + 1, step))
    return lines + "".join(f'<text x="{x:.1f}" y="{HIGH - 6}" text-anchor="middle">{t}</text>' for x, t in labels), up


def picture(inside, says):
    return f'<svg viewBox="0 0 {WIDE} {HIGH}" role="img" aria-label="{escape(says)}">{inside}</svg>'


def page(seed):
    c = make(seed)
    k, who, shops = as_known(c)
    names = dict(zip(c.groups, NAMES))
    plain, knows = LookingAhead(k), directions(c, who, shops)
    told = LookingAhead(k, Directions(sells_like=knows.sells_like, needs=knows.needs, more_items=knows.more_items))
    items, new = told.share_out()
    years = [FIRST + PAST + y for y in range(AHEAD)]
    futures, wide = told.materials(), plain.materials()
    low, likely, high = np.quantile(futures, [.1, .5, .9], axis=0)
    group, came = c.items.group.map(c.groups.index).to_numpy(), by_year(c.sales[:, :, PAST * W:].astype(float).sum(axis=1))
    real = np.stack([(came[:, y] / (1 - c.loss[group])) @ c.recipes for y in range(AHEAD)])

    # 1 where the sales come from
    parts = [items.sum(axis=(1, 2)), new[:, :GROUPS].sum(axis=(1, 2)), new[:, GROUPS:].sum(axis=(1, 2))]
    base, out = np.zeros(AHEAD), ""
    x = lambda i: LEFT + (i + .5) * (WIDE - LEFT) / AHEAD
    out, up = axis(sum(parts).max() * 1.05, [(x(i), y) for i, y in enumerate(years)])
    for part, colour, name in zip(parts, ("--blue", "--two", "--three"), ("items of today", "new items in groups of today", "new groups")):
        for i, v in enumerate(part):
            if v > 0:
                out += f'<rect x="{x(i) - 26:.1f}" y="{up(base[i] + v) + 1:.1f}" width="52" height="{max(up(base[i]) - up(base[i] + v) - 2, 1):.1f}" rx="2" fill="var({colour})"><title>{years[i]}, {name}: {short(v)}</title></rect>'
        base = base + part
    left = parts[0] / sum(parts)
    first = f"""<h2>1. By {years[-1]}, only {left[-1]:.0%} of what you sell comes from items that you have today</h2><div class=card>{picture(out, "Pieces sold in each year, by where they come from")}
<div class=key><span><i style="background:var(--blue)"></i>items of today</span><span><i style="background:var(--two)"></i>new items in groups of today</span><span><i style="background:var(--three)"></i>new groups</span></div>
<p>So the brains use places for items that nobody knows yet. How many, and how fast they get going, comes from the new items of earlier years.</p></div>"""

    # 2 one group, from years to weeks
    g = int(np.argmax(np.where(np.arange(told.n) < GROUPS, told.season().std(axis=1) * k.forecast[0], 0)))
    weeks = told.into_weeks(told.totals)
    x = lambda w: LEFT + w / (AHEAD * W) * (WIDE - LEFT)
    out, up = axis(weeks[g].max() * 1.08, [(x((y + .5) * W), years[y]) for y in range(AHEAD)])
    for y in range(AHEAD):
        v = told.totals[y, g] / W
        out += f'<line x1="{x(y * W) + 2:.1f}" x2="{x((y + 1) * W) - 2:.1f}" y1="{up(v):.1f}" y2="{up(v):.1f}" stroke="var(--quiet)" stroke-width="2" stroke-dasharray="4 4"/>'
    out += '<polyline fill="none" stroke="var(--blue)" stroke-width="2" points="' + " ".join(f"{x(i + .5):.1f},{up(v):.1f}" for i, v in enumerate(weeks[g])) + '"/>'
    second = f"""<h2>2. Each year becomes weeks, and still adds up</h2><div class=card>{picture(out, "One group in each week of five years")}
<div class=key><span><i style="background:var(--blue)"></i>{names[c.groups[g]]} in each week</span><span><i style="background:var(--quiet)"></i>the yearly number, shared out evenly</span></div>
<p>The season comes from the last five years. The level moves on smoothly from one year to the next, so there is no jump on the first of January.</p></div>"""

    # 3 what to make
    made, before = production(weeks.sum(axis=0))[0].reshape(-1, 13).sum(axis=1), k.sales.sum(axis=(0, 1)).astype(float).reshape(-1, 13).sum(axis=1)
    most = before.max()
    full = np.flatnonzero(made > most * 1.1)
    x = lambda q: LEFT + (q + .5) * (WIDE - LEFT) / len(made)
    out, up = axis(max(made.max(), most) * 1.08, [(x(4 * y + 1.5), years[y]) for y in range(AHEAD)])
    out += "".join(f'<rect x="{x(q) - 12:.1f}" y="{up(v):.1f}" width="24" height="{up(0) - up(v):.1f}" rx="3" fill="var({"--two" if v > most * 1.1 else "--blue"})"><title>quarter {q % 4 + 1} of {years[q // 4]}: {short(v)}</title></rect>' for q, v in enumerate(made))
    out += f'<line x1="{LEFT}" x2="{WIDE}" y1="{up(most):.1f}" y2="{up(most):.1f}" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="5 4"/>'
    says = f"From quarter {full[0] % 4 + 1} of {years[full[0] // 4]} you need over 10% more than you ever sold in a quarter" if len(full) else "The factory never needs much more than you ever sold in a quarter"
    third = f"""<h2>3. {says}</h2><div class=card>{picture(out, "Pieces to make in each quarter")}
<div class=key><span><i style="background:var(--blue)"></i>pieces to make in a quarter</span><span><i style="background:var(--two)"></i>over 10% above the best quarter so far (dashed line)</span></div>
<p>Within a quarter the factory makes the same number each week, with four weeks of stock in hand. If you give the most it can make, they move the rest to earlier quarters, and say what does not fit.</p></div>"""

    # 4 raw materials
    top = np.argsort(-likely[-1])[:9]
    def line(m, y):
        scale = 100 / max(high[:, top].max(), real[:, top].max())
        return f'<div class=row><span>{"Packaging" if m == 0 else f"Material {m}"}</span><div class=bar><b style="left:{low[y, m] * scale:.1f}%;width:{(high[y, m] - low[y, m]) * scale:.1f}%"></b><i style="left:{likely[y, m] * scale:.1f}%"></i><u style="left:{real[y, m] * scale:.1f}%"></u></div><span>{short(low[y, m])} to {short(high[y, m])}</span></div>'
    inside = lambda y: ((low[y] <= real[y]) & (real[y] <= high[y]))[k.used[-1] > 0].mean()
    fourth = f"""<h2>4. Raw materials: a range that grows with the years</h2><div class=card><p><b>{years[0]}</b></p>{"".join(line(m, 0) for m in top)}<p style="margin-top:18px"><b>{years[-1]}</b></p>{"".join(line(m, AHEAD - 1) for m in top)}
<div class=key><span><i style="background:var(--blue);opacity:.35"></i>low to high, in kilos</span><span><i style="background:var(--blue);width:3px"></i>likely</span><span><i style="border:2px solid var(--ink);border-radius:50%;width:6px;height:6px"></i>what was really needed</span></div>
<p>They could not know what was really needed. It is only here because this company is made up. In {years[0]} it was inside the range for {inside(0):.0%} of all materials, and in {years[-1]} for {inside(-1):.0%}. The aim is 80%.</p></div>"""

    # 5 stores
    now, then = np.array([(k.sales[:, s, -W:].any(axis=1)).sum() for s in range(len(shops))]), told.parts[:, -1] * (k.sales[:, :, -W:].any(axis=(1, 2)).sum())
    units = (items.sum(axis=1) + new.sum(axis=1))
    last = by_year(k.sales).sum(axis=0)[:, -1]
    order = [s for s in np.argsort(-(then / np.maximum(now, 1))) if k.opens[s] < 0][:4] + [s for s in np.argsort(then / np.maximum(now, 1)) if k.opens[s] < 0][:2]
    rows = "".join(f"<tr><td>S{shops[s] + 1}</td><td>{now[s]}</td><td>{then[s]:.0f}</td><td>{short(last[s])}</td><td>{short(units[-1, s])}</td></tr>" for s in order)
    fifth = f"""<h2>5. Some stores get more items, and others stay as they are</h2><div class=card><div class=scroll><table><tr><th>Store</th><th>Items now</th><th>{years[-1]}</th><th>Sold now</th><th>{years[-1]}</th></tr>{rows}</table></div>
<p>The four that grow most, and the two that grow least. More items do not mean just as many more sales. Here the brains learned that twice the range brings {2 ** told.pull - 1:.0%} more.</p></div>"""

    # 6 directions
    width = lambda f: np.subtract(*np.quantile(f[:, -1], [.9, .1], axis=0)).sum() / np.median(f[:, -1], axis=0).sum()
    starts = {g: next(years[y] for y in range(AHEAD) if k.forecast[y, k.groups.index(g)] > 0) for g in c.like}
    says = {"as they are": "They were not always too high or too low, so nothing was changed", "all alike": f"They were {np.exp(plain.lean[0]) - 1:+.1%} off for each year ahead, so the new one is put right by that", "each group": "Some groups were always too high, so those are put right"}[plain.way]
    rows = [("Your earlier forecasts", says, "“Keep the yearly numbers as they are”")]
    rows += [(f"{names[g]}, from {starts[g]}", "No items and no recipe. So they sell through the year like all groups together, and need what any group could need", f"“Sells like {names[like]}”, and its four main materials with a quantity") for g, like in c.like.items()]
    rows += [("Items in each store", "They go on growing as in the last years, a little slower each year", "“S12 gets 20% more items in 2027”"), ("New stores", {0: "None, as no store has an opening date", 1: "Only the one that has an opening date"}.get((n := int((k.opens >= PAST * W).sum())), f"Only the {n} that have an opening date"), "“A new store in 2029”")]
    sixth = f"""<h2>6. What they worked out by themselves, and what you could tell them</h2><div class=card><div class=scroll><table><tr><th>About</th><th class=words>Without you</th><th class=words>A direction could be</th></tr>{"".join(f"<tr><td>{a}</td><td class=words>{b}</td><td class=words>{d}</td></tr>" for a, b, d in rows)}</table></div>
<p>The four main materials of each new group help most. For {years[-1]}, the range of all materials gets {width(futures) / width(wide):.0%} as wide as without them.</p></div>"""
    html = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Five years ahead: from a yearly forecast to raw materials</title>
<meta name="claude:search" content="An example with a made-up company. A yearly forecast for whole product groups is taken down to items, stores, weeks, what to make in each quarter and a low, likely and high amount for each raw material, also for new product groups.">
<style>{STYLE}{MORE}</style></head><body><main><h1>From a yearly forecast to raw materials</h1>
<p class=quiet>An example with a made-up company: {(k.opens < PAST * W).sum()} stores, {(told.size[0] > 0).sum()} items in {GROUPS} product groups, and 2 groups that have yet to start. All it gets is a number for each group and year, for all stores together.</p>
{first}{second}{third}{fourth}{fifth}{sixth}</main></body></html>"""
    return html


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=107)
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    (out / "page.html").write_text(page(parser.parse_args().seed), encoding="utf-8")
    print("Open", out / "page.html")
