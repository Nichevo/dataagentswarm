"""Are the numbers on the dashboard right, also after somebody picks a few stores and items, and does the Dashboard checker notice it if they are not?

    python tests/test_dashboard.py --seed 412 --businesses shops clinic

The whole swarm runs on made-up businesses. Then the numbers for the page are spoiled in several ways, and the checker should stop each of them. At the end a real browser opens the
page with all kinds of filters, and every card and every row of the table has to be what Python gets. That part needs Node.js with Playwright, and is left out without them.
"""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

from made_up import ALL, as_known, business, put, whole
import numpy as np

from swarm.agents import dashboard_checker as checker
from swarm.agents.dashboard_maker import squeeze

LOOK = """
const {chromium} = require('playwright'), {page, cases} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
(async () => {
  const browser = await chromium.launch(), tab = await browser.newPage({viewport: {width: 1300, height: 900}}), out = [], errors = [];
  tab.on('pageerror', e => errors.push(e.message)); tab.on('console', m => m.type() === 'error' && errors.push(m.text()));
  for (const c of cases) {
    await tab.goto('about:blank'); await tab.goto('file://' + page + '#' + c.address); await tab.waitForSelector('.tile');
    out.push(await tab.evaluate(async split => {
      const choose = document.querySelector('[aria-label="Split by"]');
      if (choose) { choose.value = split; choose.dispatchEvent(new Event('change')); }
      const more = [...document.querySelectorAll('.closer button.link')].find(b => b.textContent.startsWith('Show all')); if (more) more.click();
      const text = e => e ? e.textContent : '';
      return {tiles: [...document.querySelectorAll('.tile')].map(t => ({name: text(t.querySelector('.what')), now: text(t.querySelector('.big')), rest: [...t.querySelectorAll('.small')].map(text)})),
        rows: [...document.querySelectorAll('.split tr')].slice(1).map(r => [...r.children].map(text)), overflow: document.documentElement.scrollWidth - innerWidth};
    }, c.split));
  }
  console.log(JSON.stringify({out, errors})); await browser.close();
})();
"""


def opened(board):
    return checker.opened(board["values"], "<f4").reshape(board["things"], -1), checker.opened(board["codes"], "<i4").reshape(len(board["ways"]), board["things"])


def spoiled(board, rng):
    """The same numbers with something wrong in them, each time something else."""
    n, many = len(board["real"]), len(board["real"]) + len(board["ahead"])
    values, codes = opened(board)
    pack = lambda v, **more: board | dict(values=squeeze(v.astype(np.float32))) | more
    if not np.abs(values[:, :n]).sum():
        return
    big = int(np.abs(values.sum(axis=0))[:n].argmax())
    yield "one week is 5% higher", pack(np.where(np.arange(many) == big, 1.05, 1) * values)
    if np.abs(np.diff(values.sum(axis=0)[:n])).max() > .03 * np.abs(values.sum(axis=0)).max():
        yield "everything is a week late", pack(np.concatenate([values[:, :1], values[:, :-1]], axis=1))
    if len(values) > 3:
        top = np.abs(values).sum(axis=1).argmax()
        yield "the largest one is missing", board | dict(values=squeeze(np.delete(values, top, 0).astype(np.float32)), codes=squeeze(np.delete(codes, top, 1).astype(np.int32)), things=len(values) - 1)
    for k, way in enumerate(board["ways"]):
        size = np.bincount(codes[k], np.abs(values[:, :n]).sum(axis=1), len(way["names"]))
        if len(size) > 1 and size.min() < .8 * size.max():
            names = list(way["names"])
            a, b = int(size.argmax()), int(size.argmin())
            names[a], names[b] = names[b], names[a]
            yield f"two names of {way['name']} are the wrong way round", board | dict(ways=[w | dict(names=names) if j == k else w for j, w in enumerate(board["ways"])])
    if board["ahead"] and np.abs(values[:, n:]).sum():
        yield "the forecast is 10% too high", pack(np.where(np.arange(many) >= n, 1.1, 1) * values)


def period(board, days=28):
    return max(1, int(days / max(board["step"], 7) + .5))


def expected(board, use, days=28):
    """Now, and next, for the things in `use`."""
    n, k = len(board["real"]), period(board, days)
    x = board["v"][use].sum(axis=0)
    part = (lambda end: x[end - 1]) if board["level"] else (lambda end: x[end - k:end].sum())
    return part(n) if n >= (1 if board["level"] else k) else None, part(n + k) if n + k <= len(x) else None


def number(text):
    found = re.search(r"(-?[\d,]*\.?\d+)(M?)", text)
    return float(found[1].replace(",", "")) * (1e6 if found[2] else 1) if found else None


def close(text, value):
    said = number(text)
    return said is None if value is None else said is not None and abs(said - value) <= max(.006 * abs(value), .51 if abs(value) >= 10 else .006)


def browser(run, rng, many=8):
    """Opens the page with filters, and compares. Returns how many numbers were compared, and what was wrong."""
    boards = {}
    for b in run.read("boards").itertuples():
        board = json.loads((run.folder / b.file).read_text(encoding="utf-8"))
        board["v"], board["c"] = opened(board)
        boards[board["name"][0].upper() + board["name"][1:]] = board
    split = [(name, b) for name, b in boards.items() if any(len(set(w["names"])) > 1 for w in b["ways"])]
    cases = []
    for k in range(many):
        name, board = split[k % len(split)]
        pick, thing = {}, rng.integers(board["things"])
        for j in rng.permutation(len(board["ways"]))[:rng.integers(0, 3)] if k else []:          # what one thing has, and another name, so that there always is something left
            way = board["ways"][j]
            pick[way["key"]] = sorted({way["names"][board["c"][j][thing]], str(rng.choice(way["names"]))})
        way = rng.choice([w for w in board["ways"] if len(set(w["names"])) > 1])
        cases.append(dict(name=name, pick=pick, way=way["name"], split=way["key"] + way["name"], address=urlencode([(key, n) for key, names in pick.items() for n in names] + [("number", board["number"])])))
    done = subprocess.run(["node", "-e", LOOK], input=json.dumps(dict(page=str(run.folder / "page.html"), cases=cases)), capture_output=True, text=True, timeout=120)
    if done.returncode:
        return None, [done.stderr[-300:]]
    said, seen, wrong = json.loads(done.stdout), 0, []
    wrong += said["errors"]

    def inside(board, pick):
        use = np.ones(board["things"], bool)
        for key, names in pick.items():
            mine = [np.isin(np.array(w["names"], object)[c], names) for w, c in zip(board["ways"], board["c"]) if w["key"] == key]
            use &= np.any(mine, axis=0) if mine else True
        return use
    for case, got in zip(cases, said["out"]):
        if got["overflow"] > 0:
            wrong.append(f"the page is {got['overflow']} pixels too wide")
        for tile in got["tiles"]:
            board = boards[tile["name"]]
            now, later = expected(board, inside(board, case["pick"]))
            after = next((x for x in tile["rest"] if x.startswith(("Next", "In ")) and ":" in x), "")
            for text, value in ((tile["now"], now), (after.partition(": ")[2], later if board["ahead"] else None)):
                seen += 1
                if not close(text, value):
                    wrong.append(f"{tile['name']} with {case['pick']} is {value}, and the card says {text}")
        board = boards[case["name"]]
        use, j = inside(board, case["pick"]), next(j for j, w in enumerate(board["ways"]) if w["key"] + w["name"] == case["split"])
        names = np.array(board["ways"][j]["names"], object)[board["c"][j]]
        if len(got["rows"]) != len(set(names[use])):
            wrong.append(f"{case['name']} by {case['way']} has {len(got['rows'])} rows, and not {len(set(names[use]))}")
        for row in got["rows"]:
            seen += 1
            if not close(row[1], expected(board, use & (names == row[0]))[0]):
                wrong.append(f"{case['name']} for {case['way']} {row[0]} is {expected(board, use & (names == row[0]))[0]}, and the table says {row[1]}")
    return seen, wrong


def one(job):
    name, seed, look = job
    rng, caught, missed = np.random.default_rng([seed, len(name)]), 0, []
    with tempfile.TemporaryDirectory() as folder:
        run = whole(put(as_known(business(name, seed)[0]), Path(folder) / "files"), Path(folder) / "keep")
        own, checked = checker.Own(run), run.read("boards_checked")
        numbers = [n for n in run.read("numbers").number if n not in set(run.read("boards").number)]
        wrong = [f"{r.number}: {r.why}" for r in checked[checked.fine != "yes"].itertuples()]
        for b in run.read("boards").itertuples():
            for what, board in spoiled(json.loads((run.folder / b.file).read_text(encoding="utf-8")), rng):
                fine = checker.check(own, board)
                caught += bool(fine)
                missed += [] if fine else [f"{b.number}: {what}"]
        seen, off = browser(run, rng) if look else (None, [])
        return name, len(checked), numbers, wrong, caught, missed, seen, off


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=412)
    parser.add_argument("--businesses", nargs="+", default=ALL)
    args = parser.parse_args()
    look = bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(one, [(n, args.seed, look) for n in args.businesses]))
    for name, many, without, wrong, caught, missed, seen, off in results:
        print(f"{name}: {many} numbers, {len(wrong)} of them stopped. Of {caught + len(missed)} spoiled ones {caught} were caught. In the browser {seen or 'no'} numbers were compared, and {len(off)} were wrong")
        for x in [f"no dashboard for {n}" for n in without] + wrong + missed + off:
            print("    ", x)
    total = lambda k: sum(len(r[k]) if isinstance(r[k], list) else r[k] or 0 for r in results)
    print(f"\n{total(3)} of {total(1)} numbers were stopped, {total(4)} of {total(4) + total(5)} spoiled ones were caught, and {total(6) - total(7)} of {total(6)} were right in the browser")


if __name__ == "__main__":
    main()
