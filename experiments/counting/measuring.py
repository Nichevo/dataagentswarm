"""The Measurer. Turns pieces into m3, kilos and containers.

It needs a list with the size of each item: a volume, or a length, a width and a height. What such a list does not say, it works out:

    in which unit       by the weight. Goods weigh roughly between 50 and 2,000 kilos per m3, so millimetres are not taken for centimetres
    a piece or a carton by the containers of the past, as a container cannot hold more than it has room for
    a size that is missing, or that has a zero too many     by the weight as well, or else by the family
    how full a container gets, and if the room or the weight is the limit     by the containers of the past

Everything that was worked out and not read is noted, so that a person can see what a number hangs on. The words, the units and
the containers below are the only things that it knows beforehand, and all of them can be changed.
"""
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

LENGTHS = dict(mm=.001, cm=.01, dm=.1, m=1., inch=.0254, ft=.3048)
VOLUMES = dict(m3=1., cbm=1., l=.001, litre=.001, liter=.001, cm3=1e-6)
WEIGHTS = dict(kg=1., kilo=1., kilos=1., g=.001, gram=.001, lb=.4536, lbs=.4536, t=1000.)
SIDES = dict(length="l", long="l", l="l", depth="l", width="w", wide="w", w="w", height="h", high="h", h="h")
WEIGHT = {"weight", "gross", *WEIGHTS} - {"t", "g"}
PACK = {"carton", "case", "pack", "box", "ctn", "inner"}
TEU = {"teu", "teus", "containers", "container"}
ROOM, LOAD = 33., 28230.                                        # m3 and kilos in one TEU, a container of 20 feet: see README.md
FULL = .8                                                       # of that room is really filled, as long as there is nothing better to go by
USUAL = 300.                                                    # kilos per m3
OFF = 4                                                         # times lighter or heavier than the rest of its family is a mistake in the list


def words(heading):
    return [w for w in re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", heading).lower()) if w]


@dataclass
class Sizes:
    volume: pd.Series                                           # m3 of one piece, by item
    weight: pd.Series                                           # kilos of one piece, or nothing
    guessed: pd.Series                                          # "", "missing" or "a mistake": which ones were not simply read
    how: list = field(default_factory=list)                     # what was worked out, in words
    asks: list = field(default_factory=list)                    # what only a person can say


@dataclass
class Boxes:
    limit: str                                                  # "room" or "weight"
    each: float                                                 # m3 or kilos in one TEU
    spread: tuple = ()                                          # in 8 out of 10 stretches of eight weeks it was between these two
    learned: bool = False


def find(table):
    """Which columns of a list say how large or heavy something is, and how many go in a carton? By their headings."""
    found = {}
    for c in table.columns("fixed"):
        w = words(c)
        if any(x in WEIGHT for x in w):
            found["weight"] = c
        elif any(x in VOLUMES or x in ("volume", "cube") for x in w) and not any(x in ("l",) for x in w):
            found["volume"] = c
        elif side := next((SIDES[x] for x in w if x in SIDES), None):
            found[side] = c
        elif any(x in PACK for x in w):
            found["pack"] = c
    return found


def sizes(table, sent=None, teu=None):
    """The size of one piece of every item. `sent` is what was put in containers, pieces by week and item, and `teu` how many containers that took."""
    found, how, asks = find(table), [], []
    item = next(c for c in table.columns("thing") if table.rows[c].is_unique)
    rows = table.rows.set_index(item)
    if not ({"l", "w", "h"} <= set(found) or "volume" in found):
        return None
    number = lambda key: pd.to_numeric(rows[found[key]], errors="coerce").where(lambda x: x > 0)
    said = lambda key, units: next((u for u in reversed(words(found[key])) if u in units), None)
    weight = number("weight") * WEIGHTS[said("weight", WEIGHTS) or "kg"] if "weight" in found else None
    if "volume" in found:
        volume, unit, units = number("volume"), said("volume", VOLUMES), VOLUMES
    else:
        volume, unit, units = number("l") * number("w") * number("h"), said("l", LENGTHS), {u: x ** 3 for u, x in LENGTHS.items()}
    if unit is None:
        if weight is None:
            asks.append(f"In which unit are the sizes in {table.name}?")
            unit = min(units, key=lambda u: abs(np.log(volume.median() * units[u] / .02)))                  # until then, about the size of a carton
        else:
            unit = min(units, key=lambda u: abs(np.log((weight / (volume * units[u])).median() / USUAL)))
            how.append(f"the sizes are in {unit}, by the weight")
    volume = volume * units[unit]

    # a size that cannot be right, or is not there
    guessed = pd.Series("", rows.index)
    if weight is not None:
        family = next((c for c in table.columns("thing") if c != item), None)
        dense = weight / volume
        usual = dense.groupby(rows[family]).transform("median").fillna(dense.median()) if family else pd.Series(dense.median(), rows.index)
        off = (dense / usual > OFF) | (dense / usual < 1 / OFF)
        volume = volume.mask(off | volume.isna(), weight / usual)
        guessed[off], guessed[dense.isna()] = "a mistake", "missing"
    guessed[volume.isna()] = "missing"
    volume = volume.fillna(volume.median())
    if (guessed != "").any():
        how.append(f"{(guessed == 'missing').sum()} sizes were missing and {(guessed == 'a mistake').sum()} could not be right. Those were worked out from the {'weight' if weight is not None else 'other items'}")

    # one piece, or a carton?
    pack = number("pack").fillna(1) if "pack" in found else pd.Series(1., rows.index)
    if pack.max() > 1:
        carton = True
        if sent is not None and teu is not None and teu.sum() > 0:
            room = lambda v: (sent.sum() * v.reindex(sent.columns).fillna(v.median())).sum() / teu.sum()
            a_carton, a_piece = room(volume / pack), room(volume)
            load = lambda v: (sent.sum() * v.reindex(sent.columns).fillna(v.median())).sum() / teu.sum() / LOAD if weight is not None else 0
            full = {True: max(a_carton / ROOM, load(weight / pack) if weight is not None else 0), False: max(a_piece / ROOM, load(weight) if weight is not None else 0)}
            carton = min(full, key=lambda k: abs(np.log(full[k] / FULL)) + (10 if full[k] > 1.05 else 0))    # nothing fits in a container that is more than full
            how.append(f"the sizes are those of a {'carton' if carton else 'single piece'}, by what went into the containers")
        else:
            asks.append(f"Are the sizes in {table.name} those of one piece, or of a whole {found['pack']}?")
        if carton:
            volume, weight = volume / pack, weight / pack if weight is not None else None
    return Sizes(volume, weight, guessed, how, asks)


def boxes(size, sent, teu, block=8):
    """How much goes in a container, by the last two years. What limits it is the one that stays the same from month to month: the m3 or the kilos."""
    if sent is None or teu is None or len(teu) < 3 * block:
        return Boxes("room", ROOM * FULL)
    at = np.arange(len(teu))[::-1][-104:] // block if len(teu) > 104 else np.arange(len(teu))[::-1] // block
    sent, teu = sent[-len(at):], teu[-len(at):]
    ways = {}
    for limit, each in (("room", size.volume), ("weight", size.weight)):
        if each is None:
            continue
        a = (sent * each.reindex(sent.columns).fillna(each.median())).sum(axis=1).groupby(at).sum() / teu.groupby(at).sum()
        if limit == "room" or a.mean() > LOAD / 2:              # five tons do not fill a container by their weight
            ways[limit] = a
    steady = min(ways, key=lambda k: ways[k].std() / ways[k].mean())
    x = ways[steady]
    recent = x[x.index < 7].mean()                              # the last year
    return Boxes(steady, float(recent), (float(x.quantile(.1)), float(x.quantile(.9))), True)


def containers(size, box, pieces):
    """How many TEU these pieces take."""
    each = size.volume if box.limit == "room" else size.weight
    return float((pieces * each.reindex(pieces.index).fillna(each.median())).sum() / box.each)


def cubic(size, pieces):
    """The m3 of these pieces, and which share of that is not simply read from the list."""
    v = pieces * size.volume.reindex(pieces.index).fillna(size.volume.median())
    return float(v.sum()), float(v[size.guessed.reindex(pieces.index).fillna("missing") != ""].sum() / max(v.sum(), 1e-9))
