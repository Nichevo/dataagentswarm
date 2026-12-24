"""Do the brains understand how these companies plan, and what is really happening there?

    python test_drp.py --seeds 6 7 8 9

Five made-up companies for each seed, see systems.py. The brains get their files, with every name hidden, and nothing else.
Afterwards the same company is played again with other settings or without one of its troubles, and with the same customers.
So what the brains say would have happened can be put next to what really happens.
"""
import argparse
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "any-data"))
from comparing import marks                                                             # noqa: E402
from connecting import Data, connect                                                    # noqa: E402
from expecting import forecasts, should_send, will_happen                               # noqa: E402
from explaining import came_in, labels_of, measures, nothing_came, reasons, remembers, who_and_when, why_empty      # noqa: E402
from planning import learn                                                              # noqa: E402
from reading import read                                                                # noqa: E402
from replaying import Played, best_safety, lines_for, past_of, really, replay           # noqa: E402
from systems import SYSTEMS, Company, leaves, run                                       # noqa: E402

warnings.filterwarnings("ignore")
GOAL = .98                                              # the share of what customers want that they should get
CHANGES = {"half the safety stock": dict(safety=.5), "half as much again": dict(safety=1.5), "trucks a week longer": dict(truck=1), "cases twice as large": dict(size=2),
           "trucks half as often": dict(often=2), "forecast 10% lower": dict(forecast=.9), "forecast 10% higher": dict(forecast=1.1)}


def one(job):
    name, seed = job
    company = Company(name, seed)
    kept = company.system.times[0]
    tables, today = read({k: t.astype(str).replace({"nan": None, "NaT": None}) for k, t in company.files().items()})
    data, learned = Data(tables, today), learn(tables)
    found = connect(data)
    past, out = past_of(data, found, learned), {}
    rows, rule, _ = learned.rules["sells"]
    item, place = past.things.iloc[:, 0].to_numpy(), past.things.iloc[:, 1].to_numpy()
    mine = np.array([(int(i) - 1000) // 7 * len(company.region) + int(p[1:]) - 1 for i, p in zip(item, place)])       # the same rows in the company

    def true(weeks, **settings):
        """What really happens in the last weeks before today, with other settings."""
        c = Company(name, seed, **settings) if settings else company
        get = lambda k: np.array([w[k] for w in c.past[kept - weeks:kept]]).T[mine]
        return Played(get("stock"), get("sold"), c.wanted[mine][:, kept - weeks:kept], get("sent"))

    # The rules: learned from the first part of the plan and checked on the rest, and then used on a forecast that nobody has seen before
    out["later weeks right"] = {k: r[2] for k, r in learned.rules.items()}
    out["plan redone"] = learned.redone()
    out["another forecast right"] = another_forecast(company, learned, mine)
    out["system"] = dict(line=[(x.unit, x.by or x.source) for x in rule.line], full=None if rule.full is rule.line else [(x.unit, x.by or x.source) for x in rule.full], from_files=rule.source)

    # The forecast that was already there
    guesses, best, tables, steps, lean, _ = forecasts(data, found, learned, past)
    family = company.family[company.item][mine]
    out["forecast"] = dict(steps=steps, best=best, off=marks(tables).set_index("forecast")["off"].to_dict(), lean_off=float(np.mean(np.abs(1 / lean - company.wrong[family]))))

    # The past again, as it was and with other settings
    played = replay(learned, past)
    weeks = played.stock.shape[1]
    side = lambda a, b: {k: [a.summary()[k], b.summary()[k]] for k in ("served", "empty", "stock")} | {"apart": float(np.abs(a.stock.mean(1) - b.stock.mean(1)).sum() / b.stock.mean(1).sum())}
    out["as it was"] = side(played, really(past, played))
    out["changed"] = {k: side(replay(learned, past, **s), true(weeks, **s)) for k, s in CHANGES.items() if not (company.system.exact and "size" in s)}

    # The best safety stock, set on the first part of the past and played on the last. The warehouse has enough
    count = past.sold.shape[1]
    middle, out["safety stock"] = (max(int(learned.weeks.max()) + 1, count // 3) + count) // 2, {}
    for r in best_safety(learned, past, GOAL).to_dict("records"):
        settings = lines_for(learned, past, slice(0, middle))[r["way"]](r["dial"])
        then = replay(learned, past, start=middle - int(learned.weeks.max()) - 2, short=0, **settings)
        if "line" in settings:
            line = np.zeros(len(mine))
            line[mine] = settings["line"]
            settings = dict(line=line)
        out["safety stock"][r["way"]] = side(then, true(then.stock.shape[1], without=("short",), **settings)) | dict(dial=r["dial"])
    then = replay(learned, past, start=middle - int(learned.weeks.max()) - 2, short=0)
    out["safety stock"]["now"] = side(then, true(then.stock.shape[1], without=("short",)))

    # From a forecast and the stock on hand to shipments and stock levels
    after = will_happen(learned, past, guesses[best])
    n = after.stock.shape[1]
    later = {k: np.array([w[k] for w in company.past[kept:kept + n]]).T[mine] for k in ("stock", "sent")}
    plan = {"stock": np.maximum(learned.sheet.x[learned.balance.left][rows][:, :n], 0), "sent": learned.sheet.x[learned.ship][rows][:, :n]}
    off = lambda a, b: float(np.abs(a - b).sum() / b.sum())
    out["ahead"] = {"stock": {k: [off(x["stock"][:, k - 1], later["stock"][:, k - 1]) for x in (plan, dict(stock=after.stock))] for k in ((2, 4, 6) if company.system.months else (4, 8, 12))},
                    "shipments": [off(x.sum(1), later["sent"].sum(1)) for x in (plan["sent"], after.sent)]}

    # What is really happening
    more = out["changed"]["forecast 10% higher"]["stock"][1] / out["as it was"]["stock"][1] - 1
    out["happening"], factor = happening(company, data, learned, past, item, place, family, kept)
    out["10% more forecast"] = [next((r[2] for r in out["happening"]["stock is explained by"] if r[0] == "forecast"), None), more]
    causes, without = why_empty(learned, past, factor)
    out["why empty"] = {k: float(v.mean()) for k, v in causes.items()}
    out["without"] = {"+".join(k) or "nothing": [without[k], true(weeks, **(dict(without=k) if k else {})).summary()["empty"]] for k in [(), ("short",), ("late",), ("lean",), ("error",), ("short", "late", "lean", "error")]}
    return job, out


def another_forecast(company, learned, mine):
    """A forecast with ups and downs that were never there. Both make a plan from it: the company's own system, and the rules that were learned."""
    rng, s, (_, shown, _) = np.random.default_rng(99), company.system, company.system.times
    stores, hub = company.plan["stores"], company.plan["hub"]
    items = len(company.case)
    new = np.round(stores["forecast"] * rng.lognormal(0, .3, stores["forecast"].shape) * rng.lognormal(0, .3, (len(company.item), 1)), 1)
    arrive, left = run(s, company.shops, new, stores["stock"], stores["due"], company.now)
    ship = leaves(arrive, company.shops["lead"])
    ship[:, :s.fixed] = stores["ship"][:, :s.fixed]
    need = np.stack([np.bincount(company.item, x, items) for x in ship.T], axis=1)
    more, _ = run(company.hub_system, company.hub, need, hub["stock"], hub["due"], company.now)
    got, until, week = should_send(learned, new[mine][:, :shown]), learned.until(), np.arange(shown)
    out = {}
    for kind, (rows, _, _) in learned.rules.items():
        real = arrive[mine] if kind == "sells" else more[[(int(i) - 1000) // 7 for i in learned.sheet.rows.iloc[rows, 0]]]
        a, b = got["arrive"][rows], real[:, :shown]
        use = ((a > 0) | (b > 0)) & (week < until[rows][:, None])
        out[kind] = float(np.mean(np.abs(a - b)[use] <= .5))
    return out


def happening(company, data, learned, past, item, place, family, kept):
    """Who is different and when, against who really is. Also returns what each forecast has to be multiplied by."""
    labels, numbers = labels_of(data, learned), measures(learned, past)
    say = {k: who_and_when(k, *numbers[k], labels, item) for k in ("forecast", "sent", "late")}
    rows = lambda x: set(np.flatnonzero(x).tolist())
    always = lambda d: d.first == 0 and d.last == past.sold.shape[1] - 1
    leans = [rows(family == f) for f in (company.high, company.low)]
    lates = [rows(place == f"S{k + 1:02d}") for k in np.flatnonzero(company.late)]
    out = dict(leans=[sum(set(d.rows) == x and always(d) for d in say["forecast"] for x in leans), len(leans)], lates=[sum(set(d.rows) == x and always(d) for d in say["late"] for x in lates), len(lates)])
    size = [abs(d.value - company.wrong[family[d.rows[0]]]) for d in say["forecast"] if set(d.rows) in leans]
    out["lean apart"] = float(np.mean(size)) if size else None

    stopped = rows(family == company.stop[0])
    trips = pd.DataFrame([x for x in company.trips if company.family[x[0]] == company.stop[0]], columns=["item", "place", "out", "in", "asked", "sent"]).groupby("out")[["asked", "sent"]].sum()
    short = (trips["sent"] < .9 * trips["asked"]).reindex(range(-kept, 0), fill_value=False).to_numpy()                    # really: less than 90% was sent
    truth, best = np.flatnonzero(short & (np.arange(kept) - kept > company.stop[1])), None
    for d in say["sent"]:
        if set(d.rows) == stopped and d.first <= truth.max() and d.last >= truth.min():
            best = best or d
    out["shortage"] = best is not None and [[best.first - kept, best.last - kept], [int(truth.min()) - kept, int(truth.max()) - kept]]
    supply = came_in(data, past)
    came = supply and best and nothing_came(best, supply, past, learned)
    lead = int(company.hub["lead"][0])
    out["nothing came in"] = [came and [int(w) - kept for w in came], [int(company.stop[1]) + lead, int(company.stop[2]) + lead - 1]]
    out["other"] = [f"{d.measure}: {d.label} {d.who} {d.value:.2f} against {d.rest:.2f}, {d.first - kept} to {d.last - kept}" for k, ds in say.items() for d in ds
                    if not (k == "forecast" and set(d.rows) in leans or k == "late" and set(d.rows) in lates or k == "sent" and set(d.rows) == stopped and d.last >= truth.min() and d.first <= truth.max())]

    every, right = np.array(company.system.trucks)[company.region], []
    for r in remembers(learned, past):
        k = int(r.place[1:]) - 1
        right.append([r.weeks, int(1 + company.system.fixed + company.lead[k] + company.late[k] + every[k] - 1)])
    out["remembers"] = right

    size = past.wanted.mean(axis=1)
    facts = {k: v for k, v in labels.items()} | {k: a.sum(axis=1) / np.maximum(b.sum(axis=1), 1e-9) for k, (a, b) in numbers.items() if k in ("forecast", "late", "sent")}
    facts |= {k + suffix: x / by for k, x in _numbers(data, learned).items() for suffix, by in (("", 1), (" in weeks of sales", size))} | {"size": size}
    why = reasons(past.stock.mean(axis=1) / size, facts, item)
    out["stock is explained by"] = [[r.name, r.share, r.per] for r in why]
    factor = np.ones(len(item))
    for d in say["forecast"]:
        factor[d.rows] *= d.rest / d.value
    return out, factor


def _numbers(data, learned):
    from planning import facts_about
    return facts_about(learned.sheet, list(data.tables.values()), learned.rules["sells"][0])[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    parser.add_argument("--save", type=Path, help="file to write the results to")
    args = parser.parse_args()
    results = {}
    with ProcessPoolExecutor(4) as pool:
        for (name, seed), result in pool.map(one, [(n, s) for s in args.seeds for n in args.systems]):
            results.setdefault(name, {})[f"seed-{seed}"] = result
    text = json.dumps(json.loads(json.dumps(results, default=float), parse_float=lambda v: round(float(v), 4)), indent=1)
    if args.save:
        args.save.write_text(text + "\n")
    summarise(json.loads(text))


def summarise(results):
    mean, share = lambda x: float(np.mean(list(x))), lambda x, digits=1: f"{100 * x:.{digits}f}%"

    def table(title, head, rows):
        rows = [[str(x) for x in r] for r in rows]
        width = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
        print(f"\n{title}")
        print("\n".join("  ".join(x.ljust(w) if i == 0 else x.rjust(w) for i, (x, w) in enumerate(zip(r, width))) for r in [head, *rows]))

    runs = {name: list(seeds.values()) for name, seeds in results.items()}
    everyone = [r for rs in runs.values() for r in rs]
    lowest = lambda rs, get: min(get(r) for r in rs)
    table("The rules. Share of numbers that are exactly right, and the lowest of all companies", ["", "weeks not learned from", "lowest", "whole plan again", "lowest", "another forecast", "lowest"],
          [[name, *(share(f([get(r) for r in rs])) for get in (lambda r: min(r["later weeks right"].values()), lambda r: min(r["plan redone"].values()), lambda r: min(r["another forecast right"].values())) for f in (np.mean, np.min))] for name, rs in runs.items()])
    pair = lambda x, k, digits=1: f"{100 * x[k][0]:.{digits}f} / {100 * x[k][1]:.{digits}f}" if k != "stock" else f"{x[k][0]:.2f} / {x[k][1]:.2f}"
    average = lambda xs: {k: np.mean([x[k] for x in xs], axis=0) for k in ("served", "empty", "stock")} | {"apart": mean(x["apart"] for x in xs)}
    table("The past again, with nothing changed: brains / really", ["", "served", "shelf empty", "stock in weeks of sales", "stock of each item and store is off by"],
          [[name, pair(a, "served"), pair(a, "empty"), pair(a, "stock"), share(a["apart"])] for name, rs in runs.items() for a in [average([r["as it was"] for r in rs])]])
    moved = lambda r, k, what: [r["changed"][k][what][j] - r["as it was"][what][j] for j in (0, 1)]
    table("And with one thing changed: what it does to the share served, and to the stock. Brains / really, all companies", ["", "served", "stock in weeks", "same direction"],
          [[k, "{:+.1f} / {:+.1f} points".format(*(100 * np.mean([moved(r, k, "served") for r in rs], axis=0))), "{:+.2f} / {:+.2f}".format(*np.mean([moved(r, k, "stock") for r in rs], axis=0)),
            f"{sum(a * b > 0 or max(abs(a), abs(b)) < .05 for a, b in (moved(r, k, 'stock') for r in rs))} of {len(rs)}"] for k in CHANGES for rs in [[r for r in everyone if k in r["changed"]]] if rs])
    table(f"Safety stock to serve {share(GOAL, 0)}, on weeks that it was not set on: really served, stock in weeks of sales", ["", *(k for k in next(iter(everyone))["safety stock"])],
          [[name, *(f"{100 * a['served'][1]:.1f}%, {a['stock'][1]:.2f}" for k in rs[0]["safety stock"] for a in [average([r["safety stock"][k] for r in rs])])] for name, rs in runs.items()])
    table("The forecast in the files: how far off", ["", *(k for k in everyone[0]["forecast"]["off"]), "weeks ahead found", "usual lean off by"],
          [[name, *(share(mean(r["forecast"]["off"][k] for r in rs)) for k in rs[0]["forecast"]["off"]), f"{sum(r['forecast']['steps'] == 1 for r in rs)} of {len(rs)}", share(mean(r["forecast"]["lean_off"] for r in rs))] for name, rs in runs.items()])
    table("From today on: how far off the stock is, and all shipments. The plan / brains", ["", "first", "second", "third", "shipments"],
          [[name, *(" / ".join(share(v, 0) for v in np.mean([list(r["ahead"]["stock"].values())[k] for r in rs], axis=0)) for k in range(3)), " / ".join(share(v, 0) for v in np.mean([r["ahead"]["shipments"] for r in rs], axis=0))] for name, rs in runs.items()])
    found = lambda rs, k: "{} of {}".format(*np.sum([r["happening"][k] for r in rs], axis=0))
    same = lambda x: x and x[0] and max(abs(a - b) for a, b in zip(*x)) <= 1
    table("What is really happening: found", ["", "forecast too high or low", "late trucks", "shortage", "its weeks", "when nothing came in", "other", "weeks a surprise stays"],
          [[name, found(rs, "leans"), found(rs, "lates"), f"{sum(bool(r['happening']['shortage']) for r in rs)} of {len(rs)}", f"{sum(bool(same(r['happening']['shortage'])) for r in rs)} of {len(rs)}", f"{sum(bool(same(r['happening']['nothing came in'])) for r in rs)} of {len(rs)}",
            sum(len(r["happening"]["other"]) for r in rs), f"{sum(a == b for r in rs for a, b in r['happening']['remembers'])} of {sum(len(r['happening']['remembers']) for r in rs)}"] for name, rs in runs.items()])
    learned = {name: [r["10% more forecast"] for r in rs if r["10% more forecast"][0] is not None] for name, rs in runs.items()}
    table("What 10% more forecast does to the stock: seen in the files / really", ["", "found", "more stock"],
          [[name, f"{len(x)} of {len(runs[name])}", "{:+.0f}% / {:+.0f}%".format(*(100 * np.mean(x, axis=0))) if x else ""] for name, x in learned.items()])
    table("Empty shelves without one of the causes: brains / really", ["", *everyone[0]["without"]], [[name, *("{:.1f}% / {:.1f}%".format(*(100 * np.mean([r["without"][k] for r in rs], axis=0))) for k in rs[0]["without"])] for name, rs in runs.items()])
    table("So why were they empty?", ["", *everyone[0]["why empty"]], [[name, *(share(mean(r["why empty"][k] for r in rs)) for k in rs[0]["why empty"])] for name, rs in runs.items()])


if __name__ == "__main__":
    main()
