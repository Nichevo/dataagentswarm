"""Do the pages about the network and about what to buy show what the agents wrote down, whatever somebody clicks on?

    python tests/test_supply.py --seed 21                    # a made-up network of 25 places, and shops that make things themselves

The whole swarm runs. Then a real browser opens the pages, clicks on everything, and each number has to be what the tables of the run say. It needs Node.js with Playwright.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import HERE, as_known, business, put, whole

sys.path.insert(0, str(HERE / "experiments" / "network"))
from world import World, files, until_today                                                # noqa: E402

LOOK = """
const {chromium} = require('playwright'), folder = process.argv[1];
(async () => {
  const browser = await chromium.launch(), errors = [], out = {buy: [], map: [], wide: []};
  const tab = await browser.newPage({viewport: {width: 1280, height: 900}});
  tab.on('pageerror', e => errors.push(e.message)); tab.on('console', m => m.type() === 'error' && errors.push(m.text()));
  await tab.goto('file://' + folder + '/to-buy.html');
  out.buy = await tab.evaluate(() => {
    const press = (box, k) => document.querySelectorAll(`#${box} button`)[k].click(), many = box => document.querySelectorAll(`#${box} button`).length, text = e => e.textContent, all = [];
    for (let k = 0; k < many('kind'); k++) for (let w = 0; w < many('span'); w++) {
      press('kind', k); press('span', w); const more = document.querySelector('.more-of-it'); if (more && text(more).startsWith('Show all')) more.click();
      const rows = [...document.querySelectorAll('.buy tr')].slice(1).map(r => [text(r.querySelector('button')), text(r.querySelector('.quiet') || {textContent: ''}), text(r.children[1]), r.querySelector('.span').title, text(r.children[3])]);
      document.querySelector('.buy td button').click();
      all.push({kind: text(document.querySelector('#kind [aria-pressed=true]')), span: text(document.querySelector('#span [aria-pressed=true]')), rows, first: text(document.querySelector('.in p')), drawn: document.querySelectorAll('.in svg path').length});
      document.querySelector('.buy td button').click();
    }
    return all;
  });
  await tab.goto('file://' + folder + '/network.html');
  out.map = await tab.evaluate(() => {
    const some = box => [...document.querySelectorAll(`#${box} button`)], text = e => e ? e.textContent : '', all = [], S = Math.max(some('splits').length, 1), P = Math.max(some('stopped').length, 1);
    for (let a = 0; a < S; a++) for (let b = 0; b < P; b++) {
      if (S > 1) some('splits')[a].click(); if (P > 1) some('stopped')[b].click();
      const nodes = [...document.querySelectorAll('.node')].map(g => [g.getAttribute('aria-label'), [...g.querySelectorAll('text')].map(text)]), places = [];
      if (b === 0) for (let n = 0; n < nodes.length; n++) {
        document.querySelectorAll('.node')[n].dispatchEvent(new MouseEvent('click'));
        const parts = {}; let head = ''; for (const e of document.getElementById('one').children) { if (e.tagName === 'H3') head = text(e); if (e.className === 'scroll') parts[head] = [...e.querySelectorAll('tr')].map(r => [...r.children].map(text)); }
        places.push([text(document.querySelector('#one h2')), parts]); document.querySelectorAll('.node')[n].dispatchEvent(new MouseEvent('click'));
      }
      all.push({split: text(some('splits')[a]) || 'As it is today', stop: text(some('stopped')[b]), say: text(document.getElementById('say')), nodes, places});
    }
    const list = document.getElementById('follow'); for (const o of [...list.options].slice(1, 9)) { list.value = o.value; list.dispatchEvent(new Event('change')); }
    return all;
  });
  for (const width of [390, 768, 1280]) for (const page of ['network.html', 'to-buy.html', '../page.html']) {
    await tab.setViewportSize({width, height: 800}); await tab.goto('file://' + folder + '/' + page); await tab.waitForTimeout(100); out.wide.push([page, width, await tab.evaluate(() => document.documentElement.scrollWidth - innerWidth)]);
  }
  console.log(JSON.stringify({...out, errors})); await browser.close();
})();
"""


def percent(x):
    return "less than 0.1%" if x < .001 else f"{100 * x:.1f}%" if x < .0995 else f"{np.floor(100 * x + .5):.0f}%"


def close(text, value):
    """Is this the number, as far as the page writes it out?"""
    return abs(float(text.replace(",", "")) - value) <= max(.5, .006 * abs(value))


def purchases(run, seen):
    """Each row: likely, the range, and a year ago."""
    w, p, right, all_ = run.read("plan_weeks").fillna({"from": ""}), run.read("plan").fillna({"from": "", "by": ""}), 0, 0
    called = lambda x: "" if x.startswith("(") else x
    for view in seen["buy"]:
        what, weeks = ("buy" if "buy" in view["kind"] or not view["kind"] else "make"), int(view["span"].split()[0])
        mine = w[w.what == what].sort_values("week").groupby(["item", "from", "to"]).nth(weeks - 1).merge(p[["what", "item", "from", "to", "by"]], on=["what", "item", "from", "to"])
        want = {(r["item"], " ".join(filter(None, [f"from {called(r['from'])}" if called(r["from"]) else "", f"{'for' if what == 'buy' else 'in'} {called(r['to'])}" if called(r["to"]) else "", f"by {r['by']}" if r["by"] else ""]))): r for r in mine.to_dict("records")}
        for item, under, likely, title, ago in view["rows"]:
            r, (low, middle, high) = want.get((item, under)), re.findall(r"[\d,]+", title)
            all_ += 1
            right += r is not None and close(likely, r["middle"]) and close(low, r["low"]) and close(high, r["high"]) and (np.isnan(r["ago"]) or close(ago, r["ago"]))
        all_ += 2
        right += (len(view["rows"]) == len(mine)) + (view["drawn"] >= 3)
    return right, all_


def the_map(run, seen):
    """Each place in each split: what it gets, sends and makes, and what it misses if a plant stands still."""
    s, l, stops, right, all_ = run.read("splits"), run.read("split_links").fillna({"from": ""}), run.read("stops").fillna({"store": ""}), 0, 0
    if not len(s):
        p = run.read("plan").fillna({"from": ""})
        l = p.assign(how="as it is today", pieces=p.middle / 26)
    clean = lambda x: {"(the plant)": "The plant", "(here)": "Here", "(outside)": "Elsewhere"}.get(x, x)
    l = l.assign(**{"from": l["from"].map(clean), "to": l.to.map(clean)})
    for view in seen["map"]:
        how = view["split"][0].lower() + view["split"][1:]
        mine, some = l[l.how == how], stops[(stops.how == how) & (stops.plant == view["stop"])]
        if view["stop"] not in ("None", ""):
            all_ += 1
            right += f"customers miss {percent(some[some.store == ''].missed.iloc[0])} of" in view["say"]
            hurt = dict(zip(some.store, some.missed))
            for name, texts in view["nodes"]:
                all_ += 1
                right += (f"misses {percent(hurt[name.split(',')[0]])}" in texts) if name.split(",")[0] in hurt else not any(t.startswith("misses") for t in texts)
        for place, parts in view["places"]:
            for head, one, other in (("What it gets", "to", "from"), ("What it sends", "from", "to"), ("What it makes", "to", None)):
                real = mine[(mine[one] == place) & ((mine["from"] == "") if other is None else (mine["from"] != ""))].sort_values("pieces", ascending=False)
                if other:
                    real = real[real["from"].isin([n.split(",")[0] for n, _ in view["nodes"]])]
                rows = parts.get(head, [])
                all_ += 1
                right += len(rows) == min(len(real), 12) and all(close(r[-1].split()[0], x) for r, x in zip(rows, real.pieces)) and {r[0] for r in rows} <= set(real["item"])
    return right, all_


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=21)
    seed = parser.parse_args().seed
    w = World(seed)
    for name, table in (("a network", files(w, until_today(w))[0]), ("shops", as_known(business("shops", seed)[0]))):
        with tempfile.TemporaryDirectory() as folder:
            run = whole(put(table, Path(folder) / "files"), Path(folder) / "keep")
            done = subprocess.run(["node", "-e", LOOK, str(Path(folder) / "keep" / "pages")], capture_output=True, text=True)
            if done.returncode:
                sys.exit(done.stderr)
            seen = json.loads(done.stdout)
            (a, b), (c, d) = purchases(run, seen), the_map(run, seen)
            wide = [x for x in seen["wide"] if x[2] > 0]
            print(f"{name}: what to buy {a:,} of {b:,} right, the map {c:,} of {d:,} right, {len(seen['errors'])} errors in the browser, wider than the screen: {wide or 'never'}")
            print("  what to do first: " + " | ".join(run.read("advice").text))


if __name__ == "__main__":
    main()
