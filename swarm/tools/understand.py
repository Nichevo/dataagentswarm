"""Finds the plans that somebody else made among the tables, and works out how the system that wrote them works."""
import numpy as np

from .balance import before, find_balance, find_feeding, find_leaving
from .chain import Chain, Places
from .parts import goes_on, learn_parts
from .plans import later, place_of, sheet
from .rules import learn_rule, recognised


def understand(tables, today):
    """The plan with items and places, and the one with parts only, tied together. None if neither is there."""
    plans = [t for t in tables if t.shape == "series" and t.rows[t.columns("when")[0]].max() > today]           # what is over is no plan
    rest = [t for t in tables if t not in plans]
    places = learn_places(plans, rest)
    parts = learn_parts([*(t for t in plans if not places or t.name != places.file), *rest], places)
    return Chain(places, parts) if places or parts else None


def learn_places(plans, rest):
    for t in plans:
        if len(t.columns("thing")) != 2 or len(t.columns("ahead", "amount", "level")) < 3:
            continue
        s, others = sheet(t), [o for o in (*plans, *rest) if o is not t]
        if not (balance := find_balance(s, before(s, others, t))):
            continue
        if balance.late:
            arrive, start, takes, fixed = balance.late[0], balance.late[0], balance.late[1], 0
            arrives = later(s.x[start], takes)
        else:
            arrives = s.x[arrive := goes_on(s, balance.comes_in)]
            if not (found := find_leaving(s, balance, arrives)):
                continue
            start, takes, fixed = found
        places = Places(t.name, s, balance, arrive, start, takes, fixed, {})
        feeds = s.rows.iloc[:, place_of(s.rows)].isin(find_feeding(s, places.demand(), s.x[start])).to_numpy()
        for kind, rows in (("sells", np.flatnonzero(~feeds)), ("feeds others", np.flatnonzero(feeds))):
            if len(rows):
                rule, share, numbers = learn_rule(s, rows, places.demand(), arrives, s.x[balance.left], others)
                if found := recognised(takes[rows].astype(float), numbers):
                    rule.source["takes"] = found[0]
                places.rules[kind] = rows, rule, share
        return places
