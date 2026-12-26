"""Can the brains draw the map of a network, plan through it, and find a better split? On made-up companies that go on after today.

    python test_network.py --seeds 1 2 3 4             # about 40 seconds
    python test_network.py --seeds 1 --example         # one company: its map, what to buy, and which plant should make what
"""
import argparse
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from mapping import read
from planning import both, limits, play, ranges
from splitting import FULL, split, steady, whose
from world import World, files, names, until_today

WEEKS, SLOWLY, STOP = 26, 13, (32, 37)                  # weeks that are planned, weeks in which a new split takes over, and the weeks in which a plant stands still
ROLES = ("supplier", "plant", "warehouse", "store")


class Case:
    """A company, its files, the map that was drawn from them, and which code is what."""

    def __init__(self, seed):
        self.seed, self.world = seed, World(seed)
        self.past = until_today(self.world)
        table, code = files(self.world, self.past)
        self.m = m = read(table)
        self.i, self.p = pd.Series(range(self.world.n), names(self.world))[m.items].to_numpy(), pd.Series(range(self.world.places), code)[m.places].to_numpy()

    def real(self, x):
        """Items x places as the map has them, from a table of the world."""
        return x[np.ix_(self.i, self.p)]


def drawn(c):
    """Is the map right?"""
    w, m = c.world, c.m
    real = {(i, a, b): q for i, a, b, q in zip(w.item, w.source, w.to, w.share) if w.rate[i, b] > 0}
    mine = {(c.i[i], c.p[a], c.p[b]): q for i, a, b, q in m.links[["item", "from", "to", "share"]].itertuples(index=False)}
    roles = np.repeat(ROLES, [len(x) for x in (w.suppliers, w.plants, w.warehouses, w.stores)])
    return dict(links=len(set(real) & set(mine)) / len(real), invented=len(set(mine) - set(real)), share_off=np.mean([abs(real[k] - mine[k]) for k in set(real) & set(mine)]),
                roles=np.mean([m.role(k) == roles[c.p[k]] for k in range(len(m.places))]), recipes=float(np.allclose(m.recipe, w.recipe[np.ix_(c.i, c.i)])), ways=len(m.ways), files_add_up=1 - m.off)


def planned(c):
    """What every supplier has to send to every plant: the forecast, against what is really sent."""
    w, m = c.world, c.m
    after = until_today(World(c.seed)).run(w.now, w.now + WEEKS)
    sent = pd.DataFrame([r for r in after.sent if r[4] >= (w.now - WEEKS) * 7], columns=["i", "a", "b", "by", "o", "l", "r", "pieces", "c"])
    ahead = sent.o >= w.now * 7
    total = lambda x: x.groupby(["i", "a", "b"]).pieces.sum().reindex(pd.MultiIndex.from_arrays([c.i[m.links["item"]], c.p[m.links["from"]], c.p[m.links["to"]]]), fill_value=0).to_numpy(float)
    bought = np.isin(c.p[m.links["from"]], w.suppliers)
    real, before = total(sent[ahead])[bought], total(sent[~ahead])[bought]
    futures = play(m, WEEKS, 60, c.seed)
    low, middle, high = ranges(futures.bought[:, bought].sum(axis=2))
    kilos = w.weight[c.i[m.links["item"][bought]]]
    off = lambda x: np.abs(x - real) @ kilos / (real @ kilos)
    known = play(m, WEEKS, 2, c.seed, wanted=c.real(w.wanted[:, :, w.now:w.now + WEEKS]), surprises=False).bought[0][bought].sum(axis=1)
    return dict(repeat_off=off(before), plan_off=off(middle), known_off=off(known), holds=((real >= low) & (real <= high)).mean()), futures


def unit(w):
    """What a piece of each item has cost by the time it is in each place."""
    cost = np.zeros((w.n, w.places))
    each = np.array([w.weight[i] * w.ways[a, b][k].price + w.price.get((i, a), 0) for i, a, b, k in zip(w.item, w.source, w.to, w.usual)])
    for _ in range(12):
        new = np.zeros(cost.shape)
        np.add.at(new, (w.item, w.to), w.share * (cost[w.item, w.source] + each))
        cost = np.where(w.makes, np.nan_to_num(w.make) + w.recipe @ new, new)
    return cost


def lived(c, links, slowly, stop=None, weeks=58):
    """The next year in the made-up world, if the split changes to this one. Returns what a sold piece cost once the split has settled, and the share that customers missed: at first, and when a plant stood still."""
    w = World(c.seed)
    p, worth = until_today(w), unit(w)
    if stop is not None:
        p.closed = {w.now + t: [c.p[stop]] for t in range(STOP[0], STOP[1] + 1)}
    all_, old, new = both(c.m.links, links)
    w.links([(int(c.i[i]), int(c.p[a]), int(c.p[b]), k) for k, (i, a, b) in enumerate(all_[["item", "from", "to"]].itertuples(index=False))])
    order = w.share.astype(int)
    had = 0
    for t in range(weeks):
        w.share = (old + (new - old) * (min(t / slowly, 1) if slowly else 1))[order]
        if t == WEEKS:
            had = (p.position(w.now + t - 1) * worth).sum()
        p.run(w.now + t, w.now + t + 1)
    late, first = slice(w.now + WEEKS, w.now + weeks), slice(w.now, w.now + WEEKS)
    missed = lambda s: 1 - p.sold[:, :, s].sum() / w.wanted[:, :, s].sum()
    return (p.cost[late].sum() - (p.position(w.now + weeks - 1) * worth).sum() + had) / p.sold[:, :, late].sum(), missed(first), missed(slice(w.now + STOP[0], w.now + STOP[1] + 9))


def splits(c, futures):
    """Today's split and three others."""
    m, (limit, top) = c.m, limits(c.m)
    demand = (futures.sold + futures.missed).sum(axis=3).mean(axis=0)
    room = np.where(np.isfinite(limit), limit, top)
    load = steady(m, demand, m.links)[1].sum(axis=0) / WEEKS
    return demand, {"as it is today": m.links, "cheapest, with the suppliers of today": split(m, demand, room, WEEKS, True)[0], "cheapest": split(m, demand, room, WEEKS)[0],
                    "cheapest, and no plant makes more than today": split(m, demand, np.minimum(room, load * 1.05 / FULL), WEEKS)[0]}


def chosen(c, futures):
    m, rows = c.m, []
    demand, options = splits(c, futures)
    before = steady(m, demand, m.links)[0]
    busiest = int(steady(m, demand, m.links)[1].sum(axis=0).argmax())
    for how, links in options.items():
        told_missed = lambda x, a, b: x.missed[:, :, :, a:b].sum() / (x.sold + x.missed)[:, :, :, a:b].sum()
        slow, fast = play(m, 47, 12, c.seed, links=links, slowly=SLOWLY, closed=[(busiest, *STOP)]), play(m, WEEKS, 12, c.seed, links=links)
        cost, missed_slow, stopped = lived(c, links, SLOWLY, busiest)
        cost = lived(c, links, SLOWLY)[0]
        rows.append(dict(how=how, seed=c.seed, saves_told=1 - steady(m, demand, links)[0] / before, cost=cost, slow_told=told_missed(slow, 0, WEEKS), slow_real=missed_slow, fast_told=told_missed(fast, 0, WEEKS),
                         fast_real=lived(c, links, 0, weeks=WEEKS + 1)[1], stop_told=told_missed(slow, STOP[0], STOP[1] + 9), stop_real=stopped))
    out = pd.DataFrame(rows)
    out["saves_real"] = 1 - out.cost / out.cost.iloc[0]
    return out


def one(seed):
    c = Case(seed)
    plan, futures = planned(c)
    return drawn(c) | plan, chosen(c, futures)


def example(seed):
    c = Case(seed)
    m, futures = c.m, play(c.m, WEEKS, 60, seed)
    land, role = m.about.iloc[:, 0].to_numpy(), np.array([m.role(k) for k in range(len(m.places))])
    print("Ways between places, as found in the files\n")
    legs = m.ways.assign(a=role[m.ways["from"]], b=role[m.ways["to"]], x=land[m.ways["from"]], y=land[m.ways["to"]])
    for r in legs[legs.a.isin(["supplier", "plant"])].sort_values(["a", "from", "to", "days"]).itertuples():
        print(f"   {m.places[r._1]} ({r.a}, {r.x}) to {m.places[r.to]} ({r.b}, {r.y}) by {r.by}: {r.low:.0f} to {r.high:.0f} days, {r.freight:.2f} a piece")
    s, bought = m.links, role[m.links["from"]] == "supplier"
    low, middle, high = ranges(futures.bought.sum(axis=2))
    print(f"\nWhat has to come in the next {WEEKS} weeks\n")
    for k in np.flatnonzero(bought)[:12]:
        print(f"   {m.items[s['item'][k]]} from {m.places[s['from'][k]]} ({land[s['from'][k]]}) to {m.places[s['to'][k]]}: {middle[k]:,.0f}, and between {low[k]:,.0f} and {high[k]:,.0f}")
    demand, options = splits(c, futures)
    print("\nWhat the plants make, and what a year costs against today\n")
    for how, links in options.items():
        cost, made, _ = steady(m, demand, links)
        print(f"   {how}: {', '.join(f'{m.places[q]} {made[:, q].sum() / WEEKS:,.0f} a week' for q in np.flatnonzero(role == 'plant'))}, {cost / steady(m, demand, m.links)[0] - 1:+.1%}")
        if how in ("as it is today", "cheapest"):
            from_ = np.einsum("ip,ipq->pq", demand, whose(m, links, made))
            for p in np.flatnonzero(role == "store")[:4]:
                print(f"      store {m.places[p]} gets " + ", ".join(f"{from_[p, q] / demand[:, p].sum():.0%} from {m.places[q]}" for q in np.flatnonzero(role == "plant")))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4])
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--example", action="store_true")
    a = parser.parse_args()
    if a.example:
        return example(a.seeds[0])
    with ProcessPoolExecutor(a.processes) as pool:
        both_ = list(pool.map(one, a.seeds))
    r, s = pd.DataFrame([x[0] for x in both_]).mean(), pd.concat([x[1] for x in both_])
    print(f"{len(a.seeds)} networks\n\nThe map\n   links found {r.links:.1%}, invented {r.invented:.1f}, their shares {r.share_off:.3f} off. Suppliers, plants, warehouses and stores told apart: {r.roles:.0%}. Recipes right: {r.recipes:.0%}. Ways on legs: {r.ways:.0f}")
    print(f"\nWhat every supplier sends to every plant in the next {WEEKS} weeks\n   repeating the last {WEEKS} weeks {r.repeat_off:.0%} off, the plan {r.plan_off:.0%} off, the plan if sales were known {r.known_off:.0%} off. The range that should hold 80% holds {r.holds:.0%}")
    print("\nAnother split (told by the brains / what happened)")
    for how, x in s.groupby("how", sort=False):
        x = x.mean(numeric_only=True)
        print(f"   {how:44} saves {x.saves_told:5.1%} / {x.saves_real:5.1%}   customers miss, if it changes in a day {x.fast_told:5.2%} / {x.fast_real:5.2%}, in {SLOWLY} weeks {x.slow_told:5.2%} / {x.slow_real:5.2%}, when the largest plant stops {x.stop_told:5.1%} / {x.stop_real:5.1%}")


if __name__ == "__main__":
    main()
