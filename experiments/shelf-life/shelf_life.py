"""Shelf life counts from the day something was made, not from the day it reached the store. Can the brains see how old everything is, if no file says so?

    python shelf_life.py --seeds 11 12 13

A made-up company makes 24 items, keeps them at the factory until they are released, ships them to a warehouse far away, and from there to 8 stores. The files are the
usual ones: what was made, what was shipped and when it arrived, what was sold, and the stock at the end of each week. No file knows a batch, an expiry date or a
write-off. What went out of date is just gone from the shelf, and so are a few pieces that were broken or stolen.

The brains follow everything that was made through the files, oldest first. Then they guess how long each item keeps, and what the clock starts with. For each guess they
work out what should have gone out of date in which week, and hold that against the stock that really disappeared.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import numpy as np

WEEKS, ITEMS, STORES = 156, 24, 8
FACTORY, WAREHOUSE = 0, 1                                   # the stores come after these
MADE, ARRIVED = "since it was made", "since it arrived"     # what the clock may start with
NONE = "no limit"
FRESH = .25                                                 # the share of customers who reach for the newest one, as the brains believe. Really it is 0 to 50%
WRONG = .1                                                  # and the share of loads for which the warehouse does not take the oldest. The brains do not know that
BLOCK = 4                                                   # weeks that are looked at together, because a guess can be a week or two off
SURE = .5                                                   # how well a guess has to fit, or they say that they cannot tell


@dataclass
class Item:
    """How one item really is. The brains never see this."""
    keeps: int                                              # weeks
    clock: str                                              # from the day it was made, or, as for frozen food that is thawed there, from the day it got to the store
    sells: np.ndarray                                       # a week, in each store
    batch: int                                              # weeks of sales that are made in one go
    case: int
    cover: int                                              # weeks of sales that a store wants to have
    release: int                                            # weeks at the factory
    sea: int                                                # weeks to the warehouse
    fresh: float                                            # the share of customers who reach for the newest one


@dataclass
class Files:
    """What is in the files about one item: weeks x places, and one line for each shipment."""
    made: np.ndarray
    sold: np.ndarray
    stock: np.ndarray
    shipped: list = field(default_factory=list)             # left, arrived, from, to, pieces


def item(rng):
    batch, cover, release, sea = (int(rng.integers(*x)) for x in ((6, 17), (3, 9), (1, 4), (3, 9)))
    clock = MADE if rng.random() < .75 else ARRIVED
    return Item(cover + (release + sea + int(rng.integers(6, 25)) if clock == MADE else int(rng.integers(1, 7))), clock, rng.gamma(2., 1.5, STORES) + .3, batch, int(rng.choice([4, 6, 12])), cover, release, sea, rng.uniform(0, .5))


# One item at one place: a list of [made in week, arrived in week, pieces], oldest first

def add(pile, made, arrived, pieces):
    pile.append([made, arrived, pieces])
    pile.sort(key=lambda b: b[0])


def take(pile, pieces, newest=False):
    """Takes so many pieces away, and says which."""
    out = []
    while pieces > 1e-9 and pile:
        b = pile[-1 if newest else 0]
        n = min(b[2], pieces)
        out.append((b[0], b[1], n))
        b[2] -= n
        pieces -= n
        if b[2] <= 1e-9:
            pile.remove(b)
    return out


def in_time(pile, pieces, have, a_week, last, case):
    """Takes so many pieces, oldest first, but from each batch only what a store still sells before its last day. A store with nothing always gets a case, of the newest."""
    out, bare = [], have == 0
    for b in list(pile):
        can = a_week * (last + b[0]) - have
        n = min(b[2], pieces, np.ceil(can) if can >= 1 else 0)
        if n > 0:
            out.append((b[0], b[1], n))
            b[2] -= n
            have, pieces = have + n, pieces - n
    pile[:] = [b for b in pile if b[2] > 1e-9]
    return out or (take(pile, min(case, total(pile)), True) if bare and pieces > 0 else [])


def total(pile):
    return sum(b[2] for b in pile)


def too_old(pile, place, t, clock, keeps):
    return [b for b in pile if t - b[0] >= keeps] if clock == MADE else [b for b in pile if t - b[1] >= keeps] if place > WAREHOUSE else []


def play(it, seed, limit=NONE, keeps=0, late=0):
    """Three years of one item. With a limit, no store gets more than what sells in time, going by `keeps` weeks and that clock. `late` is how many weeks less are made in one go."""
    rng = np.random.default_rng(seed)
    places, everywhere = 2 + STORES, it.sells.sum()
    files, piles, coming = Files(np.zeros(WEEKS), np.zeros((WEEKS, places)), np.zeros((WEEKS, places))), [[] for _ in range(places)], []
    wanted, gone, age = 0, 0, np.full((WEEKS, places), np.nan)
    add(piles[WAREHOUSE], 0, 0, np.ceil(everywhere * (it.release + it.sea + 6)))
    for s in range(STORES):
        add(piles[2 + s], 0, 0, np.ceil(it.sells[s] * it.cover))
    files.start = np.array([total(p) for p in piles])

    def send(a, b, load, trip):
        if load:
            coming.append((t + trip, b, load))
            files.shipped.append((t, t + trip, a, b, sum(x[2] for x in load)))

    for t in range(WEEKS):
        for load in [c for c in coming if c[0] == t]:
            coming.remove(load)
            for made, _, n in load[2]:
                add(piles[load[1]], made, t, n)
        for p, pile in enumerate(piles):                    # out of date, broken or stolen
            old = too_old(pile, p, t, it.clock, it.keeps)
            gone += sum(b[2] for b in old)
            for b in old:
                pile.remove(b)
            take(pile, rng.binomial(int(total(pile)), .001))
        season = 1 + .25 * np.sin(2 * np.pi * t / 52)
        for s in range(STORES):
            want = rng.poisson(it.sells[s] * season)
            pile, newest = piles[2 + s], rng.binomial(want, it.fresh)
            sold = sum(n for *_, n in take(pile, want - newest) + take(pile, newest, True))
            sold += sum(n for *_, n in take(pile, want - sold)) if sold < want else 0
            files.sold[t, 2 + s], wanted = sold, wanted + want
        for s in range(STORES):                             # the warehouse fills up the stores
            pile, a_week = piles[WAREHOUSE], it.sells[s]
            have = total(piles[2 + s]) + sum(n for _, to, load in coming if to == 2 + s for *_, n in load)
            n = np.ceil(max(a_week * it.cover - have, 0) / it.case) * it.case
            if limit == ARRIVED and have > 0:               # no more than what sells in time, as if everything were new when it gets there
                n = min(n, max(np.floor((a_week * keeps - have) / it.case) * it.case, 0))
            load = in_time(pile, n, have, a_week, keeps - t - 1, it.case) if limit == MADE else take(pile, n, rng.random() < WRONG)
            send(WAREHOUSE, 2 + s, load, 1 + int(rng.random() < .15))
        ready = [b for b in piles[FACTORY] if t - b[0] >= it.release]
        if ready:
            load = [(b[0], b[1], b[2]) for b in ready]
            for b in ready:
                piles[FACTORY].remove(b)
            send(FACTORY, WAREHOUSE, load, max(it.sea + int(rng.integers(-1, 3)), 1))
        for p, pile in enumerate(piles):
            files.stock[t, p] = total(pile)
            if pile:
                age[t, p] = sum((t - b[0]) * b[2] for b in pile) / total(pile)
        have = sum(map(total, piles)) + sum(n for *_, load in coming for *_, n in load)
        if have < everywhere * (it.release + it.sea + it.cover + 4):
            n = np.ceil(everywhere * max(it.batch - late, 2))
            files.made[t] = n
            add(piles[FACTORY], t, t, n)
            files.stock[t, FACTORY] += n
    return files, dict(age=age, gone=gone, wanted=wanted, sold=files.sold.sum(), made=files.made.sum() + files.start.sum(), runs=int((files.made > 0).sum()))


# What the brains do. They only see the files

def follow(files, clock=None, keeps=None):
    """Follows everything through the files, oldest first. Says how old the stock is, how old each shipment was, and what disappeared without a reason.

    With a guess of how long it keeps, it also says how much should have gone out of date in each week.
    """
    places = files.stock.shape[1]
    piles, arriving, leaving = [[] for _ in range(places)], {}, {}
    for left, arrived, a, b, n in files.shipped:
        leaving.setdefault(left, []).append((arrived, a, b, n))
    age, lost, said, ages, trips = np.full((WEEKS, places), np.nan), np.zeros((WEEKS, places)), np.zeros((WEEKS, places)), [], []
    for p in range(places):
        if files.start[p]:
            add(piles[p], 0, 0, files.start[p])
    for t in range(WEEKS):
        for to, load in arriving.pop(t, []):
            for made, _, n in load:
                add(piles[to], made, t, n)
        out = [[] for _ in range(places)]
        if keeps:
            for p, pile in enumerate(piles):
                old = too_old(pile, p, t, clock, keeps)
                said[t, p] = sum(b[2] for b in old)
                for b in old:
                    pile.remove(b)
                    out[p].append(b)
        for p in range(2, places):
            newest = round(FRESH * files.sold[t, p])
            take(piles[p], files.sold[t, p] - newest)
            take(piles[p], newest, True)
        for arrived, a, b, n in leaving.get(t, []):
            load = take(piles[a], n)
            if b >= 2 and load:
                trips.append(max(arrived - made for made, *_ in load))
            arriving.setdefault(arrived, []).append((b, load))
        if files.made[t]:
            add(piles[FACTORY], t, t, files.made[t])
        for p, pile in enumerate(piles):                    # the stock in the file is right, so what is too much is gone, and what is missing did not go out of date
            more = total(pile) - files.stock[t, p]
            if more > 0:
                for made, arrived, n in take(pile, more):
                    ages.append((t - made, t - arrived, n))
                lost[t, p] = more
            for b in sorted(out[p], key=lambda b: -b[0]):
                n = min(b[2], files.stock[t, p] - total(pile))
                if n > 0:
                    add(pile, b[0], b[1], n)
                b[2] -= max(n, 0)
            lost[t, p] += sum(b[2] for b in out[p])
            if pile:
                age[t, p] = sum((t - b[0]) * b[2] for b in pile) / total(pile)
    return age, lost, said, ages, trips


def how_long(files):
    """What the clock starts with, how long it keeps, how well that fits, how old the oldest is when it gets to a store, and how long it keeps if somebody thinks that the clock starts there.
    The first two are None if it cannot tell."""
    _, lost, _, ages, trips = follow(files)
    path, blocks = float(np.quantile(trips, .9)), np.arange(WEEKS) // BLOCK
    add_up = lambda x: np.stack([np.bincount(blocks, column) for column in x.T])
    real, best = add_up(lost), {}
    for k, clock in enumerate((MADE, ARRIVED)):
        for keeps in range(4, max(a[k] for a in ages) + 5):
            said = add_up(follow(files, clock, keeps)[2])
            best[clock, keeps] = 1 - np.abs(said - real).sum() / max((said + real).sum(), 1e-9)
    clock, keeps = max(best, key=best.get)
    fits = best[clock, keeps]
    return *((clock, keeps) if fits > SURE else (None, None)), fits, path, max((k for k in best if k[0] == ARRIVED), key=best.get)[1]


def last_one(files, clock):
    """How old the last piece of a batch is when it is sold, as things go now, in weeks since the clock started. If it had not been thrown away before."""
    a_week = files.sold[52:].sum(axis=1).mean()
    in_stores = np.median(files.stock[52:, 2:].sum(axis=1)) / a_week
    if clock == ARRIVED:
        return in_stores
    made, there = np.flatnonzero(files.made), [arrived for _, arrived, _, to, _ in files.shipped if to == WAREHOUSE and arrived < WEEKS]
    trip = np.quantile([b - max(made[made <= left]) for left, b, _, to, _ in files.shipped if to == WAREHOUSE], .9)
    waits = np.median([files.stock[t - 1, WAREHOUSE] for t in there]) / a_week                  # what is still there comes first
    return trip + waits + np.median(files.made[made]) / a_week + 1 + in_stores


def one(job):
    seed, k = job
    rng = np.random.default_rng([seed, k])
    it, luck = item(rng), int(rng.integers(1 << 31))
    files, truth = play(it, luck)
    clock, keeps, fits, path, there = how_long(files)
    age = follow(files, clock, keeps)[0]
    known = ~np.isnan(age) & ~np.isnan(truth["age"])
    known[:52] = False                                      # nobody knows how old the first stock was
    stores = known.copy()
    stores[:, :2] = False
    out = dict(true=it.keeps, really=it.clock, clock=clock, keeps=keeps, fits=fits, path=path, age=np.abs(age - truth["age"])[stores].mean(), old=truth["age"][stores].mean(), plans={NONE: truth})
    if clock == MADE:
        for limit, long in (ARRIVED, there), (MADE, keeps):
            out["plans"][limit] = play(it, luck, limit, long, max(round(last_one(files, limit) - long), 0))[1]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[11, 12, 13])
    parser.add_argument("--processes", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.processes) as pool:
        found = list(pool.map(one, [(s, k) for s in args.seeds for k in range(ITEMS)]))
    told = [r for r in found if r["keeps"]]
    print(f"{len(found)} items in {len(args.seeds)} companies. For {len(told)} of them enough went out of date to say something about it")
    for clock in MADE, ARRIVED:
        some = [r for r in told if r["really"] == clock]
        print(f"  the clock starts {'on the day it is made' if clock == MADE else 'in the store':22} found for {sum(r['clock'] == clock for r in some)} of {len(some)}")
    off = np.array([abs(r["keeps"] - r["true"]) for r in told])
    print(f"  how long it keeps: exactly right for {(off == 0).sum()}, a week off for {(off == 1).sum()}, further off for {(off > 1).sum()}")
    print(f"  how old the stock in the stores is: {np.mean([r['age'] for r in found]):.1f} weeks off, where it is {np.mean([r['old'] for r in found]):.0f} weeks old on average. The oldest are {np.mean([r['path'] for r in found]):.0f} weeks old when they arrive")
    told = [r for r in told if r["clock"] == MADE]
    print(f"What it is good for, for the {len(told)} items whose clock starts on the day they are made")
    for limit, says in (NONE, "no limit, as in the files"), (ARRIVED, "counted from the day it arrived"), (MADE, "counted from the day it was made"):
        plans = [r["plans"][limit] for r in told]
        add_up = lambda what: sum(p[what] for p in plans)
        print(f"  {says:36} thrown away {add_up('gone') / add_up('made'):6.1%}   customers got {add_up('sold') / add_up('wanted'):6.1%}   times it was made {add_up('runs') / len(plans):5.1f}")


if __name__ == "__main__":
    main()
