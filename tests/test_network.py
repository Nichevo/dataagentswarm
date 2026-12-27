"""Does the swarm draw the right map of a network, and does it know what has to be bought? On made-up companies that go on after today.

    python tests/test_network.py --seeds 1 2 3 4             # only the agents for the network, about 10 seconds
    python tests/test_network.py --seeds 1 --whole           # the whole swarm, with its own forecast of the sales

The companies are those of experiments/network: ten suppliers in several countries, three plants, two warehouses and ten stores, eight files with names that say nothing.
"""
import argparse
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from made_up import HERE, put, start, whole, work

sys.path.insert(0, str(HERE / "experiments" / "network"))
from world import World, files, hidden, names, until_today                                          # noqa: E402

from swarm.tools.network import Map                                                         # noqa: E402
from swarm.agents.planner import MISSED                                                     # noqa: E402
from swarm.agents.splitter import SLOWLY, STOP, TODAY                                      # noqa: E402
from swarm.tools.playing import both, play, ranges                                                # noqa: E402

WEEKS, BEFORE = 26, ("opener", "arranger", "linker", "reader", "guard", "list_checker", "join_checker", "mapper")
ROLES = ("supplier", "plant", "warehouse", "store")


def drawn(w, code, m, reading):
    """Is the map right? The world has numbers for everything, and the files have codes."""
    item, place = pd.Series(range(w.n), names(w)), pd.Series(range(w.places), code)
    real = {(i, a, b): q for i, a, b, q in zip(w.item, w.source, w.to, w.share) if w.rate[i, b] > 0}
    mine = {(item[m.items[r.to]], place[m.places[r.source]], place[m.places[r.to]]): r.share for r in m.links.itertuples()}
    roles = dict(zip(code, np.repeat(ROLES, [len(x) for x in (w.suppliers, w.plants, w.warehouses, w.stores)])))
    recipe = m.run.read("recipes")
    right = {(names(w)[i], names(w)[j]): w.recipe[i, j] for i, j in zip(*np.nonzero(w.recipe))}
    said = {(r.into, r.part): r.much for r in recipe.itertuples()}
    return dict(links=len(set(real) & set(mine)) / len(real), invented=len(set(mine) - set(real)), roles=np.mean([m.role[p] == roles[p] for p in m.names]),
                recipes=np.mean([abs(said.get(k, 0) - v) < .01 * v for k, v in right.items()]), off=float(reading["off"]))


def planned(w, code, m, seed):
    """What every supplier has to send to every plant: the plan against what is really sent, and against the half year before."""
    after = until_today(World(seed)).run(w.now, w.now + WEEKS)
    sent = pd.DataFrame([r for r in after.sent if r[4] >= (w.now - WEEKS) * 7], columns=["i", "a", "b", "by", "o", "l", "r", "pieces", "c"])
    item, place = pd.Series(range(w.n), names(w)), pd.Series(range(w.places), code)
    f = play(m, WEEKS, 60, seed)
    key = pd.MultiIndex.from_arrays([item[m.items[f.links.to]], place[m.places[f.links.source]], place[m.places[f.links.to]]])
    total = lambda x: x.groupby(["i", "a", "b"]).pieces.sum().reindex(key, fill_value=0).to_numpy(float)
    bought = np.array([m.role[p] == "supplier" for p in m.places[f.links.source]])
    real, before = total(sent[sent.o >= w.now * 7])[bought], total(sent[sent.o < w.now * 7])[bought]
    low, middle, high = ranges(f.sent[:, bought].sum(axis=2))
    kilos = w.weight[item[m.items[f.links.to]].to_numpy()[bought]]
    off = lambda x: np.abs(x - real) @ kilos / (real @ kilos)
    sold = after.sold[:, :, w.now:w.now + WEEKS].sum()
    return dict(repeat_off=off(before), plan_off=off(middle), holds=((real >= low) & (real <= high)).mean(), sold=(f.sold + f.missed).sum() / len(f.sold) / sold - 1)


def ran_out(w, code, m, seed):
    """What the Planner says will run out, next to what customers really miss."""
    after, short = until_today(World(seed)).run(w.now, w.now + WEEKS), m.run.read("short")
    item, place, soon = pd.Series(range(w.n), names(w)), pd.Series(range(w.places), code), slice(w.now, w.now + 8)
    if not len(short):
        return dict(chance=np.nan, happened=np.nan, warned=np.nan)
    want, sold = w.wanted, after.sold
    usual = want[:, :, w.now:w.now + WEEKS].mean(axis=2, keepdims=True)
    bad = (want - sold) > MISSED * np.maximum(want, usual)
    i, s = item[short["item"]].to_numpy(), place[short.place].to_numpy()
    lost, told = (want - sold)[:, :, soon].sum(axis=2), np.zeros(want.shape[:2], bool)
    told[i, s] = True
    return dict(chance=short.chance.mean(), happened=bad[i, s, w.now:w.now + WEEKS].any(axis=1).mean(), warned=lost[told].sum() / max(lost.sum(), 1e-9))


def unit(w):
    """What a piece of each item has cost by the time it is in each place."""
    cost = np.zeros((w.n, w.places))
    each = np.array([w.weight[i] * w.ways[a, b][k].price + w.price.get((i, a), 0) for i, a, b, k in zip(w.item, w.source, w.to, w.usual)])
    for _ in range(12):
        new = np.zeros(cost.shape)
        np.add.at(new, (w.item, w.to), w.share * (cost[w.item, w.source] + each))
        cost = np.where(w.makes, np.nan_to_num(w.make) + w.recipe @ new, new)
    return cost


def lived(seed, code, m, links, slowly, stop=None, weeks=58):
    """The next year in the made-up world, if the split changes to this one: what a sold piece cost once it has settled, and the share that customers missed, at first and when a plant stood still."""
    w = World(seed)
    p, worth = until_today(w), unit(w)
    item, place = pd.Series(range(w.n), names(w)), pd.Series(range(w.places), code)
    if stop is not None:
        p.closed = {w.now + t: [place[stop]] for t in range(STOP[0], STOP[1] + 1)}
    all_, old, new = both(m.links, links)
    w.links([(int(item[m.items[r.to]]), int(place[m.places[r.source]]), int(place[m.places[r.to]]), k) for k, r in enumerate(all_.itertuples())])
    order, had = w.share.astype(int), 0
    for t in range(weeks):
        w.share = (old + (new - old) * (min(t / slowly, 1) if slowly else 1))[order]
        if t == WEEKS:
            had = (p.position(w.now + t - 1) * worth).sum()
        p.run(w.now + t, w.now + t + 1)
    late, missed = slice(w.now + WEEKS, w.now + weeks), lambda a, b: 1 - p.sold[:, :, w.now + a:w.now + b].sum() / w.wanted[:, :, w.now + a:w.now + b].sum()
    return (p.cost[late].sum() - (p.position(w.now + weeks - 1) * worth).sum() + had) / p.sold[:, :, late].sum(), missed(0, WEEKS), missed(STOP[0], STOP[1] + 9)


def other_splits(seed, code, m):
    """What the Splitter said about each split, and what happened."""
    run, out, first = m.run, [], None
    stops = run.read("stops").query("store == ''")
    busiest = run.read("split_links").query("how == @TODAY and `from` == ''").groupby("to").pieces.sum().idxmax()
    for r in run.read("splits").itertuples():
        x = run.read("split_links").query("how == @r.how and `from` != ''")
        links = pd.DataFrame(dict(to=m.at(x["item"], x["to"]), source=m.at(x["item"], x["from"]), share=x.share, way=pd.MultiIndex.from_frame(m.ways[["from", "to", "by"]]).get_indexer(pd.MultiIndex.from_frame(x[["from", "to", "by"]]))))
        links = pd.concat([links, m.links[~m.links.to.isin(links.to)]])
        cost, slow, _ = lived(seed, code, m, links, SLOWLY)
        first = first or cost
        out.append(dict(how=r.how, saves=r.saves, saved=1 - cost / first, day=r.missed_in_a_day, day_real=lived(seed, code, m, links, 0, weeks=WEEKS + 1)[1], slow=r.missed_slowly, slow_real=slow,
                        stop=stops.missed[(stops.how == r.how) & (stops.plant == busiest)].iloc[0] + r.missed_slowly, stop_real=lived(seed, code, m, links, SLOWLY, busiest)[2]))
    return pd.DataFrame(out)


def by_month(table):
    """The same files with one line a month. The shipments keep their days."""
    out = {}
    for name, t in table.items():
        if "week" in t:
            keys = t.assign(week=pd.to_datetime(t.week).dt.strftime("%Y-%m")).groupby([c for c in t if c in ("week", "place", "item")], as_index=False)
            t = keys.last() if name == "stock" else keys.sum(min_count=1)
        out[name] = t
    return out


def heads_and_lines(table):
    """The shipments in two files: one line for each order with where it went and when, and one for each item in it."""
    s = table.pop("shipments")
    head = [c for c in s if c not in ("number", "item", "pieces", "freight")]
    s["order"] = "PO" + (s.groupby(head, dropna=False).ngroup() + 70001).astype(str)
    return table | {"orders": s.drop_duplicates("order")[["order", *head]], "order lines": s[["order", "item", "pieces", "freight"]]}


def one(job):
    seed, all_, splits, unsaid, how = job
    w = World(seed)
    table, code = files(w, until_today(w))
    if unsaid:
        table = {name: t.drop(columns=[c for c in t if t[c].isin(["sea", "air"]).any()]) for name, t in table.items()}
    if how:
        table, code = files(w, until_today(w), hide=False)
        table = by_month(table) if "monthly" in how else table
        table = heads_and_lines(table) if "orders" in how else table
        table = table if "names" in how else hidden(table, np.random.default_rng(6))
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        run = whole(put(table, folder / "files"), folder / "keep") if all_ else work(start(put(table, folder / "files"), folder / "keep"), *BEFORE)
        reading = dict(zip(run.read("reading").what, run.read("reading").column))
        if not reading:
            return dict(seed=seed, links=0.), None
        m = Map(run)
        found = dict(seed=seed) | drawn(w, code, m, reading) | planned(w, code, m, seed)
        if not all_:
            work(run, "planner", *(["splitter"] if splits else []))
        return found | ran_out(w, code, m, seed), other_splits(seed, code, m) if splits else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4])
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("--splits", action="store_true", help="also live for a year with each split, about a minute more")
    parser.add_argument("--unsaid", action="store_true", help="no column says whether something went by sea or by air")
    parser.add_argument("--monthly", dest="how", action="append_const", const="monthly", help="one line a month for sales, stock and production")
    parser.add_argument("--orders", dest="how", action="append_const", const="orders", help="shipments in two files, with a line for each order and a line for each item in it")
    parser.add_argument("--names", dest="how", action="append_const", const="names", help="files and columns have names that say what they are")
    a = parser.parse_args()
    with ProcessPoolExecutor(1 if a.whole else 4) as pool:
        both_ = list(pool.map(one, [(s, a.whole, a.splits, a.unsaid, a.how or []) for s in a.seeds]))
    r = pd.DataFrame([x for x, _ in both_])
    print(r.round(3).to_string(index=False))
    x = r.mean()
    print(f"\n{len(r)} networks. Links found {x.links:.1%}, {x.invented:.1f} invented. Suppliers, plants, warehouses and stores told apart {x.roles:.0%}, recipes right {x.recipes:.0%}. The files add up to within {x.off:.2%}.")
    print(f"What every supplier sends to every plant in the next {WEEKS} weeks: the plan is {x.plan_off:.0%} off, repeating the last {WEEKS} weeks {x.repeat_off:.0%}. The range that should hold 80% holds {x.holds:.0%}.")
    print(f"What it says will run out for customers in half a year: a chance of {x.chance:.0%} on average, and it happens in {x.happened:.0%}. Of what customers miss in the first 8 weeks, {x.warned:.0%} was said before.")
    if a.splits:
        x = pd.concat([y for _, y in both_])
        print("\nOther splits, told and what happened\n" + (100 * x.groupby("how", sort=False).mean(numeric_only=True)).round(1).assign(networks=x.groupby("how", sort=False).size()).to_string())
    return r.links.min() > .9 and r.off.max() < .02


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
