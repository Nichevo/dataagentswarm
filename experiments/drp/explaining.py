"""Works out what is really happening, by comparing the files with each other.

The rules say how the plan is made. They do not say why a shelf was empty in October. For that the brains compare what was
planned with what happened, what was asked for with what was sent, and what should have been there with what was. Each of
those comparisons is one number divided by another, for each item, place and week:

    forecast      what was expected, for each piece that customers wanted
    cover         the stock, in weeks of sales
    sent          what was sent, for each piece that was asked for
    late          how many weeks longer the trucks took than the plan says
    empty         how often there was nothing on the shelf

For each of them they look for who is different, and from when to when. It may be any group that a file knows of, and any
stretch of weeks. What they find on half of the items must be true for the other half too, or it does not count.
"""
from dataclasses import dataclass
from itertools import combinations
from math import factorial

import numpy as np
import pandas as pd

from comparing import usual_lean
from planning import facts_about, place_of
from replaying import replay

WORTH = .1                                              # a difference of less than 10% is not worth telling
CLEAR = 3.5                                             # and it has to be this many times larger than what chance makes of it


@dataclass
class Different:
    """Someone who is different, always or for some weeks."""
    measure: str
    label: str                                          # the column that says who belongs together
    who: str
    first: int                                          # the first and the last week. The whole past if it is always so
    last: int
    value: float
    rest: float                                         # the same number for all others
    again: float                                        # and for the half of the items that it was not found on
    rows: np.ndarray
    open: bool = True                                   # is it still so?


def labels_of(data, learned):
    """Every way in which the files put things together, with the group of each row."""
    rows = learned.rules["sells"][0]
    _, labels = facts_about(learned.sheet, [t for t in data.tables.values()], rows)
    return labels | {f"each {c}": learned.sheet.rows[c].iloc[rows].astype(str).to_numpy() for c in learned.sheet.rows}


def measures(learned, past):
    """Each comparison as two tables: what is divided, and what it is divided by. Rows are items and places."""
    rows, shape, trips = learned.rules["sells"][0], past.sold.shape, past.trips
    takes = learned.weeks[rows]

    def by_week(x, on=slice(None)):
        out, t = np.zeros(shape), trips.loc[on]
        np.add.at(out, (t["row"], t["left"]), x[on] if not np.isscalar(x) else x)
        return out

    soon = pd.DataFrame(past.wanted[:, ::-1].T).rolling(4, min_periods=1).mean().to_numpy().T[:, ::-1]                # sales of the weeks to come
    longer = (trips["arrived"].fillna(shape[1]) - trips["left"]).to_numpy() - takes[trips["row"]]
    there = trips["arrived"].notna().to_numpy() | (longer > 0)                                  # one that should have been there by now is late, even if nobody knows yet by how much
    return {"forecast": (past.forecast, past.wanted), "cover": (past.stock, soon), "sent": (by_week(trips["sent"].to_numpy(float)), by_week(trips["asked"].to_numpy(float))),
            "late": (by_week(longer, there), by_week(1., there)), "empty": (1. * ((past.stock <= 0) & (past.wanted > 0)), 1. * (past.wanted > 0))}


def halves(item, labels):
    """Two halves of the items, for finding and for checking. Each group is split as evenly as can be."""
    about = pd.DataFrame({"item": item} | {n: g for n, g in labels.items() if pd.Series(g).groupby(item).nunique().max() == 1 and len(np.unique(g)) < len(np.unique(item)) / 2}).drop_duplicates("item")
    return np.isin(item, about.sort_values(list(about)[::-1])["item"].iloc[::2])


def who_and_when(name, top, bottom, labels, item, most=8, shortest=3):
    """Who is different from the rest, and in which weeks? The clearest first. After each one, its difference is taken out before the next is looked for.

    Different means further from the average of all others, and also from what is typical. Without that second one, two normal groups would look
    low next to one that is high.
    """
    top, bottom, find, everyone, out, no = top.astype(float).copy(), bottom.astype(float), halves(item, labels), np.ones(len(item), bool), [], set()
    weeks, overall = top.shape[1], top.sum() / max(bottom.sum(), 1e-9)
    a, b = np.triu_indices(weeks + 1, shortest)
    always = int(np.flatnonzero((a == 0) & (b == weeks))[0])

    def typical(on):
        """The number for the middle half of the rows."""
        t, w = top[on].sum(axis=1), bottom[on].sum(axis=1)
        t, w = t[w > 0], w[w > 0]
        middle = np.argsort(t / w)[len(t) // 4:-(len(t) // 4)]
        return t[middle].sum() / w[middle].sum()

    def over(t, w, first, end, middle):
        """Is it no longer so, or was it not so at first? Then the weeks outside the stretch are closer to what is typical than to the weeks inside."""
        inside = (t[end] - t[first]) / max(w[end] - w[first], 1e-9)
        ends_ = [(t[i] - t[j]) / (w[i] - w[j]) for i, j, n in ((first, 0, first), (weeks, end, weeks - end)) if n >= shortest and w[i] > w[j]]
        return any(abs(x - middle) < .4 * abs(inside - middle) for x in ends_)

    def nearest(here, others, middle):
        """How far it is from the nearest of the two. 0 if it lies between them."""
        a, b = here - others, here - middle
        return np.where(np.sign(a) == np.sign(b), np.minimum(np.abs(a), np.abs(b)), 0)

    def compare(on, mine, stretch):
        """The number for these rows and weeks, for all others, and how many times larger the difference is than chance could make it.

        Chance is small if the items of the group agree with each other, or if no other item is like them.
        """
        t, w = (pd.DataFrame(dict(all=x[on].sum(axis=1), then=x[on][:, stretch].sum(axis=1))) for x in (top, bottom))
        inside, rest = mine[on], t["all"].sum() - t["then"][mine[on]].sum()
        rest /= max(w["all"].sum() - w["then"][inside].sum(), 1e-9)
        each = pd.concat([t["then"], w["then"]], axis=1, keys="tw").groupby([item[on], inside]).sum()
        each = (each["t"] / each["w"].replace(0, np.nan)).dropna()
        own, others = (each[each.index.get_level_values(1) == k] for k in (True, False))
        here = t["then"][inside].sum() / max(w["then"][inside].sum(), 1e-9)
        if len(own) < 3 or np.mean(np.sign(own - rest) == np.sign(here - rest)) <= .5:
            return here, rest, 0
        return here, rest, abs(own.mean() - rest) / max(min(own.std(), others.std() if len(others) > 2 else np.inf) / np.sqrt(len(own)), 1e-9)

    while len(out) < most:
        best = (0,)
        total, below, middle = top[find].sum(), bottom[find].sum(), typical(find)
        for label, group in labels.items():
            for g in np.unique(group[find]):
                mine = find & (group == g)
                if (label, g) in no or len(np.unique(item[mine])) < 3 or mine.sum() > .6 * find.sum():
                    continue
                t, w = (np.concatenate([[0], x[mine].sum(axis=0).cumsum()]) for x in (top, bottom))
                inside, under = t[b] - t[a], w[b] - w[a]
                use = (under > 0) & (under < below)
                apart = np.where(use, nearest(inside / np.maximum(under, 1e-9), (total - inside) / np.maximum(below - under, 1e-9), middle), 0)
                gain = under * (below - under) / below * apart ** 2
                k = int(np.argmax(gain))
                if gain[k] < 1.5 * gain[always] and not over(t, w, a[k], b[k], middle):         # always is simpler than sometimes
                    k = always
                if gain[k] > best[0]:
                    best = gain[k], label, g, a[k], b[k]
        if len(best) == 1:
            break
        _, label, g, first, end = best
        mine, stretch = labels[label] == g, (np.arange(weeks) >= first) & (np.arange(weeks) < end)
        for finer, group in labels.items():                             # if only a part of the group is different, it is about that part
            parts = [h for h in np.unique(group[mine]) if mine[group == h].all() and (group == h).sum() < mine.sum() and len(np.unique(item[group == h])) >= 3 and (finer, h) not in no]
            far = [compare(everyone, group == h, stretch)[0] - middle for h in parts]
            if far and min(np.abs(far)) < .3 * max(np.abs(far)):
                label, g = finer, parts[int(np.argmax(np.abs(far)))]
                mine = group == g
                break
        (here, rest, _), (again, others, clear), (value, usual, _) = (compare(on, mine, stretch) for on in (find, ~find, everyone))
        middle = typical(everyone)
        apart = float(nearest(value, usual, middle))
        worth = WORTH * (1 if name == "late" else max(usual, overall))
        if np.sign(again - others) != np.sign(here - rest) or abs(again - others) < max(worth, .25 * abs(here - rest)) or clear < CLEAR or apart < worth:
            no.add((label, g))
            continue
        out.append(Different(name, label, g, int(first), int(end - 1), float(value), float(middle or usual), float(again), np.flatnonzero(mine), bool(end >= weeks - 1 or not bottom[mine][:, end:].any())))
        cells = np.ix_(mine, stretch)
        top[cells] = top[cells] * middle / value if value > 0 and end - first == weeks else middle * bottom[cells]
    return out


def came_in(data, past):
    """What came in at the place that sends everything. It may not be in any file, but it follows from its stock and from what left.

    Returns what came in and what left, for each item and week, or None. It is only true if it is never less than nothing.
    """
    item = past.things.iloc[:, [n for n in range(past.things.shape[1]) if past.things.iloc[:, n].nunique() == past.things.nunique().max()][0]]
    for t in data.tables.values():
        if t.shape != "series" or t.name == past.names["stock"].table or len(t.columns("thing")) != 1:
            continue
        thing, when = t.columns("thing")[0], t.columns("when")[0]
        for level in t.columns("level", "amount"):
            stock = t.rows.pivot_table(index=thing, columns=when, values=level).reindex(columns=past.dates)
            stock.index = stock.index.astype(str)
            if len(set(stock.index) & set(item)) < .8 * item.nunique():
                continue
            left = past.trips.groupby([item.to_numpy()[past.trips["row"]], "left"])["sent"].sum().unstack().reindex(index=stock.index, columns=range(len(past.dates))).fillna(0).to_numpy()
            came = np.diff(stock.to_numpy(float), axis=1) + left[:, 1:]
            if np.mean(came < -.5) < .001:
                return stock.index.to_numpy(), np.c_[np.zeros(len(came)), came], np.c_[np.zeros(len(came)), left[:, 1:]]
    return None


def nothing_came(found, supply, past, learned):
    """The weeks in which nothing came in at the warehouse for those who were not sent enough. First and last week, or None."""
    who, came, left = supply
    item = past.things.iloc[:, 1 - place_of(learned.sheet.rows)].to_numpy()
    mine = np.isin(who, item[found.rows])
    empty = came[mine].sum(axis=0) < .1 * left[mine].sum(axis=0).mean()
    end = max((w for w in range(found.last + 1) if empty[w]), default=None)
    if end is None or end < found.first:
        return None
    return end - int(np.argmin(np.r_[empty[:end + 1], False][end::-1] if not empty[:end + 1].all() else np.r_[np.ones(end + 1), 0])) + 1, end


# What goes with what

@dataclass
class Reason:
    """Something that explains a part of the differences."""
    name: str
    per: float                                          # what 10% more of it does to the number, for something that can be counted
    share: float                                        # how much of all differences are explained, with this one and those before it
    groups: dict = None                                 # for names: how much higher or lower each one is


def reasons(y, facts, item, most=5, worth=.03):
    """What explains why a number is higher for one row than for another? One reason at a time, always the one that helps most.

    `facts` has a value or a name for each row. How much a reason helps is measured on items that it was not learned from. A number is a
    simpler reason than a name with many groups, so that comes first if it does about as well.
    """
    y = np.log(np.maximum(y, 1e-3))
    fold = pd.factorize(item)[0] % 4
    columns = {}
    for name, x in facts.items():
        if x.dtype.kind in "OUS":
            names = np.unique(x)
            if 1 < len(names) <= 20:
                columns[name] = (x[:, None] == names[1:]).astype(float)
        elif np.isfinite(x).all() and np.ptp(x) > 0:
            columns[name] = np.log(x)[:, None] if (x > 0).all() else x[:, None]

    def fit(names):
        a = np.concatenate([np.ones((len(y), 1)), *[columns[n] for n in names]], axis=1)
        off = np.zeros(len(y))
        for k in range(4):
            learn = fold != k
            beta = np.linalg.lstsq(a[learn].T @ a[learn] + 1e-6 * np.eye(a.shape[1]), a[learn].T @ y[learn], rcond=None)[0]
            off[~learn] = y[~learn] - a[~learn] @ beta
        whole = np.linalg.lstsq(a, y, rcond=None)[0]
        return 1 - (off ** 2).sum() / ((y - y.mean()) ** 2).sum(), whole

    chosen, share, out = [], 0, []
    while len(chosen) < most:
        trials = {n: fit([*chosen, n]) for n in columns if n not in chosen}
        if not trials:
            break
        top = max(t[0] for t in trials.values())
        if top < share + worth:
            break
        name = min((n for n in trials if trials[n][0] > max(top - worth, share + worth / 2)), key=lambda n: (columns[n].shape[1], -trials[n][0]))
        share, beta = trials[name]
        chosen.append(name)
        out.append(share)
    _, beta = fit(chosen)
    found, at = [], 1
    for name, share in zip(chosen, out):
        wide = columns[name].shape[1]
        b, x = beta[at:at + wide], facts[name]
        at += wide
        if x.dtype.kind in "OUS":
            effect = np.r_[0, b]
            level = dict(zip(np.unique(x), np.exp(effect - np.average(effect, weights=[np.mean(x == n) for n in np.unique(x)]))))
            found.append(Reason(name, None, share, level))
        else:
            found.append(Reason(name, float(1.1 ** b[0] if (x > 0).all() else np.exp(b[0])) - 1, share))
    return found


# How long does it last?

@dataclass
class Memory:
    """How long the stock of a place remembers that sales were not as expected."""
    place: str
    weeks: int                                          # after so many weeks at least half of it is gone
    left: np.ndarray                                    # what is left of 1 piece too many, 0, 1, 2, ... weeks later


def remembers(learned, past, most=12):
    """What does the stock do after sales were lower than the forecast?

    It is higher by the same amount at once. The next plan sends less, and that is felt when the truck comes. So this shows how long
    the supply really takes, from the forecast, the sales and the stock alone. No list of shipments is needed.
    """
    size = np.maximum(past.wanted.mean(axis=1, keepdims=True), 1e-9)
    lean = past.forecast.sum(axis=1, keepdims=True) / past.wanted.sum(axis=1, keepdims=True)
    surprise, stock = (past.forecast / np.maximum(lean, 1e-9) - past.wanted) / size, past.stock / size
    stock = stock - stock.mean(axis=1, keepdims=True)
    stock = stock - stock.mean(axis=0)
    most = min(most, past.sold.shape[1] // 3)
    place, out = past.things.iloc[:, place_of(learned.sheet.rows)].to_numpy(), []
    for p in np.unique(place):
        x, y = surprise[place == p], stock[place == p]
        weeks = range(most, x.shape[1])
        a = np.concatenate([np.c_[x[:, t - most:t + 1][:, ::-1], np.ones(len(x))] for t in weeks])
        left = np.linalg.lstsq(a, np.concatenate([y[:, t] for t in weeks]), rcond=None)[0][:-1]
        gone = left < .5 * left[0]
        out.append(Memory(p, int(np.argmax(gone)) if gone.any() else most, left))
    return out


# Why was the shelf empty?

CAUSES = {"short": "the warehouse did not have enough", "late": "trucks came later than the plan says", "lean": "the forecast is always too low or too high for some",
          "error": "the forecast was wrong in other ways", "rest": "more was sold than usual, and the safety stock was not enough for it"}


def why_empty(learned, past, lean):
    """How many empty shelves are there because of each cause?

    The brains play the past again with every combination of the causes taken away. What a cause adds, on average over every order in which
    they can be taken away, is its share. So the shares add up to all empty shelves. `lean` is what the forecast of each row has to be
    multiplied by, and it can be different for each week. Returns a table of rows and weeks for each cause, and the same share of empty shelves for each combination.
    """
    names, played = [c for c in CAUSES if c != "rest"], {}
    for many in range(len(names) + 1):
        for gone in combinations(names, many):
            p = replay(learned, past, short=0. if "short" in gone else 1., late=0. if "late" in gone else 1., error=0. if "error" in gone else 1., forecast=lean if "lean" in gone else 1.)
            played[frozenset(gone)] = ((p.stock <= 0) & (p.wanted > 0)).astype(float)
    n, out = len(names), {}
    for c in names:
        others = [s for s in played if c not in s]
        out[c] = sum(factorial(len(s)) * factorial(n - len(s) - 1) / factorial(n) * (played[s] - played[s | {c}]) for s in others)
    out["rest"] = played[frozenset(names)]
    return out, {tuple(c for c in names if c in s): float(x.mean()) for s, x in played.items()}
