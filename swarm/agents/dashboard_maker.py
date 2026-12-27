"""Dashboard maker: packs every number, week by week and thing by thing, so that the page can add up any part of it that a person picks.

Reads   numbers, chosen, slices, connections, and the forecasts of the methods that got the job
Writes  boards: which file holds which number. The files themselves are in the folder `board`, one for each number
Cares   about the same total, whichever way it is cut

It says nothing about what stands out, because that is the work of the Storyteller. What is in the files is explained at `pack`.
"""
import json

import numpy as np
import pandas as pd

from ..tools.dates import DAY, in_weeks
from ..tools.folder import at_once
from ..tools.packed import squeeze
from ..tools.words import named

BACK = 60                                       # weeks of history, so that the last weeks can be put next to the same ones a year ago
STEPS = 40                                      # the same for months and longer steps
THINGS = 20000                                  # for one number. The smaller ones are put together, so that all sums stay right
OTHERS, FEW = "(the smaller ones)", 200         # those keep the names that few enough things share
EMPTY, SOON = .02, 28                           # a level has run out below this share of its average, and how many days ahead that is worth a warning


def work(run):
    out, failed = [], []
    links = run.read("connections")
    links = links[links.kind.isin(["goes into", "in and out"])].sort_values("size", kind="stable")                    # what goes out comes first, such as the sales next to the stock
    near = lambda other: next((x for x in run.read("numbers").number if x.split(" by ")[0] == other.split(" by ")[0]), other)          # deliveries have several dates, and only one of them has a forecast
    for k, number in enumerate(run.read("numbers").number, 1):
        try:
            board = pack(run, run.number(number), [near(x) for x in (*links.other[links.number == number], *links.number[links.other == number])])
        except Exception as error:              # one number that goes wrong is no reason to show none of them
            failed.append(error)
            continue
        file = run.folder / "board" / f"{k:03d}.json"
        file.parent.mkdir(exist_ok=True)
        with at_once(file) as part:
            part.write_text(json.dumps(board), encoding="utf-8")
        out.append((number, f"board/{file.name}"))
    run.write("boards", out)
    if failed:
        raise failed[0]


def pack(run, n, near):
    """One number: `real` and `ahead` are the dates, `ways` the names that a person can pick, `codes` which of those names each thing has (ways x things), and `values` the numbers (things x dates)."""
    level, step = run.is_level(n), run.step(n)
    whole = run.history(n)
    ahead = run.forecast(str(n))
    if ahead is not None:                                       # with what is new, and is only in the forecast because a person asked for it
        whole = whole.reindex(columns=whole.columns.append(ahead.columns.difference(whole.columns, sort=False)), fill_value=0.)
    ahead = whole[:0] if ahead is None else ahead.reindex(columns=whole.columns).fillna(0)
    out = runs_out(run, whole, ahead) if level and n.things else {}
    real, ahead = (in_weeks(x, run.today, "last" if level else "sum") if step < 7 else x for x in (whole, ahead))
    real = real.tail(BACK if step <= 7 else STEPS)
    if not len(real):
        raise ValueError("there is not one complete week")
    ways = names(run, n, whole.columns)
    values = np.concatenate([exact(real), rounded(ahead)]).T
    ways, values, out = largest(ways, values, len(real), out)
    texts = [np.unique(x.astype(str), return_inverse=True) for *_, x in ways]
    return dict(number=str(n), name=named(str(n)), level=bool(level), step=float(step), today=f"{run.today:%Y-%m-%d}", real=[f"{d:%Y-%m-%d}" for d in real.index], ahead=[f"{d:%Y-%m-%d}" for d in ahead.index],
                ways=[dict(key=key, name=column.replace("_", " "), column=column, file=file, own=file == n.table, names=list(text)) for (key, column, file, _), (text, _) in zip(ways, texts)],
                codes=squeeze(np.array([code for _, code in texts], np.int32)), values=squeeze(values.astype(np.float32)), things=len(values),
                **missed(run, n, ways), out=out, near=[x for x in dict.fromkeys(near) if x != str(n)])


def names(run, n, things):
    """Every name that belongs to a thing: what it is called in the file itself, and what the lists say about it, such as its family. The key is the same for columns of different files that mean the same."""
    out = [(run.family(n.table, c), c, n.table, things.get_level_values(k).to_numpy(object)) for k, c in enumerate(n.things)]
    for (c, fact), facts in run.context(n.table).items() if n.things else ():
        if c not in n.things:
            continue
        file = next(t.name for t in map(run.table, run.names()) if t.shape == "facts" and fact in t.columns("thing") and any(run.family(t.name, x) == run.family(n.table, c) for x in t.columns("thing") if x != fact))
        key = run.family(file, fact)
        if key not in [k for k, *_ in out]:
            out.append((key, fact, file, np.array([facts.get(x) for x in things.get_level_values(n.things.index(c))], object)))
            out[-1][-1][pd.isna(out[-1][-1])] = "(not in the list)"
    return out


def largest(ways, values, many, out):
    """Only the largest things by themselves, and those that run out. The others are put together, but apart for each store or family, so that those still add up."""
    if len(values) <= THINGS:
        return ways, values, out
    alone = np.zeros(len(values), bool)
    alone[np.argsort(-np.abs(values[:, :many]).sum(axis=1), kind="stable")[:THINGS]] = alone[list(out)] = True
    lost = max(ways, key=lambda way: len(set(way[-1][~alone])))[0]         # there is a different one for each thing, such as its own code
    texts = [np.where(alone | (key != lost and len(set(x[~alone])) <= FEW), x.astype(str), OTHERS) for key, *_, x in ways]
    groups = [pd.Series(x[~alone]) for x in texts]
    added = pd.DataFrame(values[~alone]).groupby(groups).sum()
    place = np.cumsum(alone) - 1
    return [(*way[:-1], np.r_[x[alone], added.index.get_level_values(k).to_numpy()].astype(object)) for k, (way, x) in enumerate(zip(ways, texts))], np.concatenate([values[alone], added.to_numpy()]), {int(place[k]): d for k, d in out.items()}


def runs_out(run, y, ahead):
    """Which things should be empty soon and are not yet, and when: {place: date}."""
    if not len(ahead) or y.min().min() < 0:
        return {}
    line, soon = EMPTY * y.mean(), ahead[ahead.index <= run.today + SOON * DAY]
    empty = (soon <= line).to_numpy() & (y.iloc[-1] > line).to_numpy()
    return {int(k): f"{soon.index[empty[:, k].argmax()]:%Y-%m-%d}" for k in np.flatnonzero(empty.any(axis=0))} if len(soon) else {}


def missed(run, n, ways):
    """How far off the forecast usually is, and how far its range reaches below and above it, for everything together, for each name, and for each thing by itself."""
    s = run.read("slices")
    s, out, single = s[(s.number == str(n)) & s.miss.notna()], dict(miss={}, reach={}), "|".join(n.things)
    for by, rows in s.groupby("by"):
        key = "" if by == "" else next((key for key, column, *_ in ways if column == by), "*" if by == single else None)
        if key is not None:
            out["miss"][key] = {str(g): round(float(m), 3) for g, m in zip(rows.group, rows.miss)}
            out["reach"][key] = {str(g): [round(float(x), 3) for x in off] for g, *off in zip(rows.group, rows.below, rows.above)}
    return out


def exact(x):
    """Whole numbers stay as they are, and others keep 6 digits."""
    x = x.to_numpy(float)
    return x if (x == np.round(x)).all() else digits(x, 6)


def rounded(x):
    return digits(x.to_numpy(float), 4)


def digits(x, many):
    size = 10. ** (many - 1 - np.floor(np.log10(np.where(x == 0, 1, np.abs(x)))))
    return np.round(x * size) / size
