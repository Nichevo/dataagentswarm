"""Draws the map of a network from its files: who makes what, who supplies whom, how, how long that takes, and how much everybody keeps.

It is not told what any file or column is. It finds out in two steps:

    names       a file with two columns that share their values says what goes from where to where, or what goes into what
    balance     for each item in each place, what came in minus what went out has to be what the stock went up by. Every way of reading
                the files is tried, and only the right one adds up: which file is stock, sales and production, which column is from and
                which is to, and which number is pieces

After that the map is only counting.
"""
import sys
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "air-and-sea"))
from trips import Trips                                 # noqa: E402

LATELY = 26                                             # weeks. A split between two sources is counted over these
WINDOWS = (4, 8, 13, 26)                                # weeks of demand that somebody could look back at to decide how much to order
ADDS_UP = .05                                           # how far off the balance may be, as a share of what went through


@dataclass
class Map:
    today: pd.Timestamp
    items: np.ndarray                                   # codes
    places: np.ndarray
    about: pd.DataFrame                                 # what the files say about each place, such as its country
    recipe: np.ndarray                                  # items x items: how much of the second goes into one of the first
    sells: np.ndarray                                   # items x places x weeks
    stock: np.ndarray                                   # the same, at the end of each week
    made: np.ndarray                                    # the same
    asked: np.ndarray                                   # the same: what customers, other places and production took
    shipments: pd.DataFrame                             # item, from, to (numbers), by, ordered, left, arrived, pieces, freight
    links: pd.DataFrame                                 # item, from, to, share (of what that place gets of that item), by (the usual way)
    ways: pd.DataFrame                                  # from, to, by, share, days (middle), low, high, freight (for one piece, on average), many
    off: float                                          # how far off the balance is
    make: np.ndarray                                    # items x places: what making one costs, if a file says so
    price: np.ndarray                                   # items x places: what buying one there costs
    keeps: np.ndarray = None                            # items x places: in stock and on order, in weeks of demand
    window: int = 8

    def role(self, p):
        if self.made[:, p].any():
            return "plant"
        if self.sells[:, p].any():
            return "store"
        return "warehouse" if (self.links["to"] == p).any() else "supplier"


def kinds_of(t):
    """The columns with dates, with numbers and with names."""
    dates = [c for c in t if pd.api.types.is_datetime64_any_dtype(t[c])]
    numbers = [c for c in t if pd.api.types.is_numeric_dtype(t[c]) and not (t[c].is_unique and pd.api.types.is_integer_dtype(t[c]) and len(t) > 100)]
    return dates, numbers, [c for c in t if c not in dates and not pd.api.types.is_numeric_dtype(t[c])]


def read(files):
    """Finds out what each file is, and returns the map."""
    seen = {k: kinds_of(t) for k, t in files.items()}
    values = lambda k, c: set(files[k][c].dropna().unique())
    pairs = {k: [(a, b) for a, b in permutations(names, 2) if len(values(k, a) & values(k, b)) > 1] for k, (_, _, names) in seen.items()}
    move = max((k for k in files if pairs[k] and len(seen[k][0]) > 1), key=lambda k: len(files[k]))
    goes_into = next(k for k in files if pairs[k] and not seen[k][0])
    in_recipes = set.union(*(values(goes_into, c) for c in seen[goes_into][2]))
    t = files[move]
    item = max((c for c in seen[move][2] if c not in pairs[move][0]), key=lambda c: len(values(move, c) & in_recipes))
    by = next((c for c in seen[move][2] if c not in (*pairs[move][0], item)), None)
    begin = min(seen[move][0], key=lambda c: t[c].isna().sum() * 1e6 + (t[c] - t[seen[move][0][0]]).dt.days.mean())
    end = max(seen[move][0], key=lambda c: (t[c] - t[begin]).dt.days.mean())
    middle = [c for c in seen[move][0] if c not in (begin, end)]
    places = sorted(set.union(*(values(move, c) for c in pairs[move][0])))
    series = [k for k, (dates, numbers, names) in seen.items() if len(dates) == 1 and len(names) == 2 and numbers]
    items = sorted(values(move, item) | in_recipes | set.union(*(values(k, c) for k in series for c in seen[k][2])) - set(places))
    i_of, p_of = pd.Series(range(len(items)), items), pd.Series(range(len(places)), places)
    weeks = pd.DatetimeIndex(sorted(set.union(*(set(files[k][seen[k][0][0]]) for k in series))))
    today = weeks[-1] + (weeks[-1] - weeks[-2])

    def cube(k):
        f, (dates, numbers, names) = files[k], seen[k]
        at = next(c for c in names if values(k, c) <= set(places))
        out = np.zeros((len(items), len(places), len(weeks)))
        np.add.at(out, (i_of[f[next(c for c in names if c != at)]].to_numpy(), p_of[f[at]].to_numpy(), weeks.get_indexer(f[dates[0]])), f[numbers[0]].to_numpy(float))
        return out
    cubes, f = {k: cube(k) for k in series}, files[goes_into]

    def recipes(a, b):
        out = np.zeros((len(items), len(items)))
        out[i_of[f[a]], i_of[f[b]]] = f[seen[goes_into][1][0]]
        return out

    # Only one way of reading all of it adds up
    best = None
    moved = lambda c, end_, n: np.histogram2d(i_of[t[item]][end_], p_of[t[c]][end_], bins=(range(len(items) + 1), range(len(places) + 1)), weights=t[n].to_numpy(float)[end_])[0]
    came, went = (t[end] >= weeks[0]).to_numpy() & (t[end] < weeks[-1]).to_numpy(), (t[begin] >= weeks[1]).to_numpy()
    for (a, b), n in product(pairs[move], seen[move][1]):
        flow = moved(b, came, n) - moved(a, went, n)
        for stock, sold, made in permutations(series, 3):
            rise = cubes[stock][:, :, -1] - cubes[stock][:, :, 0]
            there = cubes[stock].any(axis=2)
            for x, y in pairs[goes_into]:
                r = recipes(x, y)
                out = flow - cubes[sold][:, :, 1:].sum(axis=2) + cubes[made][:, :, :-1].sum(axis=2) - r.T @ cubes[made][:, :, 1:].sum(axis=2)
                through = np.abs(moved(b, came, n)) + cubes[made].sum(axis=2)
                off = np.abs(out - rise)[there].sum() / max(through[there].sum(), 1e-9) + 1e-3 * (~there & (through > 0)).sum()
                if best is None or off < best[0]:
                    best = off, a, b, n, stock, sold, made, r
    off, a, b, n, stock, sold, made, recipe = best
    rest = [c for c in seen[move][1] if c != n]
    s = pd.DataFrame({"item": i_of[t[item]].to_numpy(), "from": p_of[t[a]].to_numpy(), "to": p_of[t[b]].to_numpy(), "by": t[by].astype(str) if by else "", "ordered": t[begin], "left": t[middle[0]] if middle else pd.NaT,
                      "arrived": t[end], "pieces": t[n].astype(float), "freight": t[rest[0]].astype(float) if rest else np.nan})
    leaves = np.zeros((len(items), len(places), len(weeks)))
    at = weeks.searchsorted(s.ordered, "right") - 1
    np.add.at(leaves, (s["item"][at >= 0], s["from"][at >= 0], at[at >= 0]), s.pieces[at >= 0])
    asked = cubes[sold] + leaves + np.einsum("ij,ipw->jpw", recipe, cubes[made])
    # Lists without dates: what a place is, and what something costs there. They can have places and items that nothing ever moved to or from
    about, cost = pd.DataFrame(index=places), {}
    pairs_made, bought_at = cubes[made].any(axis=2), np.zeros((len(items), len(places)), bool)
    bought_at[s["item"], s["from"]] = True
    for k, (dates, numbers, names) in seen.items():
        at = next((c for c in names if len(values(k, c) & set(places)) > .5 * len(values(k, c))), None)
        if dates or at is None:
            continue
        rows = files[k][files[k][at].isin(places)]
        if rows[at].is_unique:
            about = about.join(rows.set_index(at))
        elif numbers and len(names) == 2:
            x = np.full((len(items), len(places)), np.nan)
            thing = next(c for c in names if c != at)
            rows = rows[rows[thing].isin(items)]
            x[i_of[rows[thing]], p_of[rows[at]]] = rows[numbers[0]]
            cost["make" if pairs_made[~np.isnan(x)].mean() > .5 else "price"] = x
    nothing = np.full((len(items), len(places)), np.nan)
    m = Map(today, np.array(items), np.array(places), about, recipe, cubes[sold], cubes[stock], cubes[made], asked, s, None, None, off, cost.get("make", nothing), cost.get("price", nothing))
    m.links, m.ways = links(m), ways(m)
    m.keeps, m.window = habits(m, weeks)
    return m


def links(m):
    """Who gets what from whom, and how it is split."""
    s = m.shipments
    new = s[s.ordered >= m.today - pd.Timedelta(weeks=LATELY)]
    old = s[~pd.MultiIndex.from_frame(s[["item", "to"]]).isin(pd.MultiIndex.from_frame(new[["item", "to"]]))]
    x = pd.concat([new, old]).groupby(["item", "from", "to"], as_index=False).agg(pieces=("pieces", "sum"))
    x["share"] = x.pieces / x.groupby(["item", "to"]).pieces.transform("sum")
    most = s.groupby(["item", "from", "to", "by"]).pieces.sum().reset_index().sort_values("pieces").drop_duplicates(["item", "from", "to"], keep="last")
    return x[x.share > .02].merge(most[["item", "from", "to", "by"]]).reset_index(drop=True)


def ways(m):
    """Each way that was ever used on each leg, how long it takes and what it costs."""
    s = m.shipments.assign(days=(m.shipments.arrived - m.shipments.ordered).dt.days)
    g = s.groupby(["from", "to", "by"])
    out = g.agg(pieces=("pieces", "sum"), many=("pieces", "size"), days=("days", "median")).reset_index()
    out[["low", "high"]] = g.days.quantile([.1, .9]).unstack().to_numpy()
    out["share"] = out.pieces / out.groupby(["from", "to"]).pieces.transform("sum")
    out["freight"] = (g.freight.sum() / g.pieces.sum()).to_numpy()
    return out.drop(columns="pieces")


def habits(m, weeks):
    """How much does everybody have, in stock and on order together, right after ordering? In weeks of what was asked for lately, with the window that makes this the most steady. Weeks in which nothing was ordered say nothing: there was more than enough."""
    s, n = m.shipments, len(weeks)
    first = weeks.searchsorted(s.ordered, "right") - 1
    last = np.where(s.arrived.isna(), n, weeks.searchsorted(s.arrived.fillna(weeks[-1]), "right"))      # the stock at the end of a week holds what came in the week before
    way = np.zeros((*m.stock.shape[:2], n + 1))
    np.add.at(way, (s["item"], s["to"], np.maximum(first, 0)), s.pieces)
    np.add.at(way, (s["item"], s["to"], np.maximum(last, 0)), -s.pieces)
    ordered = m.made > 0
    ordered[s["item"], s["to"], np.maximum(first, 0)] = True
    position = m.stock + way.cumsum(axis=2)[:, :, :n] + m.made
    best = np.inf
    for k in WINDOWS:
        total = np.concatenate([np.zeros((*m.asked.shape[:2], 1)), m.asked.cumsum(axis=2)], axis=2)
        rate = (total[:, :, k:] - total[:, :, :-k]) / k                                                  # up to and with the week itself
        ratio = np.where((rate > 0) & ordered[:, :, k - 1:], position[:, :, k - 1:] / np.maximum(rate, 1e-9), np.nan)[:, :, -78:]
        on = np.isfinite(ratio).sum(axis=2) > 3
        middle = np.full(on.shape, np.nan)
        middle[on] = np.nanmedian(ratio[on], axis=1)
        loose = np.nanmedian(np.abs(ratio[on] / middle[on][:, None] - 1))
        if loose < best:
            best, keeps, window = loose, middle, k
    return np.nan_to_num(keeps), window


def arrivals(m, many, seed=0):
    """When what is on its way arrives: (shipments, weeks from now in each future)."""
    recent = m.shipments[m.shipments.ordered >= m.today - pd.Timedelta(weeks=60)]
    trips = Trips(recent[["from", "to", "by", "ordered", "left", "arrived"]].astype({"from": str, "to": str}), m.today, by=["from", "to", "by"])
    rows, days, _ = trips.arrivals(many, seed)
    return recent.iloc[rows], np.floor(days / 7).astype(int) + 1
