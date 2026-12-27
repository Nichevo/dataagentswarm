"""Does the swarm understand a planning system that it has never seen, and are the lines that it would change really better?

    python tests/test_theirs.py --seeds 301 302                         five kinds of companies, the whole swarm on each, with names that say nothing for every other one
    python tests/test_theirs.py --seeds 301 --companies cases months    only some of them
    python tests/test_theirs.py --seeds 301 --only plan                 only the plan for the stores is there, or only the one for what is made and bought: --only requirements

The companies are those of experiments/forecast-to-materials. Each has six stores, a warehouse, a factory, and two plans: for what goes to the stores, and for what is made and bought.
The forecast in the plan is always too high for one family and too low for another, two stores get everything a week later than the plan says, and so do the parts of two suppliers.

The same company is then asked what it would have planned, if it had known what customers really wanted, and how long everything really takes. A line that the swarm would change is
better if it is closer to that than the plan was.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import HERE, put, whole

sys.path[:0] = [str(HERE / "experiments" / "forecast-to-materials"), str(HERE / "experiments" / "drp")]
from factory import STYLES, Factory                                                        # noqa: E402
from systems import FAMILIES, dates, leaves, run as plan_again                             # noqa: E402

from swarm.agents.comparer import AHEAD, FILE, moved, worth                                    # noqa: E402

OTHER = {"plan": ["requirements", "recipes", "parts", "purchases", "factory"], "requirements": ["plan", "settings"]}          # the files of the other plan
CLOCK, HANDS = pd.Timestamp("2026-06-01 08:00"), 3


def better_informed(f):
    """What the company's own systems would plan with the sales that really came and the times that things really take, less what they do plan. {(item, place): steps} and {part: steps}."""
    s, m, stores, hub, kept = f.system, f.mrp, f.plan["stores"], f.plan["hub"], f.system.times[0]
    known = f.wanted[:, kept:]
    new = np.maximum(stores["forecast"] / f.wrong[f.family[f.item]][:, None], 0)
    new[:, :known.shape[1]] = known
    slow, before = f.late[f.store], (f.shops["lead"], f.parts["bought"][1]["lead"])
    old, now = [], []
    for demand, more, out in ((np.maximum(stores["forecast"], stores["orders"]), 0, old), (new, slow, now)):
        lead = before[0] + more
        arrive, _ = plan_again(s, f.shops | dict(lead=lead), demand, stores["stock"], stores["due"], f.now)
        ship = leaves(arrive, lead)
        ship[:, :s.fixed] = stores["ship"][:, :s.fixed]
        need = np.stack([np.bincount(f.item, x, f.sizes[0]) for x in ship.T], axis=1)
        for_hub, _ = plan_again(f.hub_system, f.hub, need, hub["stock"], hub["due"], f.now)
        asked = leaves(for_hub, f.hub["lead"])
        f.parts["bought"][1]["lead"] = before[1] + (f.slow[f.level == 2] if len(np.shape(more)) else 0)
        booked, decided = (np.zeros((len(f.level), m["t"] + need.shape[1])) for _ in range(2))
        booked[:, m["t"]:], decided[:, m["t"]:m["t"] + 4] = m["booked"], m["decided"]
        out += [ship, asked, f.plan_parts(m["t"], asked, m["stock"], booked, decided, m["overdue"])["start"]]
    f.parts["bought"][1]["lead"] = before[1]
    return old, now


def lines(f):
    """For each line of the two plans: what the plan has, and how much more the company would have with better input. As {(item, place): (plan, more, batch)}."""
    old, now = better_informed(f)
    steps = int((dates(f.system, f.system.times[1]) <= CLOCK.normalize() - pd.Timedelta(days=1) + pd.Timedelta(days=AHEAD)).sum())
    items, codes = [f"{1000 + 7 * i}" for i in range(f.sizes[0])], [f"{1000 + 7 * i}" for i in range(f.sizes[0])] + [f"M{i + 1:02d}" for i in range(f.sizes[1])] + [f"R{200 + 3 * i}" for i in range(f.sizes[2])]
    names = [(items[i], f"S{k + 1:02d}") for i, k in zip(f.item, f.store)], [(i, "DC") for i in items], [(c, "") for c in codes]
    size = (0 if f.system.exact else 1) * f.shops["size"], (0 if f.system.exact else 1) * f.hub["size"], np.concatenate([(0 if f.parts[k][0].exact else 1) * f.parts[k][1]["size"] for k in f.parts])
    out = {}
    for names_, a, b, batch in zip(names, old, now, size):
        out |= dict(zip(names_, zip(a[:, :steps].sum(axis=1), moved(b - a, steps), batch)))
    return out


def one(job):
    name, seed, hide, changed, only = job
    f = Factory(name, seed)
    files, rng = f.files(hide=False), np.random.default_rng([seed, 9])
    by_hand = by_somebody(files, f, rng) if changed else set()
    files = {k: t for k, t in files.items() if only is None or k not in OTHER[only]}
    if hide:
        from factory import hidden
        files = hidden(files, np.random.default_rng([seed, 5]))
    with tempfile.TemporaryDirectory() as folder:
        run = whole(put(files, Path(folder) / "files"), Path(folder) / "keep", now=CLOCK.to_pydatetime())
        page = Path(folder) / "keep" / "pages" / "your-own-plan.html"
        return measure(f, run, by_hand, only) | dict(company=name, seed=seed, names="hidden" if hide else "", page=page.exists())


def by_somebody(files, f, rng):
    """Somebody has changed a few orders in the plan by hand, and what is left goes along with it, as a planning system would show it."""
    r, out = files["requirements"], set()
    bought = [c for c in r.part.unique() if c.startswith("R") and r[r.part == c].start.sum() > 0]
    for part in rng.choice(bought, HANDS, replace=False):
        mine = r.index[(r.part == part) & (r.start > 0)]
        k, take = mine[1 % len(mine)], int(f.lead_time[f.codes.tolist().index(part)])
        extra = 2 * r.start[mine].max()
        r.loc[k, "start"] += extra
        week = r.index[r.part == part]
        after = week[(week >= k + take)]
        if len(after):
            r.loc[after[0], "arrive"] += extra
            r.loc[after, "left"] += extra
        out.add(part)
    return out


def measure(f, run, by_hand=(), only=None):
    rules, causes, differs, real = run.read("rules"), run.read("causes"), run.read("differs"), lines(f)
    right = pd.read_pickle(run.folder / FILE).right() if len(rules) else {}
    said = {(r.item, r.place if isinstance(r.place, str) else ""): r for r in differs.itertuples()}
    rows = []
    for key, (plan, more, size) in ((k, v) for k, v in real.items() if only is None or bool(k[1]) == (only == "plan")):
        r = said.get(key)
        rows.append(dict(key=key, asked=r is not None and r.cause >= 0, by_hand=r is not None and r.hand != 0, plan=plan, more=more, mine=r.ours - r.theirs if r else 0., differs=bool(worth(np.array([more]), np.array([plan]), np.array([size]))[0])))
    x = pd.DataFrame(rows)
    shown = x[x.asked]
    wrong = {FAMILIES[k]: f.wrong[k] for k in range(4) if abs(f.wrong[k] - 1) > .1}
    found = {g for r in causes[causes.kind == "forecast"].itertuples() if r.by and "|" not in r.by for g in [r.group]}
    late = {f"S{k + 1:02d}" for k in np.flatnonzero(f.late)} if not f.system.months and only != "requirements" else set()
    slow = set() if only == "plan" else {c for c, s in zip(f.codes, f.slow) if s and f.used[f.codes.tolist().index(c)]}
    told = set(causes[causes.kind == "late"].group)
    return dict(places=right.get("places", np.nan), parts=right.get("parts", np.nan), families=len(set(wrong) & found), of=len(wrong), others=len(found - set(wrong)),
                late=len(told & (late | slow)), late_of=len(late | slow), late_wrong=len(told - late - slow), lines=len(x), shown=len(shown), better=int((np.abs(shown.mine - shown.more) < np.abs(shown.more)).sum()),
                differ=int(x.differs.sum()), differ_shown=int((x.differs & x.asked).sum()), theirs_off=np.abs(shown.more).sum(), ours_off=np.abs(shown.mine - shown.more).sum(),
                hands=len(by_hand), hands_found=int(x[x.by_hand].key.map(lambda k: k[0] in by_hand).sum()), hands_wrong=int((x.by_hand & ~x.key.map(lambda k: k[0] in by_hand)).sum()))


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--seeds", type=int, nargs="+", default=[1])
    ask.add_argument("--companies", nargs="+", default=list(STYLES), choices=list(STYLES))
    ask.add_argument("--only", choices=list(OTHER), help="the only plan that is there")
    ask.add_argument("--jobs", type=int, default=3)
    a = ask.parse_args()
    jobs = [(name, seed, k % 2 == 1, k % 3 == 2, a.only) for k, (seed, name) in enumerate((s, c) for s in a.seeds for c in a.companies)]
    with ProcessPoolExecutor(a.jobs) as pool:
        out = pd.DataFrame(pool.map(one, jobs))
    show(out)


def show(out):
    pd.set_option("display.width", 250, "display.max_columns", 40)
    print(out.set_index(["company", "seed", "names"]).round(3).to_string())
    s = out.sum(numeric_only=True)
    print(f"\nOf the plan for places {out.places.mean():.1%} was written again exactly, and of the one for parts {out.parts.mean():.1%}")
    print(f"Families with a wrong forecast found: {s.families:.0f} of {s.of:.0f}, and {s.others:.0f} other groups. Late stores and parts: {s.late:.0f} of {s.late_of:.0f}, and {s.late_wrong:.0f} that were not late")
    print(f"Lines shown: {s.shown:.0f} of {s.lines:.0f}. {s.better / max(s.shown, 1):.0%} of them were closer to what the company would have planned with better input than its own plan. {s.differ_shown:.0f} of the {s.differ:.0f} lines that should differ were shown")
    print(f"Changed by hand: {s.hands_found:.0f} of {s.hands:.0f} found, and {s.hands_wrong:.0f} that nobody changed")
    fine = out.page.all() and s.better >= .8 * s.shown and min(out.places.fillna(1).mean(), out.parts.fillna(1).mean()) > .8 and (s.families >= .7 * s.of or bool(out.places.isna().all()))
    print("fine" if fine else "NOT FINE")
    sys.exit(not fine)


if __name__ == "__main__":
    main()
