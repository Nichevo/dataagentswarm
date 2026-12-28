"""Network: who sends what to whom, who makes what, and how much everybody keeps, counted from your files.

The Mapper found out which file and column is what, and wrote that down in the table `reading`. Everything here is only counting:

    m = Map(run)
    m.cells                 every item in every place that it was ever in. Most tables below have a row for each
    m.stock, m.sells, m.made, m.asked       cells x weeks. The last week ends today
    m.links, m.ways         who gets what from whom and how it is split, and how long each way of shipping takes on each leg
"""
import numpy as np
import pandas as pd

from .cells import to_numbers
from .dates import DAY, ends, in_weeks, spread
from .tables import Number

LATELY = 26                                     # weeks. A split between two sources is counted over these
WINDOWS = (4, 8, 13, 26)                        # weeks of demand that somebody could look back at to decide how much to order
BACK = 156                                      # weeks of history
LEVEL = 13                                      # weeks that say how much it is lately
LONGEST = 31                                    # days in a step. Weeks and months can be put together, but nobody can tell weeks from quarters
HERE, PLANT, OUTSIDE = "(here)", "(the plant)", "(outside)"         # for places that have no name in the files
ROLES = ("supplier", "plant", "warehouse", "store")


def weekly(run, n, begin, level=False):
    """A number as things x weeks, of which the last one ends just before the day `begin`, and its things. `level` is for how it is at the end of a week, and otherwise it is added up."""
    if run.step(n) > 7:
        y = run.wide(n)
        y = y[y.index <= run.today]
        out, known = spread(y, run.step(n), begin, np.arange(-BACK, 0), level)
        if len(late := np.flatnonzero(~known & (np.arange(BACK) > known.argmax()))) and not level:             # nothing yet about the last weeks, so they are as the ones before
            out[:, late] = out[:, max(late[0] - LEVEL, 0):late[0]].mean(axis=1, keepdims=True)
        elif len(late):
            out[:, late] = out[:, late[0] - 1:late[0]]
        return out.astype(np.float32), y.columns, int(known.argmax())
    y = run.history(n)
    y = in_weeks(y, run.today, "last" if level else "sum") if run.step(n) < 7 else y
    out = np.zeros((y.shape[1], BACK), np.float32)
    week = np.asarray((y.index - begin).days // 7 + BACK)
    fits = (week >= 0) & (week < BACK)
    np.add.at(out.T, week[fits], y.to_numpy(np.float32)[fits])
    return out, y.columns, int(week[fits].min(initial=BACK))


def index_of(run, number, things, item, place):
    """The item and the place of each thing of a number, for the families that the Mapper chose."""
    column = lambda family: next((k for k, c in enumerate(number.things) if run.family(number.table, c) == family), None)
    values = lambda k: things.get_level_values(k).astype(str).to_numpy(object)
    at = column(place) if place else None
    return pd.MultiIndex.from_arrays([values(column(item)), values(at) if at is not None else np.full(len(things), PLANT if place else HERE, object)], names=["item", "place"])


def on(cells, index, values):
    """Values for some cells, put in the rows of all of them. Those with the same cell are added up."""
    out, at = np.zeros((len(cells), *values.shape[1:]), values.dtype), cells.get_indexer(index)
    add_rows(out, at[at >= 0], values[at >= 0])
    return out


def add(out, row, column, values):
    """Adds each value in its row and column. As np.add.at, which is many times quicker with one number for the place than with two."""
    assert out.flags.c_contiguous                                                          # otherwise it would be added to a copy
    at = np.asarray(row) * out.shape[1] + np.asarray(column)
    np.add.at(out.reshape(-1), at.ravel(), np.broadcast_to(np.asarray(values, out.dtype), at.shape).ravel())


def add_rows(out, rows, values):
    """Adds each row of values in one of the rows."""
    add(out, np.repeat(rows, out.shape[1]), np.tile(np.arange(out.shape[1]), len(rows)), values.ravel())


def names_of(column):
    """A column as plain text, and ? for nothing. Each different name is only looked at once."""
    names = column.astype("category").cat
    return np.append(names.categories.astype(str), "?").astype(object)[names.codes]


def in_order(some):
    """Every item in every place that is in one of these lists, once and in the order of the names."""
    return some[0].append(list(some[1:])).unique().sort_values().set_names(["item", "place"])


def moves_of(run, r, begin):
    """Everything that went from one place to another: item, from, to, by, pieces, freight, and the week and day of each stage."""
    t = run.table(r["moves"][0])
    text = lambda what, otherwise: names_of(t.rows[r[what][1]]) if what in r else np.full(len(t.rows), otherwise, object)
    stages = t.stages()
    s = pd.DataFrame({"item": text("item column", ""), "from": text("from", PLANT if "made apart" in r else OUTSIDE), "to": text("to", HERE), "by": text("by", ""),
                      "pieces": to_numbers(t.rows[r["pieces"][1]]).fillna(0).to_numpy(float),
                      "freight": to_numbers(t.rows[r["freight"][1]]).to_numpy(float) if "freight" in r else np.nan})
    for k, c in enumerate(stages):
        s[f"stage {k}"] = t.rows[c].to_numpy()
    s["ordered"], s["arrived"] = s["stage 0"], s[f"stage {len(stages) - 1}"]
    s["row"] = np.arange(len(s))
    return s[s.ordered.notna().to_numpy() & (s.pieces > 0).to_numpy()].reset_index(drop=True), [f"stage {k}" for k in range(len(stages))]


def complete_from(s, begin, first):
    """The first week in which everything that came in is in the file: a file that begins on some day does not have what was ordered before it."""
    days = (s.arrived - s.ordered).dt.days
    week = int((s.ordered.min() - begin).days + days.quantile(.98)) // 7 + BACK + 2 if days.notna().any() else first
    return max(first, min(week, BACK - 26))


def recipe_of(run, r):
    """What goes into what, and how much of it: into, part, much."""
    if "into" not in r:
        return pd.DataFrame(dict(into=np.array([], object), part=np.array([], object), much=np.array([], float)))
    rows = run.table(r["into"][0]).rows
    out = pd.DataFrame(dict(into=rows[r["into"][1]].astype(object).astype(str), part=rows[r["part"][1]].astype(object).astype(str), much=to_numbers(rows[r["much"][1]]) if r["much"][1] else 1.))
    return out[out.much > 0].groupby(["into", "part"], as_index=False).much.last()


class Map:
    def __init__(self, run):
        r = {x.what: (x.file, x.column) for x in run.read("reading").itertuples()}
        self.run, self.reading, self.begin = run, r, run.today + DAY
        family = lambda what: r[what][1] if what in r else ""
        self.item_family, self.place_family = family("item"), family("place")
        got = {}
        for what in ("stock", "sold", "made", "made apart"):
            if what in r:
                n = self.number(what)
                got[what], things, first = weekly(run, n, self.begin, what == "stock")
                got[what] = got[what], index_of(run, n, things, self.item_family, self.place_family)
                self.first = first if what == "stock" else getattr(self, "first", 0)
        self.shipments, self.stages = moves_of(run, r, self.begin)
        self.first = complete_from(self.shipments, self.begin, self.first)
        recipe = run.read("recipes").astype(dict(into=object, part=object))
        made = [got[k] for k in ("made", "made apart") if k in got]
        makes = pd.MultiIndex.from_tuples([c for x, i in made for c in i[x.any(axis=1)]], names=["item", "place"])
        s = self.shipments
        parts = recipe.merge(makes.to_frame(index=False), left_on="into", right_on="item")
        some = [i[x.any(axis=1)] for x, i in got.values()] + [pd.MultiIndex.from_arrays([s["item"], s[c]]) for c in ("from", "to")] + [pd.MultiIndex.from_arrays([parts.part, parts.place])]
        self.cells = in_order(some)
        put = lambda *what: sum((on(self.cells, got[k][1], got[k][0]) for k in what if k in got), np.zeros((len(self.cells), BACK), np.float32))
        self.stock, self.sells, self.made = put("stock"), put("sold"), put("made", "made apart")
        self.parts = pd.DataFrame(dict(into=self.at(parts["into"], parts.place), part=self.at(parts.part, parts.place), much=parts.much))
        self.shipments = s = s.assign(to_cell=self.at(s["item"], s["to"]), from_cell=self.at(s["item"], s["from"]), left=s[r["leaves"][1]] if "leaves" in r else s.ordered)
        self.lag = int(r["lag"][1]) if "lag" in r else 1
        week = (s.left - self.begin).dt.days // 7 + BACK
        inside = (week >= 0) & s.left.notna()
        leaves = np.zeros_like(self.stock)
        add(leaves, s.from_cell[inside], week[inside].astype(int), s.pieces[inside])
        self.asked = self.sells + leaves
        add_rows(self.asked, self.parts.part.to_numpy(), self.made[self.parts["into"].to_numpy()] * self.parts.much.to_numpy(np.float32)[:, None])
        self.items, self.places = self.cells.get_level_values(0).to_numpy(object), self.cells.get_level_values(1).to_numpy(object)
        self.names = sorted(set(self.places))
        self.place = pd.Index(self.names).get_indexer(self.places)
        self.has_stock = self.stock.any(axis=1)
        self.ways, self.links = self.count_ways(), self.count_links()
        self.keeps, self.window, self.trigger = self.habits()
        self.role = dict(zip(self.names, map(self.role_of, range(len(self.names)))))

    def costs(self, what):
        """What a piece costs in each cell, to make ("cost") or to buy ("price"). Nothing where the files do not say it."""
        out = np.full(len(self.cells), np.nan)
        if what in self.reading:
            rows = self.run.table(self.reading[what][0]).rows
            at = self.at(*(rows[self.reading[f"{what} {c}"][1]].astype(object).astype(str) for c in ("item", "place")))
            out[at[at >= 0]] = rows[self.reading[what][1]].to_numpy(float)[at >= 0]
        return out

    def forecast(self):
        """What the swarm itself expects to be sold: cells x weeks. None if there is no forecast, and on an earlier day, because then there was none yet."""
        n = self.number("sold") if "sold" in self.reading and self.run.whole is None else None
        y = self.run.forecast(str(n)) if n else None
        if y is None or not len(y):
            return None
        step = self.run.step(n)
        if step > 7:
            weeks = int((ends(y.index, step)[-1] - self.run.today).days // 7)
            x = spread(y, step, self.begin, np.arange(weeks))[0] if weeks > 0 else np.zeros((y.shape[1], 0))
        else:
            x = (in_weeks(y, self.run.today, "sum") if step < 7 else y).to_numpy().T
        return on(self.cells, index_of(self.run, n, y.columns, self.item_family, self.place_family), x.astype(np.float32))

    def number(self, what):
        file, column = self.reading[what]
        t = self.run.table(file)
        return Number(file, column, t.columns("when")[0], tuple(t.columns("thing")))

    def at(self, item, place):
        return self.cells.get_indexer(pd.MultiIndex.from_arrays([np.asarray(item, object), np.asarray(place, object)]))

    def role_of(self, p):
        mine = self.place == p
        if self.made[mine].any():
            return "plant"
        if self.sells[mine].any():
            return "store"
        return "warehouse" if mine[self.links["to"]].any() else "supplier"

    def count_links(self):
        """Who gets what from whom, and how it is split: to and source (cells), share, way (a row of `ways`)."""
        s = self.shipments
        new = s[s.ordered >= self.begin - pd.Timedelta(weeks=LATELY)]
        x = pd.concat([new, s[~s.to_cell.isin(new.to_cell)]]).groupby(["to_cell", "from_cell"], as_index=False).pieces.sum()
        x["share"] = x.pieces / x.groupby("to_cell").pieces.transform("sum")
        most = s.groupby(["to_cell", "from_cell", "way"]).pieces.sum().reset_index().sort_values("pieces").drop_duplicates(["to_cell", "from_cell"], keep="last")
        x = x[x.share > .02].merge(most[["to_cell", "from_cell", "way"]])
        return pd.DataFrame(dict(to=x.to_cell, source=x.from_cell, share=x.share / x.groupby("to_cell").share.transform("sum"), way=x.way)).reset_index(drop=True)

    def count_ways(self):
        """Each way that was ever used on each leg, how many days it takes, and what it costs for a piece."""
        s = self.shipments
        s["days"] = (s.arrived - s.ordered).dt.days
        g = s.groupby(["from", "to", "by"])
        out = g.agg(pieces=("pieces", "sum"), many=("pieces", "size"), days=("days", "median")).reset_index()
        out[["low", "high"]] = g.days.quantile([.1, .9]).unstack().to_numpy()
        out["share"] = out.pieces / out.groupby(["from", "to"]).pieces.transform("sum")
        paid = s[s.freight.notna()].groupby(["from", "to", "by"])
        out["freight"] = (paid.freight.sum() / paid.pieces.sum()).reindex(pd.MultiIndex.from_frame(out[["from", "to", "by"]])).to_numpy()
        usual = s.days.median()
        out = out.fillna(dict(days=usual, low=usual, high=usual))                          # nothing has arrived yet on this leg
        s["way"] = pd.MultiIndex.from_frame(out[["from", "to", "by"]]).get_indexer(pd.MultiIndex.from_frame(s[["from", "to", "by"]]))
        return out.drop(columns="pieces")

    def habits(self):
        """How much does everybody have, in stock and on order together, right after ordering? In weeks of what was asked for lately, with the window that makes this the most steady.
        Weeks in which nothing was ordered say nothing: there was more than enough."""
        s = self.shipments
        first = ((s.ordered - self.begin).dt.days // 7 + BACK).to_numpy()
        last = np.where(s.arrived.isna(), BACK, (s.arrived - self.begin).dt.days // 7 + self.lag + BACK).astype(int)
        way = np.zeros((len(self.cells), BACK + 2), np.float32)
        add(way, s.to_cell, np.clip(first, 0, BACK + 1), s.pieces)
        add(way, s.to_cell, np.clip(last, 0, BACK + 1), -s.pieces)
        ordered = self.made > 0
        ordered[s.to_cell[first >= 0], first[first >= 0]] = True
        ordered[:, :min(self.first + 1, BACK)] = False
        position = self.stock + way.cumsum(axis=1)[:, :BACK] + self.made
        best, keeps, window = np.inf, np.zeros(len(self.cells)), 8
        total = np.concatenate([np.zeros((len(self.cells), 1)), self.asked.cumsum(axis=1, dtype=float)], axis=1)
        for k in WINDOWS:
            rate = (total[:, k:] - total[:, :-k]) / k                                      # up to and with the week itself
            ratio = np.where((rate > 0) & ordered[:, k - 1:] & self.has_stock[:, None], position[:, k - 1:] / np.maximum(rate, 1e-9), np.nan)[:, -78:]
            ratio[:, :max(self.first + k - (BACK - 78), 0)] = np.nan
            fine = np.isfinite(ratio).sum(axis=1) > 3
            if not fine.any():
                continue
            middle = np.full(len(fine), np.nan)
            middle[fine] = np.nanmedian(ratio[fine], axis=1)
            loose = np.nanmedian(np.abs(ratio[fine] / np.maximum(middle[fine], 1e-9)[:, None] - 1))
            if loose < best:
                best, keeps, window = loose, middle, k
        keeps = np.nan_to_num(keeps)
        new = self.made.copy()
        add(new, s.to_cell[first >= 0], first[first >= 0], s.pieces[first >= 0])
        return keeps, window, self.triggers(keeps, window, total, position - new, new > 0)

    def triggers(self, keeps, window, total, before, ordered):
        """Some order a little every week, and others wait until there is little left and then order a lot. Below which share of what it keeps does each place order again? 1 is every week.
        It is the line that best tells the weeks with an order from the weeks without."""
        out, span = np.ones(len(self.names)), slice(max(self.first + window, BACK - 78), BACK)
        rate = (total[:, window:] - total[:, :-window])[:, span.start - window + 1:] / window
        level = before[:, span] / np.maximum(keeps[:, None] * rate, 1e-9)
        for p in range(len(self.names)):
            use = (self.place == p) & (keeps > 0)
            x, y = level[use][rate[use] > 0], ordered[use][:, span][rate[use] > 0]
            if y.sum() < 20 or (~y).sum() < 20:
                continue
            tries = np.unique(np.quantile(x, np.linspace(.01, .99, 60)))
            under = lambda some: np.searchsorted(np.sort(some), tries)                      # how many of them are below each line
            told = under(x[y]) / y.sum() + ((~y).sum() - under(x[~y])) / (~y).sum()
            if max(told) > 1.2:                                                            # a coin would say 1
                out[p] = min(tries[int(np.argmax(told))], 1)
        return out
