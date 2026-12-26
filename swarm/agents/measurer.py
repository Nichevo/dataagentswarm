"""Measurer: turns pieces into m3, kilos and containers.

Reads   the lists with sizes, connections, and the history and forecasts of every number
Writes  sizes, measures, and questions about units that nothing can settle
Cares   about the right unit, and about what really fits

It needs a list with the size of each item: a volume, or a length, a width and a height. What such a list does not say, it works out:

    in which unit             by the weight. Goods weigh roughly between 50 and 2,000 kilos per m3, so millimetres are not taken for centimetres
    a piece or a carton       by the containers of the past, as a container cannot hold more than it has room for
    a size that is missing    by the weight as well, or else by the others. The same for one that cannot be right
    how full a container is   and if the room or the weight is the limit, by the containers of the past

The words, the units and the size of a container below are the only things that it knows beforehand.
"""
import re

import numpy as np
import pandas as pd

from ..tools.cells import to_numbers
from ..tools.dates import DAY

LENGTHS = dict(mm=.001, cm=.01, dm=.1, m=1., inch=.0254, ft=.3048)
VOLUMES = dict(m3=1., cbm=1., l=.001, litre=.001, liter=.001, cm3=1e-6)
WEIGHTS = dict(kg=1., kilo=1., kilos=1., g=.001, gram=.001, lb=.4536, lbs=.4536, t=1000.)
SIDES = dict(length="l", long="l", l="l", depth="l", width="w", wide="w", w="w", height="h", high="h", h="h")
WEIGHT = {"weight", "gross", *WEIGHTS} - {"t", "g"}
PACK = {"carton", "case", "pack", "box", "ctn", "inner"}
TEU = {"teu", "teus", "containers", "container"}
ROOM, LOAD = 33., 28230.                        # m3 and kilos in one TEU, a container of 20 feet
FULL = .8                                       # of that room is really filled, as long as there is nothing better to go by
USUAL = 300.                                    # kilos per m3
OFF = 4                                         # times lighter or heavier than the rest of its family is a mistake in the list
SPAN = 28                                       # days that an amount is added up over


def words(heading):
    return [w for w in re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", heading).lower()) if w]


def work(run):
    lists = [(t, found) for t in map(run.table, run.names()) if t.shape == "facts" and ({"l", "w", "h"} <= set(found := find(t)) or "volume" in found)]
    if not lists:
        return
    t, found = lists[0]
    item = next(c for c in t.columns("thing") if t.rows[c].is_unique)
    of_items = [n for n in run.numbers("amount", "level") if any(run.family(n.table, c) == run.family(t.name, item) for c in n.things)]
    size = Sizes(run, t, found, item, *sent_in_containers(run, of_items))
    run.write("sizes", [(k, size.volume[k], size.weight[k] if size.weight is not None else np.nan, size.guessed[k] or "the list") for k in size.volume.index])
    rows = []
    for n in of_items:
        if n.events and not n.column:
            continue
        k = next(k for k, c in enumerate(n.things) if run.family(n.table, c) == run.family(t.name, item))
        y, ahead = run.history(n), run.forecast(str(n))
        parts = dict(now=span(run, n, y, run.today), year_ago=span(run, n, y, run.today - 364 * DAY), next=ahead_of(run, n, ahead))
        parts = {when: x.groupby(level=k).sum() if x is not None and x.index.nlevels > 1 else x for when, x in parts.items()}
        for what, each, by in ("m3", size.volume, 1), ("kilos", size.weight, 1), ("TEU", size.volume if size.limit == "room" else size.weight, size.in_one):
            if each is None or what == "TEU" and run.is_level(n):
                continue
            total = {when: np.nan if x is None else float((x * each.reindex(x.index).fillna(each.median())).sum() / by) for when, x in parts.items()}
            now = parts["now"] * each.reindex(parts["now"].index).fillna(each.median())
            guessed = float(now[size.guessed.reindex(now.index).fillna("missing") != ""].sum() / max(now.sum(), 1e-9))
            rows.append(dict(number=str(n), what=what, **total, guessed=guessed, note="; ".join(size.how) if what != "TEU" else f"a container holds {size.in_one:,.0f} {'m3' if size.limit == 'room' else 'kilos'}, "
                             + ("by the containers of the past" if size.learned else "a guess, as no file has containers in it")))
    run.write("measures", rows)


def span(run, n, y, day):
    """What there was on a day: the last reading of a level, or an amount over four weeks."""
    y = y[y.index <= day]
    return None if not len(y) or day - y.index[-1] > DAY * max(SPAN, 2 * run.step(n)) else y.iloc[-1] if run.is_level(n) else y[y.index > y.index[-1] - DAY * SPAN].sum()


def ahead_of(run, n, ahead):
    if ahead is None or not len(ahead):
        return None
    ahead = ahead[ahead.index < ahead.index[0] + SPAN * DAY]
    return ahead.iloc[-1] if run.is_level(n) else ahead.sum()


def find(t):
    """Which columns of a list say how large or heavy something is, and how many go in a carton? By their headings."""
    found = {}
    for c in t.columns("fixed"):
        w = words(c)
        if any(x in WEIGHT for x in w):
            found["weight"] = c
        elif any(x in VOLUMES or x in ("volume", "cube") for x in w) and "l" not in w:
            found["volume"] = c
        elif side := next((SIDES[x] for x in w if x in SIDES), None):
            found[side] = c
        elif any(x in PACK for x in w):
            found["pack"] = c
    return found


def sent_in_containers(run, numbers):
    """How many containers there were in each step, and what most likely went into them: the number that goes up and down with them most. None if no file has containers."""
    teu = next((n for n in run.numbers("amount") if not n.events and not n.things and set(words(n.column)) & TEU), None)
    if teu is None:
        return None, None
    y, best = run.history(teu).iloc[:, 0], (.5, None)
    for n in {m for n in numbers for m in run.flows(n)}:
        if not (n.events and not n.column) and not run.is_level(n):
            x = run.wide(n, y.index).fillna(0)
            alike = np.corrcoef(x.sum(axis=1).rolling(4).sum().dropna(), y.rolling(4).sum().dropna())[0, 1] if len(y) >= 24 else 0
            if alike > best[0]:
                best = alike, x
    x = best[1]
    if x is None:
        return None, None
    return x.T.groupby(level=-1).sum().T if x.columns.nlevels > 1 else x, y


class Sizes:
    """The m3 and kilos of one piece of every item, and how much of that goes in a container."""

    def __init__(self, run, t, found, item, sent, teu):
        rows, self.how = t.rows.set_index(item), []
        number = lambda key: to_numbers(rows[found[key]]).where(lambda x: x > 0)
        said = lambda key, units: next((u for u in reversed(words(found[key])) if u in units), None)
        weight = number("weight") * WEIGHTS[said("weight", WEIGHTS) or "kg"] if "weight" in found else None
        if "volume" in found:
            volume, unit, units = number("volume"), said("volume", VOLUMES), VOLUMES
        else:
            volume, unit, units = number("l") * number("w") * number("h"), said("l", LENGTHS), {u: x ** 3 for u, x in LENGTHS.items()}
        if unit is None:
            question = f"In which unit are the sizes in {t.name}? One of {', '.join(units)}."
            if run.answer(question) in units:
                unit = run.answer(question)
            elif weight is not None:
                unit = min(units, key=lambda u: abs(np.log((weight / (volume * units[u])).median() / USUAL)))
                self.how.append(f"the sizes are in {unit}, by the weight")
            else:
                run.ask("Measurer", t.name, question)
                unit = min(units, key=lambda u: abs(np.log(volume.median() * units[u] / .02)))                  # until then, about the size of a carton
        volume, guessed = volume * units[unit], pd.Series("", rows.index)
        if weight is not None:
            family = next((c for c in t.columns("thing") if c != item), None)
            dense = weight / volume
            usual = dense.groupby(rows[family].astype(object)).transform("median").fillna(dense.median()) if family else pd.Series(dense.median(), rows.index)
            off = (dense / usual > OFF) | (dense / usual < 1 / OFF)
            volume = volume.mask(off | volume.isna(), weight / usual)
            guessed[off], guessed[dense.isna()] = "a mistake in the list", "missing"
        guessed[volume.isna()] = "missing"
        volume = volume.fillna(volume.median())
        if (guessed != "").any():
            self.how.append(f"{(guessed != '').sum()} sizes were missing or could not be right, and were worked out from the {'weight' if weight is not None else 'others'}")
        pack = number("pack").fillna(1) if "pack" in found else pd.Series(1., rows.index)
        if pack.max() > 1 and self.a_carton(run, t, found, volume, weight, pack, sent, teu):
            volume, weight = volume / pack, weight / pack if weight is not None else None
        self.volume, self.weight, self.guessed = volume, weight, guessed
        self.boxes(sent, teu)

    def a_carton(self, run, t, found, volume, weight, pack, sent, teu):
        """Are the sizes those of a whole carton? Nothing fits in a container that is more than full."""
        question = f"Are the sizes in {t.name} those of one piece, or of a whole {found['pack']}? Please answer piece or {found['pack']}."
        if run.answer(question):
            return run.answer(question) != "piece"
        if teu is None or not teu.sum():
            run.ask("Measurer", t.name, question)
            return True
        total = lambda v, most: (sent.sum() * v.reindex(sent.columns).fillna(v.median())).sum() / teu.sum() / most
        full = {k: max(total(volume / by, ROOM), total(weight / by, LOAD) if weight is not None else 0) for k, by in ((True, pack), (False, 1))}
        carton = min(full, key=lambda k: abs(np.log(full[k] / FULL)) + (10 if full[k] > 1.05 else 0))
        self.how.append(f"the sizes are those of a {'carton' if carton else 'single piece'}, by what went into the containers")
        return carton

    def boxes(self, sent, teu, block=8):
        """How much goes in a container, by the last two years. What limits it is the one that stays the same from month to month: the m3 or the kilos."""
        self.limit, self.in_one, self.learned = "room", ROOM * FULL, False
        if teu is None or len(teu) < 3 * block:
            return
        at, ways = np.arange(min(len(teu), 104))[::-1] // block, {}
        sent, teu = sent[-len(at):], teu[-len(at):]
        for limit, each in (("room", self.volume), ("weight", self.weight)):
            if each is not None:
                a = (sent * each.reindex(sent.columns).fillna(each.median())).sum(axis=1).groupby(at).sum() / teu.groupby(at).sum()
                if limit == "room" or a.mean() > LOAD / 2:      # five tons do not fill a container by their weight
                    ways[limit] = a
        self.limit = min(ways, key=lambda k: ways[k].std() / ways[k].mean())
        self.in_one, self.learned = float(ways[self.limit][lambda x: x.index < 7].mean()), True          # the last year
