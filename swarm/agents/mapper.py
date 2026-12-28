"""Mapper: draws the map. Who sends what to whom, who makes what out of what, and which number is the stock of it?

Reads   tables, columns, things, and the files with numbers, moves and recipes
Writes  reading: which file and column is what. Nothing if there is no reading that adds up
        places, links, ways, recipes: the map itself, for the page and for whoever wants to look at it
Cares   that everything adds up. What came in, minus what went out, has to be what the stock went up by

No name of a file or a column tells it anything. It tries every way of reading the files, for each item in each place, and only the right one adds up.
"""
from itertools import permutations, product

import numpy as np
import pandas as pd

from ..tools.dates import DAY
from ..tools.sums import recipe as learned
from ..tools.network import BACK, HERE, LONGEST, Map, complete_from, index_of, moves_of, on, recipe_of, weekly

ADDS_UP = .08                                   # how far off it may be, as a share of what came in
SAME = .15                                      # the same for what is made and what is used in files without places, because part of it is still on its way
PART = .01                                      # so much better it has to get for each number more that is used
CLOSE = 40                                      # readings that are looked at week by week
LEAST, MANY = 30, 60                            # rows with a start and an end, and names in a column that says how or by whom something was sent
VARIES = .1                                     # a way of shipping has to explain this much of how long things take


def work(run):
    ways, begin = [], run.today + DAY
    for t in map(run.table, run.names()):
        if t.shape == "events" and len(t.stages()) > 1 and len(t.rows) >= LEAST:
            ways += [(t.name, *way) for way in families(run, t)]
    tried = [found for some in run.share("ways", ways, lambda way: try_all(run, run.table(way[0]), *way[1:], begin)) for found in some]
    if not tried:
        return
    reading, off, weekly_off, _ = min(tried, key=lambda x: x[2] + x[3])
    if off > ADDS_UP:
        return
    reading |= {"off": ("", f"{off:.4f}"), "off in a week": ("", f"{weekly_off:.4f}")} | how_and_whom(run, reading)
    more, recipe = made_apart(run, reading, begin)
    reading |= more | money(run, reading, begin)
    file, column = reading["stock"]
    if run.table(file).kind[column] != "level":                                            # it adds up as a stock, so it is one, whatever the Reader thought
        run.table(file).kind[column] = "level"
        run.describe([run.table(name) for name in run.names()])
    run.write("reading", [(what, file, column) for what, (file, column) in reading.items()])
    run.write("recipes", recipe)
    m = Map(run)
    about = {}                                                                             # what a list says about a place, such as its country
    for file in {reading["stock"][0], reading["moves"][0]}:
        for (column, _), facts in run.context(file).items():
            if "place" in reading and run.family(file, column) == reading["place"][1]:
                about |= {str(k): str(v) for k, v in facts.items() if pd.notna(v)}
    run.write("places", [(p, m.role[p], int((m.place == k).sum()), about.get(p, "")) for k, p in enumerate(m.names)])
    run.write("links", [(m.items[r.to], m.places[r.source], m.places[r.to], r.share, m.ways.by[r.way]) for r in m.links.itertuples()])
    run.write("ways", m.ways[["from", "to", "by", "share", "many", "low", "days", "high", "freight"]])


def families(run, t):
    """What could be the items and what the places: two families of names in this file that numbers through time also have. The one with more names is tried first as the item."""
    there = {run.family(n.table, c) for n in run.numbers("amount", "level") if not n.events for c in n.things}
    many = {}
    for c in t.columns("thing"):
        if (f := run.family(t.name, c)) in there:
            many[f] = max(many.get(f, 0), t.rows[c].nunique())
    order = sorted(many, key=lambda f: -many[f])
    return [*permutations(order, 2), *((f, "") for f in order)]


def try_all(run, t, item, place, begin):
    """Every way of reading the files with this file for what moved, and the ones that add up best: ({what: (file, column)}, how far off over the whole time, how far off from week to week, and what is held against it)."""
    want = {item, place} - {""}
    series = [n for n in run.numbers("amount", "level") if not n.events and run.step(n) <= LONGEST and {run.family(n.table, c) for c in n.things} == want and len(n.things) == len(want)]
    levels, amounts = series, [n for n in series if not run.is_level(n)]                   # the Reader can take a stock for an amount, but it does not add up as one
    column = {f: [c for c in t.columns("thing") if run.family(t.name, c) == f] for f in want}
    pieces = [c for c in t.columns("fixed", "amount") if pd.api.types.is_numeric_dtype(t.rows[c])]
    if not levels or not pieces or len(column[item]) != 1:
        return []
    ends = [dict(to=(t.name, b), **({"from": (t.name, a)} if a else {})) for a, b in [*permutations(column[place], 2), *((None, b) for b in column[place])]] if place else [{}]
    start = {"item": ("", item), "item column": (t.name, column[item][0]), "moves": (t.name, "")} | ({"place": ("", place)} if place else {})
    seen = {(n, level): (*(w := weekly(run, n, begin, level)), index_of(run, n, w[1], item, place)) for n in series for level in {n not in amounts, True}}
    levels, amounts = ([n for n in some if seen[n, n not in amounts][2] < BACK] for some in (levels, amounts))       # not what is only known for today
    return [x for end in ends for x in with_ends(run, start | end, pieces, levels, amounts, seen, [None, *recipes_in(run, item)], begin)]


def with_ends(run, start, pieces, levels, amounts, seen, recipes, begin):
    """The same, if it is known where the things came from and went to. First everything over the whole time, because that is quick, and then the best of those from week to week."""
    moves = {n: moves_of(run, start | dict(pieces=(start["moves"][0], n)), begin) for n in pieces}
    s, stages = next(iter(moves.values()))
    cells = pd.MultiIndex.from_tuples(sorted(set().union(*(i[x.any(axis=1)] for x, *_, i in seen.values()), *(zip(s["item"], s[c]) for c in ("from", "to")))), names=["item", "place"])
    full = {n: on(cells, i, x) for n, (x, _, _, i) in seen.items()}                        # by (number, as a level or not)
    into = {n: by_week(x, "arrived", "to", cells, begin) for n, (x, _) in moves.items()}
    out = {n: {k: by_week(x, k, "from", cells, begin) for k in stages[:-1]} if "from" in start else {"": None} for n, (x, _) in moves.items()}
    uses = [parts(run, r, cells) if r else None for r in recipes]
    tried = []
    for stock in levels:
        first, x = complete_from(s, begin, seen[stock, True][2]), full[stock, True]
        if first > BACK - 8:
            continue
        here, rise = x.any(axis=1), x[:, -1] - x[:, first]
        now = {0: slice(first + 1, BACK), 1: slice(first, BACK - 1)}                       # what can be used in the week after it came
        total = lambda x, lag=0: x[:, now[lag]].sum(axis=1)
        sums = {n: (total(full[n, False]), total(full[n, False], 1)) for n in amounts if n is not stock}
        for n, lag in product(pieces, now):
            came = total(into[n], lag)
            for stage, sold, made in product(out[n], [None, *sums], [None, *sums]):
                if sold is made and (sold is not None or not stage):
                    continue
                base = came - rise - (sums[sold][0] if sold else 0) - (total(out[n][stage]) if stage else 0)
                for later, k in product(now if made else (0,), range(len(recipes) if made else 1)):
                    used = np.bincount(uses[k][1], sums[made][0][uses[k][0]] * uses[k][2], len(cells)) if k else 0
                    plus = sums[made][later] if made else 0
                    through = (came + plus)[here].sum()
                    if through > 0:
                        lost = came[~here].sum() / max(came.sum(), 1e-9)                   # it came to where there is no stock
                        tried.append((np.abs(base + plus - used)[here].sum() / through, .05 * lost + PART * ((sold is not None) + (made is not None) + (k > 0) + bool(stage)), len(tried), stock, n, lag, stage, sold, made, later, k))
    if not tried:
        return []
    good, most = [], min(x[0] + x[1] for x in tried) + PART * 3
    for off, extra, _, stock, n, lag, stage, sold, made, later, k in sorted(x for x in tried if x[0] + x[1] <= most)[:CLOSE]:
        first, x = complete_from(s, begin, seen[stock, True][2]), full[stock, True]
        here, week = x.any(axis=1), lambda x, lag=0: x[here][:, first + 1 - lag:BACK - lag]
        flow = week(into[n], lag) + (week(full[made, False], later) if made else 0)
        d = flow - np.diff(x[here][:, first:], axis=1) - (week(full[sold, False]) if sold else 0) - (week(out[n][stage]) if stage else 0)
        if k:
            used = np.zeros_like(x)
            np.add.at(used, uses[k][1], full[made, False][uses[k][0]] * uses[k][2][:, None].astype(np.float32))
            d = d - week(used)
        name = lambda n: (n.table, n.column)
        good.append((start | dict(pieces=(start["moves"][0], n), stock=name(stock), lag=("", str(lag))) | (dict(leaves=("", stage)) if stage else {}) | (dict(sold=name(sold)) if sold else {}) |
                     (dict(made=name(made)) if made else {}) | (recipes[k] or {}), off, np.abs(d).sum() / flow.sum(), extra))
    return good


def made_apart(run, r, begin):
    """Production in a file without places, if it comes to the same as what was sent from outside. And its recipes, if there is a file that says what was used."""
    if "place" not in r or "made" in r or "from" in r:
        return {}, recipe_of(run, r)
    s, _ = moves_of(run, r, begin)
    first = complete_from(s, begin, 0)
    sent = s[(s.ordered >= begin - pd.Timedelta(weeks=BACK - first))].groupby("item").pieces.sum()
    series = lambda family: [n for n in run.numbers("amount") if not n.events and run.step(n) <= LONGEST and [run.family(n.table, c) for c in n.things] == [family]]
    found = {}
    for n in series(r["item"][1]):
        x, things, _ = weekly(run, n, begin)
        made = pd.Series(x[:, first:].sum(axis=1), things.astype(str))
        off = made.sub(sent, fill_value=0).abs().sum() / max(sent.sum(), 1e-9)
        if off < SAME and off < found.get("off", 1):
            found = dict(off=off, number=n, made=pd.DataFrame(x, things.astype(str)))
    if not found:
        return {}, recipe_of(run, r)
    made, out, best = found["made"], {"made apart": (found["number"].table, found["number"].column)}, SAME
    recipe = recipe_of(run, r)
    for t in map(run.table, run.names()):
        names = [c for c in t.columns("thing") if run.family(t.name, c) not in (r["item"][1], r["place"][1])]
        mine = [c for c in t.columns("thing") if run.family(t.name, c) == r["item"][1]]
        if t.shape not in ("links", "facts") or len(mine) != 1:
            continue
        for part, much in product(names, [*(c for c in t.columns("fixed") if pd.api.types.is_numeric_dtype(t.rows[c])), ""]):
            lines = recipe_of(run, dict(into=(t.name, mine[0]), part=(t.name, part), much=(t.name, much)))
            lines = lines[lines["into"].isin(made.index)]
            for n in series(run.family(t.name, part)):
                x, things, _ = weekly(run, n, begin)
                used, off = pd.DataFrame(x[:, first:], things.astype(str)), 0.
                for one, some in lines.groupby("part") if len(lines) else ():
                    if one in used.index:
                        inputs, real = made.loc[some["into"]].to_numpy()[:, first:].T.astype(float), used.loc[one].to_numpy(float)
                        if not much:                                                       # the file does not say how much, but that shows in what was used
                            lines.loc[some.index, "much"] = learned(inputs, real)
                        off += np.abs(inputs @ lines.much[some.index] - real).sum()
                off = off / max(used.to_numpy().sum(), 1e-9) if set(lines.part) & set(used.index) else np.inf
                if off < best:
                    best, recipe = off, lines[lines.much > 0].copy()
    return out, recipe


def by_week(s, stage, end, cells, begin):
    """Pieces that went to or came from each cell in each week."""
    out, week = np.zeros((len(cells), BACK), np.float32), (s[stage] - begin).dt.days // 7 + BACK
    use = ((week >= 0) & (week < BACK)).to_numpy()
    np.add.at(out, (cells.get_indexer(pd.MultiIndex.from_arrays([s["item"][use], s[end][use]])), week[use].astype(int)), s.pieces[use].astype(np.float32))
    return out


def recipes_in(run, item):
    """Every list that says how much of one item goes into another: {into, part, much}."""
    for t in map(run.table, run.names()):
        both = [c for c in t.columns("thing") if run.family(t.name, c) == item]
        if t.shape in ("links", "facts") and len(both) == 2:
            for (a, b), c in product(permutations(both), t.columns("fixed")):
                if pd.api.types.is_numeric_dtype(t.rows[c]):
                    yield dict(into=(t.name, a), part=(t.name, b), much=(t.name, c))


def money(run, r, begin):
    """Lists that say what something costs in a place: to make it, if most of it is made there, and otherwise to buy it."""
    out, made = {}, set()
    if "made" in r:
        n = next(n for n in run.numbers("amount") if (n.table, n.column) == r["made"])
        x, things, _ = weekly(run, n, begin)
        made = set(index_of(run, n, things, r["item"][1], r.get("place", ("", ""))[1])[x.any(axis=1)])
    for t in map(run.table, run.names()):
        of = lambda what: [c for c in t.columns("thing") if what in r and run.family(t.name, c) == r[what][1]]
        numbers = [c for c in t.columns("fixed") if pd.api.types.is_numeric_dtype(t.rows[c])]
        if t.shape in ("links", "facts") and len(of("item")) == len(of("place")) == len(numbers) == 1:
            item, place = of("item")[0], of("place")[0]
            both = list(zip(t.rows[item].astype(object).astype(str), t.rows[place].astype(object).astype(str)))
            what = "cost" if np.mean([k in made for k in both]) > .5 else "price"
            out[what], out[what + " item"], out[what + " place"] = (t.name, numbers[0]), (t.name, item), (t.name, place)
    return out


def parts(run, r, cells):
    """A recipe for each place: the cell that something is made in, the cell of the part, and how much of it."""
    rows = recipe_of(run, r).merge(cells.to_frame(index=False), left_on="into", right_on="item")
    a, b = (cells.get_indexer(pd.MultiIndex.from_arrays([rows[c], rows.place])) for c in ("into", "part"))
    return a[(a >= 0) & (b >= 0)], b[(a >= 0) & (b >= 0)], rows.much.to_numpy()[(a >= 0) & (b >= 0)]


def how_and_whom(run, r):
    """The other columns of what moved: how it was sent is what tells most about how long it takes. Who sent it is nearly always the same for an item. And what it cost."""
    t = run.table(r["moves"][0])
    taken = {column for _, column in r.values()}
    names = [c for c in t.columns("thing") if c not in taken and 1 < t.rows[c].nunique() <= MANY]
    s = pd.DataFrame({c: t.rows[c].astype(object).astype(str) for c in names} | {"item": t.rows[r["item column"][1]].astype(object).astype(str)})
    s["place"] = t.rows[r["to"][1]].astype(object).astype(str) if "to" in r else HERE
    days = np.log(np.maximum((t.rows[t.stages()[-1]] - t.rows[t.stages()[0]]).dt.days, .5))
    out, told = {}, {}
    for c in names:
        told[c] = 1 - (days - days.groupby(s[c]).transform("mean")).var() / max(days.var(), 1e-9)
    always = {c: s.groupby("item")[c].nunique().mean() < 1.2 for c in names}
    if "from" not in r and (who := [c for c in names if always[c] and s[c].nunique() < s["item"].nunique()]):
        out["from"] = t.name, max(who, key=lambda c: s[c].nunique())
    if how := [c for c in names if told[c] > VARIES and (t.name, c) != out.get("from")]:
        out["by"] = t.name, max(how, key=told.get)
    if rest := [c for c in t.columns("fixed", "amount") if c not in taken and pd.api.types.is_numeric_dtype(t.rows[c])]:
        out["freight"] = t.name, rest[0]
    return out
