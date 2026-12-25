"""Scores: how far off a forecast was, and which method did best.

A mark is (miss, lean, typical, totals ...): the share missed, the share too high or too low overall, the share missed for the typical thing, and in the totals of its groups.
"""
import numpy as np

from .dates import MONTH

CLEARLY = .98                                   # a method must score at least 2% better than a simpler one
PROVEN = .997                                   # for something that is already known to matter, any real gain will do
MUCH = .9                                       # and at least 10% better than the one that already has the job
ABOUT = 1.03                                    # an average of two ways is seldom far off, so it gets the job unless it did this much worse
MOST = .01                                      # the largest share of the marks for one thing, or five times the average if there are few


def score(marks):
    """How far off, plus how far it leans the same way time after time. Misses that cancel out only count once. Lower is better.

    If there are other marks, each of them counts just as much: a tenth better on one is worth a tenth on any other.
    """
    miss, lean, *others = np.transpose(marks)
    parts = [miss.mean() + abs(lean.mean()), *(m.mean() for m in others)]
    return float(np.exp(np.mean(np.log(np.maximum(parts, 1e-9)))))


def better(new, old, by=CLEARLY):
    return score(new) < by * score(old)


def mostly(new, old):
    """Better on at least half of the days? One day on which the other went badly wrong says little."""
    return np.mean([a[0] <= b[0] for a, b in zip(new, old)]) >= .5


def pick(marks, locked=None):
    """The simplest method, unless a later one clearly does better. `marks` has a list of marks for each, one for each earlier day.

    A method that already has the job keeps it, unless the new one does much better, and on at least three out of four days.
    """
    best = next(iter(marks), None)
    for method, m in marks.items():
        if better(m, marks[best]):
            best = method
    if locked in marks and best != locked:
        wins = np.mean([new[0] < old[0] for new, old in zip(marks[best], marks[locked])])
        if wins < .75 or score(marks[best]) > MUCH * score(marks[locked]):
            return locked
    return best


def fair(marks):
    """Only the methods that could be tried on every one of the days."""
    most = max(map(len, marks.values()), default=0)
    return {method: m for method, m in marks.items() if m and len(m) == most}


def promise(marks):
    """How far off the chosen method will be. Each earlier day in turn is kept apart: choose on the other days, and mark on that one."""
    marks = fair(marks)
    days = range(len(next(iter(marks.values()))))
    picks = [pick({method: m[:d] + m[d + 1:] for method, m in marks.items()}) if len(days) > 1 else next(iter(marks)) for d in days]
    return float(np.mean([marks[method][d][0] for d, method in enumerate(picks)]))


def mark(forecast, real, level, step, views=(), each_step=False):
    """How far off a forecast was. Both are tables of dates x things, with nothing where there is nothing to hold it against.

    Each thing is marked over blocks of four weeks if it is an amount, and step by step over four weeks if it is a level.
    The totals are marked step by step, for each group in the `views`. A few giants may not decide for everyone, so no thing counts for more than `MOST`.
    With `each_step` it only counts how far off every single number is, as in most competitions.
    """
    size, blocked = max(round(MONTH / step), 1), not level and step < MONTH
    if level and not each_step:
        forecast, real = forecast[:size], real[:size]
    f, r = forecast.to_numpy(float), real.to_numpy(float)
    if each_step:
        off = np.nansum(np.abs(f - r)) / max(np.nansum(np.abs(r[~np.isnan(f)])), 1e-9)
        return off, 0., off, off, off
    big = np.nansum(np.abs(r), axis=0)
    fair_ = np.minimum(max(MOST, 5 / max(len(big), 1)) * big.sum() / np.maximum(big, 1e-9), 1)
    f, r = f * fair_, r * fair_
    all_, wrong = max(np.nansum(np.abs(r)), 1e-9), np.nan_to_num(f - r)
    totals = [np.mean([np.abs(wrong @ np.eye(v.max() + 1)[v]).sum() for v in views]) / all_ if len(views) else np.nan, np.nan]
    if blocked:
        block = np.arange(len(f)) // size
        by_step, f, r = (f, r), in_blocks(f, block), in_blocks(r, block)
        totals[1] = np.nansum(np.abs(spread_as(by_step[0], f, r, block) - by_step[1])) / all_
    off, both = f - r, np.nansum(np.abs(f), axis=0) + np.nansum(np.abs(r), axis=0)
    typical = (np.nansum(np.abs(off), axis=0)[both > 0] / both[both > 0]).mean() if (both > 0).any() else 0.      # between 0 and 1, so that tiny things cannot run away with it
    return np.nansum(np.abs(off)) / all_, np.nansum(off) / all_, 2 * typical, *totals


def in_blocks(x, block):
    out = np.zeros((block.max(initial=0) + 1, x.shape[1]))
    np.add.at(out, block, np.nan_to_num(x))
    return out


def spread_as(forecast, promised, came, block):
    """The forecast, with the total of each block put right. What is still wrong then is only on which day or in which week it comes."""
    even, promised = 1 / np.bincount(block)[block, None], promised[block]
    return np.where(promised > 0, forecast / np.where(promised > 0, promised, 1), even) * came[block]
