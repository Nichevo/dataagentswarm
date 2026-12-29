"""Does the Excess finder name the stock that will not be sold, and nothing else?

    python tests/test_excess.py --seeds 1021 1022 1023 1024          # about a minute each, a few at the same time

Made-up shops in which a few things went wrong, as they do: sales of something fell to a fraction and the buyer went on as before, something is not wanted any more at all, or a delivery was
many times too large. Other things only look as if there is too much of them: they are bought in before their season. What is sold in the twelve weeks after today is known here,
so each line of the list can be checked. Next to it stands the rule that most people use: more stock than twelve weeks of what was sold lately.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import ALL, as_known, business, put, whole

from businesses import AHEAD, DAY, TODAY, W, WEEK, table, yearly                           # noqa: E402, made_up says where they are

NOW = W - AHEAD // 7                            # weeks that are known today
KINDS = ("sales fell", "not wanted any more", "a delivery far too large")


def shops(rng, stores=5, items=40):
    """Sales, stock and deliveries, and what is really left of each thing twelve weeks from now if nothing more is ordered."""
    s, n = stores, items
    level = np.exp(rng.normal(3, .7, n)) * rng.uniform(.5, 1.5, (s, 1))
    season = np.stack([yearly(rng, .3)[::7] for _ in range(3)])[np.arange(n) % 3]                    # items x weeks
    strong = rng.random(n) < .25                                                                       # things for one time of the year, which are bought in before it
    far = (np.arange(W)[None] * 7 / 365.25 - rng.random((n, 1)) + .5) % 1 - .5
    season[strong] = (.2 + 3 * np.exp(-.5 * (far / .08) ** 2))[strong]
    factor, extra, kind = np.ones((W, s, n)), np.zeros((W, s, n)), np.full((s, n), "", object)
    pairs = rng.permutation(s * n)[:3 * max(s * n // 25, 2)]
    for at, what in zip(pairs, np.repeat(KINDS, len(pairs) // 3)):
        k, i = divmod(at, n)
        kind[k, i] = what
        if what == KINDS[0]:
            factor[NOW - rng.integers(10, 40):, k, i] = rng.uniform(.08, .2)
        elif what == KINDS[1]:
            factor[NOW - rng.integers(16, 60):, k, i] = 0
        else:
            extra[NOW - rng.integers(3, 16), k, i] = np.ceil(level[k, i] * rng.uniform(25, 50))
    drift = np.exp(np.cumsum(rng.normal(0, .02, (W, s, n)), axis=0))
    demand = rng.poisson(level * season.T[:, None] * factor * drift)
    lead, ahead = rng.integers(1, 5, n), np.minimum(np.arange(W)[:, None] + rng.integers(3, 7, n), W - 1)
    believed = level * np.where(strong, season[np.arange(n), ahead], 1)[:, None]                     # the buyer knows the seasons, and nothing of what changed
    stock, coming, sold, held, orders = np.floor(believed[0] * 5), np.zeros((W + 6, s, n)), [], [], []
    for w in range(W):
        stock = stock + coming[w] + extra[w]
        sale = np.minimum(demand[w], stock)
        stock = stock - sale
        sold.append(sale), held.append(stock)
        orders += [(k, i, extra[w, k, i], 7 * (w - lead[i]) + rng.integers(7), 7 * w + rng.integers(7)) for k, i in zip(*np.nonzero(extra[w]))]
        if w == NOW - 1:
            on_its_way = coming[w + 1:].sum(0)
        target = believed[w] * (lead + 3)
        for k, i in zip(*np.nonzero(stock + coming[w + 1:].sum(0) < target)):
            units = np.ceil(target[k, i] + 2 * believed[w, k, i] - stock[k, i] - coming[w + 1:, k, i].sum())
            coming[w + lead[i], k, i] += units
            orders.append((k, i, units, 7 * w + rng.integers(7), 7 * (w + lead[i]) + rng.integers(7)))
    names, codes = [f"S{k}" for k in range(1, s + 1)], np.arange(2001, 2001 + n)
    orders = pd.DataFrame(orders, columns=["store", "item", "units", "ordered", "arrived"]).sort_values("ordered", ignore_index=True)
    orders = orders.assign(store=np.array(names)[orders.store], item=codes[orders["item"]], ordered=DAY[0] + pd.to_timedelta(orders.ordered, unit="D"), arrived=DAY[0] + pd.to_timedelta(orders.arrived, unit="D"),
                           ref=[f"PO-{50000 + k}" for k in rng.permutation(len(orders))])
    truth = table([0], dict(store=names, item=codes), stock=held[NOW - 1], coming=on_its_way, wanted=demand[NOW:].sum(0), lately=np.array(sold[NOW - 13:NOW]).sum(0), kind=kind,
                  strong=np.broadcast_to(strong, (s, n))).drop(columns="when")
    return {
        "sales": (table(WEEK, dict(store=names, item=codes), units=np.array(sold)), dict(when="when", store="thing", item="thing", units="amount")),
        "stock": (table(WEEK, dict(store=names, item=codes), on_hand=np.array(held)), dict(when="when", store="thing", item="thing", on_hand="level")),
        "deliveries": (orders, dict(ref="id", store="thing", item="thing", units="fixed", ordered="start", arrived="end")),
        "items": (pd.DataFrame(dict(item=codes, family=[f"family {k}" for k in np.arange(n) % 3])), dict(item="thing", family="thing")),
    }, truth


def one(seed):
    """The list for one company, next to what is really left: [what, the list of the swarm, the usual rule]."""
    files, truth = shops(np.random.default_rng(seed))
    with tempfile.TemporaryDirectory() as folder:
        run = whole(put(as_known(files), Path(folder) / "files"), Path(folder) / "keep")
        said = run.read("too_much")
        failed = [p for p in run.read("problems").what if "Excess finder" in p]
    truth = truth.assign(thing=truth.store + ", " + truth["item"].astype(str), left=(truth.stock + truth.coming - truth.wanted).clip(lower=0))
    said = truth.merge(said[["thing", "left", "weeks", "kind"]].rename(columns=dict(left="said", kind="called")), on="thing", how="left")
    usual = truth.stock + truth.coming - 12 / 13 * truth.lately                                             # more than twelve weeks of what was sold lately
    planted = truth.kind != ""
    out = dict(seed=seed, failed=len(failed), planted=int(planted.sum()), pieces=truth.left[planted].sum())
    for name, listed, pieces in (("swarm", said.said.notna().to_numpy(), said.said.fillna(0).to_numpy()), ("usual", (usual > 0).to_numpy(), usual.clip(lower=0).to_numpy())):
        out |= {f"{name} lines": int(listed.sum()), f"{name} right": int((listed & (truth.left > 0)).sum()), f"{name} at least": int((listed & (truth.left >= pieces - .5)).sum()),
                f"{name} found": int((listed & planted).sum()), f"{name} pieces": np.minimum(pieces, truth.left)[planted].sum(), f"{name} seasons": int((listed & truth.strong & (truth.left <= 0)).sum())}
    return out


def calm(name, seed):
    """An ordinary business, in which nothing was done to the stock: how many lines does the list have, out of how many things, and how many of them are right if that is known here?"""
    files = business(name, seed)[0]
    with tempfile.TemporaryDirectory() as folder:
        run = whole(put(as_known(files), Path(folder) / "files"), Path(folder) / "keep")
        said, things = run.read("too_much"), sum(run.wide(n).shape[1] for n in run.numbers("level") if n.things)
        finished = "Every agent finished" in (run.folder / "report.txt").read_text(encoding="utf-8")
    if name != "shops" or not len(said):
        return name, len(said), things, None, finished
    sales = files["sales"][0].assign(thing=lambda t: t.store + ", " + t["item"].astype(str))
    later = sales[sales.when > TODAY].groupby("thing").units.sum()
    return name, len(said), things, int((said.thing.map(later).fillna(0) < said.stock + said.coming.fillna(0)).sum()), finished


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1021, 1022, 1023, 1024])
    parser.add_argument("--businesses", nargs="*", default=ALL, choices=ALL, help="ordinary businesses, for lines that should not be there")
    parser.add_argument("--processes", type=int, default=3)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        rows, others = pool.map(one, args.seeds), pool.map(calm, args.businesses, [args.seeds[0]] * len(args.businesses))
        t, others = pd.DataFrame(list(rows)).set_index("seed"), list(others)
    print(t.round(0).astype(int).T.to_string(), "\n")
    total, share = t.sum(), lambda a, b: f"{100 * a / max(b, 1):.0f}%"
    for name, who in (("swarm", "The swarm"), ("usual", "The usual rule")):
        print(f"{who}: {total[f'{name} lines']:.0f} lines. Really more than is sold in twelve weeks: {share(total[f'{name} right'], total[f'{name} lines'])}. At least as many pieces left as it said: "
              f"{share(total[f'{name} at least'], total[f'{name} lines'])}. Of the {total.planted:.0f} things that went wrong it has {total[f'{name} found']:.0f}, and of the {total.pieces:,.0f} pieces that are left of "
              f"those {share(total[f'{name} pieces'], total.pieces)}. Wrong lines about things that are bought in before their season: {total[f'{name} seasons']:.0f}.")
    for name, lines, things, true, finished in others:
        print(f"An ordinary business, {name}: {lines} lines for {things} things in stock" + (f", and {true} of them are right" if true is not None else "") + ("" if finished else ". NOT EVERY AGENT FINISHED"))
    right, found = total["swarm right"] / max(total["swarm lines"], 1), total["swarm pieces"] / max(total.pieces, 1)
    few = all(finished and lines <= .06 * things and (true is None or true >= lines - 1) for _, lines, things, true, finished in others)
    fine = total.failed == 0 and right >= .9 and found >= .6 and right > total["usual right"] / max(total["usual lines"], 1) and few
    print(f"\n{'fine' if fine else 'BAD '} nine of ten lines are right, most of what is too much is found, it is right more often than the usual rule, and an ordinary business gets a few lines at most with every agent finished")
    sys.exit(0 if fine else 1)


if __name__ == "__main__":
    main()
