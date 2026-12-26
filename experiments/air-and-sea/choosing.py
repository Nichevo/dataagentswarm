"""What to order today, and which way it should come.

The next weeks are played many times. In each future the open shipments arrive on another day (trips.py), and customers want more or less
than expected, by as much as they did at some moment in the past. Then, for each item:

    the slow way     has to last from the day that this order arrives until the next one does, as that is the first chance to put things right
    the fast way     only for what cannot wait: what will be short after a plane can be there, and before a plane that is ordered next time can

How sure is sure enough follows from money, if the files have it: a piece too many costs its keep or its dearer freight, a piece too few costs
what would have been earned with it. Without prices there is a usual level, and the person is asked.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

USUAL = .97                                             # how sure the slow way has to be, if there are no prices
FLY = .35                                               # how likely it must be that a piece is missed before it flies, if there are no prices
SEEN = 4                                                # weeks between the moments in the past from which the surprises come


@dataclass
class Advice:
    """All with a row for each item. The futures are the last axis."""
    amounts: np.ndarray                                 # items x ways: pieces to order today
    arrives: np.ndarray                                 # items x ways x futures: in how many weeks something can be sold that is ordered today
    stock: np.ndarray                                   # items x weeks x futures: what is left if nothing more is ordered
    missed: np.ndarray                                  # items x weeks x futures: what customers would not get
    sure: np.ndarray                                    # items x ways: how sure was sure enough
    too_late: np.ndarray                                # items: the share of the futures in which an order by the slow way comes after the stock is gone


def surprises(sold, forecast, weeks, many, rng):
    """What customers wanted against what was expected, at moments in the past: items x weeks x futures. `forecast(t, weeks)` is the forecast that was made at the start of week t."""
    last = sold.shape[1]
    moments = np.arange(last - 8, max(last - 104, 12), -SEEN)
    past = []
    for t in moments:
        n = min(weeks, last - t)
        said, real = forecast(t, n), sold[:, t:t + n]
        level = real.sum(axis=1) / np.maximum(said.sum(axis=1), 1e-9)
        past.append(np.concatenate([real / np.maximum(said, 1e-9), np.repeat(level[:, None], weeks - n, axis=1)], axis=1))
    return np.stack(past, axis=2)[:, :, rng.integers(0, len(moments), many)]


def weeks_until(days):
    """Something that arrives during a week can be sold from the next one on. Week 0 is the one that begins now, on a Monday."""
    return np.floor(np.asarray(days) / 7).astype(int) + 1


def advise(trips, item, amount, stock, expected, off, kinds, every=2, freight=None, margin=None, keep=None, case=None, only=None, seed=0):
    """`item` and `amount` name the columns of the shipments, `stock` is a table by item, `expected` is items x weeks, `off` comes from surprises(). `kinds` has, for each way, the rows that an order for each
    item would add to the table of shipments. `only` leaves out ways."""
    items, (n, weeks, many) = list(stock.index), off.shape
    number = pd.Series(range(n), items)
    open_, days, new = trips.arrivals(many, seed, pd.concat(kinds, ignore_index=True))
    first = weeks_until(new).reshape(len(kinds), n, many).transpose(1, 0, 2)                                # items x ways x futures
    following = first + every
    typical = np.median(new.reshape(len(kinds), n, many), axis=(1, 2))
    order = [int(w) for w in np.argsort(typical) if only is None or w in only]                               # the fastest first
    who, pieces = number[trips.table[item].iloc[open_]].to_numpy(), trips.table[amount].iloc[open_].to_numpy(float)
    come = np.zeros((n, weeks + 1, many))
    np.add.at(come, (who[:, None], np.minimum(weeks_until(days), weeks), np.arange(many)[None]), pieces[:, None])
    want = expected[:, :, None] * off
    change = come[:, :weeks] - want
    left, missed = go(stock.to_numpy(float), change)
    amounts, sure = np.zeros((n, len(kinds))), np.zeros((n, len(kinds)))
    slow = order[-1]
    for way in order:
        sure[:, way] = enough(way, slow, freight, margin, keep, every, n)
        now, _ = go(stock.to_numpy(float), change)                                                          # with what comes the faster ways
        need = short(now, change, first[:, way], np.minimum(following[:, way], weeks))
        amounts[:, way] = np.maximum([np.quantile(x, min(max(s, 0), 1)) if s > 0 else 0 for x, s in zip(need, sure[:, way])], 0)
        if case is not None:                                                                                # a few pieces short is no reason to fly a whole case
            amounts[:, way] = np.floor(amounts[:, way] / case + (1 - 1e-9 if way == slow else .5)) * case
        at = np.minimum(first[:, way], weeks - 1)
        np.add.at(change, (np.arange(n)[:, None], at, np.arange(many)[None]), amounts[:, way][:, None])
    empty = np.where((missed > 0).any(axis=1), (missed > 0).argmax(axis=1), weeks)
    return Advice(amounts, first, left, missed, sure, (empty < first[:, slow]).mean(axis=1))


def go(stock, change):
    """What is left at the end of each week, and what was missed. Nobody waits for something that is not there."""
    left, missed = np.zeros(change.shape), np.zeros(change.shape)
    have = np.repeat(stock[:, None], change.shape[2], axis=1)
    for w in range(change.shape[1]):
        have = have + change[:, w]
        missed[:, w] = np.maximum(-have, 0)
        have = left[:, w] = np.maximum(have, 0)
    return left, missed


def short(left, change, first, until):
    """How many pieces more are needed from week `first` until just before week `until`, in each future."""
    weeks = np.arange(change.shape[1])[None, :, None]
    total = change.cumsum(axis=1)
    before = np.where(first > 0, np.take_along_axis(total, np.maximum(first - 1, 0)[:, None], axis=1)[:, 0], 0)
    have = np.where(first > 0, np.take_along_axis(left, np.maximum(first - 1, 0)[:, None], axis=1)[:, 0], left[:, 0] - change[:, 0])
    path = have[:, None] + total - before[:, None]
    return np.maximum(-np.where((weeks >= first[:, None]) & (weeks < np.maximum(until, first + 1)[:, None]), path, np.inf).min(axis=1), 0)


def enough(way, slow, freight, margin, keep, every, n):
    """The share of the futures in which it should be enough. One piece more pays off as long as the chance that it is needed, times what it then brings, is more than what it costs if it is not."""
    if freight is None or margin is None:
        return np.full(n, USUAL if way == slow else 1 - FLY)
    brings = margin - freight[:, way]                                                                       # it saves a sale
    costs = (freight[:, way] - freight[:, slow]) + (keep * every if keep is not None else 0)                # it takes the place of a piece that could have come the slow way
    return np.where(brings > 0, brings / np.maximum(brings + costs, 1e-9), 0)
