"""Plays the past again with the rules that were learned, and with any of the settings changed.

What would have happened with more safety stock, a faster truck or a better forecast? The brains go back to an earlier
week, with the stock that was really there and the shipments that were really on their way. Every week they make the plan
again, from the forecast that the company had at that time. They send what the rules say, let it arrive as late as things
really do, and let customers buy what they really bought.

First they play it with nothing changed. If that does not give the stock that was really there, they do not understand
enough yet, and nothing else that they work out this way can be trusted. That check goes with every answer.
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from answering import pattern
from connecting import given_forecast
from planning import Setting, place_of
from reading import stages


@dataclass
class Past:
    """What really happened to the places that sell. Rows are items and places, as in the plan, and columns are weeks or months."""
    things: pd.DataFrame
    dates: pd.DatetimeIndex
    sold: np.ndarray
    stock: np.ndarray
    forecast: np.ndarray                                # made just before each week
    wanted: np.ndarray                                  # what would have been sold if there had always been enough
    shape: np.ndarray                                   # the shape of the year, up to the last week of the plan
    trips: pd.DataFrame                                 # row, week it left, week it arrived, how much was asked for, and how much was sent
    given: np.ndarray                                   # the share of what was asked for that was sent, in each week
    longer: list                                        # for each row, how many weeks longer than the plan says its trips really took
    names: dict                                         # which column is what
    guessed: int = 0                                    # how many of the last weeks did not happen yet. See scenarios.py


def past_of(data, found, learned):
    """Finds what really happened to everything in a plan. None if the files do not say."""
    rows, _, _ = learned.rules["sells"]
    sheet, place = learned.sheet, place_of(learned.sheet.rows)
    things = sheet.rows.iloc[rows].astype(str).reset_index(drop=True)
    for level, (flows, _) in found["balance"].items():
        out = next((n for n, sign in flows if sign < 0 and data.tables[n.table].shape == "series"), None)
        into = next((n for n, sign in flows if sign > 0 and data.tables[n.table].shape == "events"), None)
        columns = [next((c for c in data.tables[level.table].columns("thing") if same(things[mine], data.tables[level.table].rows[c])), None) for mine in things]
        if not out or not into or None in columns:
            continue

        def lined_up(number):
            table = data.wide(replace(number, things=tuple(columns)), dates).T
            return table.reindex(pd.MultiIndex.from_frame(things) if len(columns) > 1 else things.iloc[:, 0])

        dates = data.wide(level).dropna(how="all").index
        sold, stock = lined_up(out).fillna(0).to_numpy(), lined_up(level).ffill(axis=1).fillna(0).to_numpy()
        given = given_forecast(data, out)
        forecast = lined_up(given).ffill(axis=1).fillna(0).to_numpy() if given else pd.DataFrame(sold).T.rolling(8, min_periods=1).mean().shift().bfill().T.to_numpy()
        shape = np.concatenate(pattern(pd.DataFrame(sold.sum(axis=0), dates), sheet.dates))[:, 0]
        usual = pd.DataFrame(np.where(stock > 0, sold / shape[:len(dates)], np.nan)).T.rolling(13, center=True, min_periods=1).mean().T.to_numpy() * shape[:len(dates)]
        wanted = np.where(stock > 0, sold, np.maximum(sold, np.nan_to_num(usual)))              # an empty shelf hides what customers wanted

        t = data.tables[into.table]
        first, last = stages(t)[0], into.when
        names = [next(c for c in t.columns("thing") if same(things[mine], t.rows[c])) for mine in things]
        asked = [c for c in t.columns("fixed") if c != into.column and (t.rows[c] >= t.rows[into.column] - 1e-6).mean() > .99 and .5 < t.rows[into.column].sum() / t.rows[c].sum() <= 1]
        step = lambda when: pd.Series(dates.searchsorted(when, "right") - 1, when.index).where(when >= dates[0])
        row = pd.Series(range(len(things)), pd.MultiIndex.from_frame(things) if len(columns) > 1 else things.iloc[:, 0])
        trips = pd.DataFrame({"row": row.reindex(pd.MultiIndex.from_frame(t.rows[names]) if len(names) > 1 else t.rows[names[0]]).to_numpy(), "left": step(t.rows[first]), "arrived": step(t.rows[last]),
                              "asked": t.rows[asked[0] if asked else into.column], "sent": t.rows[into.column]}).dropna(subset=["row", "left"]).astype({"row": int, "left": int})
        item = things.iloc[:, 1 - place].to_numpy() if things.shape[1] > 1 else np.zeros(len(things))
        by = trips.assign(item=item[trips["row"]]).groupby(["item", "left"])[["asked", "sent"]].sum()
        share = (by["sent"] / by["asked"].replace(0, np.nan)).unstack().reindex(index=item, columns=range(len(dates))).fillna(1).to_numpy()
        took = (trips["arrived"] - trips["left"]).dropna()
        by_place = took.groupby(things.iloc[:, place].to_numpy()[trips.loc[took.index, "row"]]).apply(lambda x: x.to_numpy().astype(int))
        longer = [by_place.get(p, np.array([w])) - w for p, w in zip(things.iloc[:, place], learned.weeks[rows])]
        return Past(things, dates, sold, stock, forecast, wanted, shape, trips, share, longer,
                    dict(stock=level, sold=out, forecast=given, sent=into, asked=asked[0] if asked else None, left=first, arrived=last))


def same(a, b):
    a, b = set(a.astype(str)), set(b.dropna().astype(str))
    return len(a & b) >= .8 * min(len(a), len(b))


@dataclass
class Played:
    """How it went, for each row and each week that counts."""
    stock: np.ndarray
    sold: np.ndarray
    wanted: np.ndarray
    sent: np.ndarray

    def summary(self, rows=slice(None)):
        """Share of what customers wanted that they got, share of the weeks that the shelf was empty, and the stock in weeks of sales."""
        stock, sold, wanted = self.stock[rows], self.sold[rows], self.wanted[rows]
        return dict(served=sold.sum() / max(wanted.sum(), 1e-9), empty=float(np.mean((stock <= 0) & (wanted > 0))), stock=stock.mean() / max(wanted.mean(), 1e-9))


def replay(learned, past, start=None, safety=1., truck=0, size=1., often=1, forecast=1., error=1., late=1., short=1., line=None, seed=0, expect=0, settle=None):
    """Plays the past from week `start`. Every setting is as it was, unless it is changed:

        safety      times the line that the stock may not fall under
        truck       weeks longer that a truck takes, and the plan knows it
        size        times the case, pallet or smallest shipment
        often       times the weeks between trucks
        forecast    times the forecast
        error       times how far the forecast is from what was sold afterwards
        late        times how much longer trucks take than the plan says
        short       times how much less was sent than asked for, when the warehouse did not have enough
        line        another line altogether, in pieces for each row
        expect      weeks more that the plan expects a truck to take, while it takes as long as before
        settle      weeks at the start that do not count. Unless given, as long as it takes before a change reaches the shelf

    All of them can also be different for each row, and the forecast for each week too.
    """
    rows, rule, _ = learned.rules["sells"]
    count, weeks = past.sold.shape
    plan = len(learned.sheet.dates)
    start = max(int(learned.weeks[rows].max()) + 1, weeks // 3) if start is None else start
    takes, wait = learned.weeks[rows] + truck + expect, learned.fixed
    forecast = np.reshape(forecast, (np.size(forecast) if np.ndim(forecast) < 2 else len(forecast), -1))
    scaled = lambda settings: [replace(x, value=x.value * safety) for x in settings]
    line, full = (scaled(rule.line), scaled(rule.full)) if line is None else 2 * ([Setting("pieces", "", line * safety)],)
    rule = replace(rule, line=line, full=full, size=rule.size * size, least=rule.least * size, every=np.maximum(np.round(rule.every * often), 1).astype(int), first=takes + wait)
    higher = learned.demand()[rows].sum(axis=0) / np.maximum(learned.sheet.x[learned.expected][rows].sum(axis=0), 1e-9)                 # what orders in hand add to the forecast

    every, rng = np.arange(count), np.random.default_rng(seed)
    really = np.array([x[rng.integers(0, len(x), weeks)] if x.any() else np.zeros(weeks, int) for x in past.longer])
    booked, coming = np.zeros((count, weeks + 60)), np.zeros((count, weeks + 60))
    before = past.trips[(past.trips["left"] < start + wait) & ~(past.trips["arrived"] < start)]                                         # on its way, or decided
    np.add.at(coming, (before["row"], before["arrived"].fillna(weeks + 59).astype(int)), before["sent"])
    np.add.at(booked, (before["row"], np.maximum(before["left"] + takes[before["row"]], start)), before["sent"])
    believed = past.forecast * forecast
    if np.any(error != 1):
        long, total = int(takes.max()) + 4, np.pad((past.wanted / past.shape[:weeks]).cumsum(axis=1), ((0, 0), (1, 0)))
        until = np.minimum(np.arange(weeks) + long, weeks)
        ahead = (total[:, until] - total[:, :-1]) / (until - np.arange(weeks)) * past.shape[:weeks]                                        # what the level turned out to be
        believed = np.maximum(ahead + (believed - ahead) * error, 0)

    have, overdue, out = past.stock[:, start - 1].astype(float), np.zeros(count), [np.zeros((count, weeks)) for _ in range(3)]
    decided = before[(before["left"] >= start) & (before["left"] < weeks)]
    np.add.at(out[2], (decided["row"], decided["left"]), decided["sent"])
    for t in range(start, weeks):
        demand = believed[:, t:t + 1] * past.shape[t:t + plan] / past.shape[t]
        demand = demand * higher[:demand.shape[1]]
        due = booked[:, t:t + demand.shape[1]].copy()
        due[:, 0] += overdue
        first = int(rule.first.max())
        arrive, _ = rule.run(demand, have, due, now=t - (weeks - past.guessed), only=min(first + 1, demand.shape[1]))
        new = arrive[every, np.minimum(rule.first, demand.shape[1] - 1)]
        leaves = t + wait
        sent = np.floor(new * (1 - (1 - past.given[:, min(leaves, weeks - 1)]) * short) + 1e-6)
        booked[every, leaves + takes] += sent
        coming[every, np.maximum(leaves + takes - expect + np.round(really[:, t] * late).astype(int), t)] += sent
        overdue = overdue + booked[:, t] - coming[:, t]
        have = have + coming[:, t]
        sold = np.minimum(have, past.wanted[:, t])
        have = have - sold
        for table, x, at in zip(out, (have, sold, sent), (t, t, leaves)):
            if at < weeks:
                table[:, at] = x
    settle = start + (int(takes.max() + rule.every.max()) + 1 if settle is None else settle)    # a change takes this long to reach the shelf
    stock, sold, sent = (x[:, settle:] for x in out)
    return Played(stock, sold, past.wanted[:, settle:], sent)


def really(past, played):
    """The same summary of what really happened, over the same weeks."""
    weeks = played.stock.shape[1]
    return Played(past.stock[:, -weeks:], past.sold[:, -weeks:], past.wanted[:, -weeks:], None)


def as_it_was(past, back):
    """The same, as it was known some weeks ago. So the first run already has something to compare itself with."""
    n, t = past.sold.shape[1] - back, past.trips
    trips = t[t["left"] < n].assign(arrived=lambda x: x["arrived"].where(x["arrived"] < n))
    return replace(past, dates=past.dates[:n], trips=trips, **{k: getattr(past, k)[:, :n] for k in ("sold", "stock", "forecast", "wanted", "given")})


# How much safety stock?

def usual_error(learned, past, weeks, every=None, truck=0, expect=0, late=1.):
    """What is missing at the end, from one truck to the arrival of the next: on average, and how much that varies. For each row, from the given weeks only.

    That is how far sales end up above the forecast, and what is sold while a truck is later than the plan expects.
    """
    rows, rule, _ = learned.rules["sells"]
    later = np.array([x.mean() for x in past.longer]) * late
    long = (learned.weeks[rows] + learned.fixed + (rule.every if every is None else every) + truck + np.round(later)).astype(int)
    off = np.full(past.sold.shape, np.nan)
    for n in np.unique(long):
        ahead = past.shape[np.arange(past.sold.shape[1])[:, None] + np.arange(n)].sum(axis=1) / past.shape[:past.sold.shape[1]]
        real = pd.DataFrame(past.wanted[long == n].T).rolling(int(n)).sum().shift(1 - int(n)).to_numpy().T
        off[long == n] = real - past.forecast[long == n] * ahead
    off = off[:, weeks]
    size = np.maximum(past.wanted[:, weeks].mean(axis=1), 1e-9)
    item = past.things.iloc[:, 1 - place_of(learned.sheet.rows)].to_numpy() if past.things.shape[1] > 1 else np.zeros(len(size))
    average, spread = np.nanmean(off, axis=1) / size / long, np.nanstd(off, axis=1) / np.sqrt(size * long)
    lean = lambda x, own: own * x + (1 - own) * pd.Series(x).groupby(item).transform("mean").to_numpy()                 # a short past says little about one shop, so it leans on the others
    own = (np.isfinite(off).sum(axis=1) / long / (np.isfinite(off).sum(axis=1) / long + 4))
    return (lean(average, own) * long + np.maximum(later - expect, 0)) * size, lean(spread, own) * np.sqrt(size * long)


WAYS = ("as it is now", "the same weeks for all", "as far as the forecast is usually wrong")


def lines_for(learned, past, weeks, every=None, **trips):
    """Three ways to set the safety stock, each with one dial for everything."""
    size, (average, spread) = past.wanted[:, weeks].mean(axis=1), usual_error(learned, past, weeks, every, **trips)
    return {WAYS[0]: lambda dial: dict(safety=dial), WAYS[1]: lambda dial: dict(line=dial * size), WAYS[2]: lambda dial: dict(line=np.maximum(average + dial * spread, 0))}


def best_safety(learned, past, goal, dials=None):
    """The least stock that still serves `goal` of what customers want, for each way to set the safety stock.

    The first part of the past is used to set it, and the last part to see if it holds. The weeks that the warehouse could not
    send enough are played as if it could, because no safety stock at the stores can make up for that at a sensible price.
    """
    count = past.sold.shape[1]
    start = max(int(learned.weeks.max()) + 1, count // 3)
    middle = (start + count) // 2
    first = replace(past, sold=past.sold[:, :middle], stock=past.stock[:, :middle], wanted=past.wanted[:, :middle], forecast=past.forecast[:, :middle])
    out = []
    for way, line in lines_for(learned, past, slice(0, middle)).items():
        tried = [(d, replay(learned, first, start=start // 2, short=0, **line(d)).summary()) for d in (np.linspace(0, 3, 13) if way == WAYS[0] else np.linspace(0, 8, 17) if way == WAYS[1] else np.linspace(-1, 5, 19))]
        dial = np.interp(goal, np.maximum.accumulate([s["served"] for _, s in tried]), [d for d, _ in tried])
        held, short = (replay(learned, past, start=middle - int(learned.weeks.max()) - 2, short=s, **line(dial)).summary() for s in (0, 1))
        out.append(dict(way=way, dial=float(dial), **held, short=short["served"]))
    return pd.DataFrame(out)
