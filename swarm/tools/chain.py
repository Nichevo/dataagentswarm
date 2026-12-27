"""Somebody else's plan, and the rules that it was made with. It can be made again with another forecast, or with other times on the way.

Rules that were learned are never quite those of the system. So nothing is built on what they say, only on how much it changes when the input does:
what is asked for on each level is what their plan says, plus that change. See `Patch`.

    Places      the plan with items and places, often called DRP: what goes to every store and warehouse
    Parts       the plan with parts only, often called MRP: what is made, and what is bought for it
    Chain       the two of them together, or only one
"""
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from .balance import Balance
from .plans import Sheet, averaged, earlier, later, longer, place_of, within

FURTHER = 26                                    # steps after the end of the plan: a material can take months, so what is bought last is for sales after it


class Patch(dict):
    """How far what the rules make of the plan is from what the plan itself says, for each level. The first time, that is learned. After that, it is added."""

    def __call__(self, level, found, real):
        """`found` is what the rules ask for: rows x steps, also after the end of the plan. `real` is what the plan says."""
        if level not in self:
            self[level] = real - found[:, :real.shape[1]]
        out = found.copy()
        out[:, :real.shape[1]] += self[level]
        return np.maximum(out, 0)


@dataclass
class Plan:
    file: str
    sheet: Sheet
    balance: Balance
    arrive: str                                 # the column with what comes in because of this plan
    start: str                                  # the column with when it is sent, ordered or begun
    takes: np.ndarray                           # steps from start to arrival, for each row

    def demand(self):
        return np.max([self.sheet.x[c] for c in self.balance.goes_out], axis=0)

    @property
    def due(self):
        """What is on its way already."""
        return sum((self.sheet.x[c] for c in self.balance.comes_in if c != self.arrive), np.zeros((len(self.sheet.rows), len(self.sheet.dates))))

    def arrivals(self):
        x = self.sheet.x
        return later(x[self.start], self.takes) if self.balance.late else x[self.arrive]

    def until(self):
        """How many steps of what is started can be worked out for each row. The last ones hang on steps after the plan ends."""
        last = len(self.sheet.dates) - self.takes
        for rows, rule, _ in self.rules.values() if isinstance(self.rules, dict) else self.rules:
            last[rows] -= looks_ahead(rule)
        return np.maximum(last, 0)

    @property
    def stock(self):
        """What there was before the plan began."""
        return self.sheet.x[self.balance.left][:, 0] - self.due[:, 0] - self.arrivals()[:, 0] + self.demand()[:, 0]


@dataclass
class Places(Plan):
    fixed: int                                  # steps at the start of the plan that can no longer change
    rules: dict                                 # "sells" or "feeds others" -> rows, rule, share of cells that it is right for

    @property
    def place(self):
        """Which column of names is the place."""
        return place_of(self.sheet.rows)

    @property
    def by_place(self):
        """The place of each row, as a number."""
        return pd.factorize(self.sheet.rows.iloc[:, self.place])[0]

    @property
    def item(self):
        return self.sheet.rows.iloc[:, 1 - self.place].to_numpy()

    @property
    def expected(self):
        """The column with the forecast. If orders in hand count as well, it is the smoother of the two."""
        rows = self.rules["sells"][0]
        return min(self.balance.goes_out, key=lambda c: np.abs(np.diff(self.sheet.x[c][rows], axis=1)).sum() / max(self.sheet.x[c][rows].sum(), 1e-9))

    def closed(self, rows):
        """How many steps can no longer change for these rows? A warehouse can have other rules than the stores."""
        plan, rule = (x[rows, :self.fixed] for x in (self.sheet.x[self.start], earlier(self.arrivals(), self.takes)))
        there = (plan > 0) | (rule > 0)
        return self.fixed if there.any() and (np.abs(plan - rule) > .1 + 1e-6)[there].mean() > .1 else 0

    def again(self, demand, patch, more=0):
        """The same sums with any demand for the places that sell, and `more` steps on the way for each row. What is sent, for each row and step."""
        shown, demand, takes = len(self.sheet.dates), demand.copy(), self.takes + more
        due, stock, item, sent = longer(self.due, demand.shape[1], 0), self.stock, self.item, np.zeros(demand.shape)
        for kind, (rows, rule, _) in self.rules.items():
            if kind == "feeds others":
                demand[rows] = patch("feeds others", pd.DataFrame(sent).groupby(item).sum().reindex(item[rows]).to_numpy(), self.demand()[rows])
            rule = replace(averaged(rule, shown), first=rule.first + (takes - self.takes)[rows])
            sent[rows] = earlier(rule.run(demand[rows], stock[rows], due[rows])[0], takes[rows])
            closed = self.closed(rows)
            sent[rows, :closed] = self.sheet.x[self.start][rows, :closed]
        return sent


@dataclass
class Parts(Plan):
    more: np.ndarray                            # how much is started for each one that is wanted, because some of it fails
    fixed: np.ndarray                           # steps at the start of the plan that can no longer change
    recipe: np.ndarray                          # what it goes into x part
    asked: np.ndarray                           # for each part the row of the other plan that asks for it, or -1
    levels: list                                # rows of parts, those that others wait for first
    rules: list = field(default_factory=list)   # (rows, rule, share of cells that it is right for), one for each level and kind
    limits: list = field(default_factory=list)  # (rows, those that are moved first come first; most in a step)
    told: list = field(default_factory=list)    # where the plan does not agree with the list of recipes
    links: str = ""                             # the file with that list

    @property
    def names(self):
        return self.sheet.rows.iloc[:, 0].to_numpy()

    @property
    def bought(self):
        """What nothing goes into."""
        return ~self.recipe.any(axis=1) if self.recipe.any() else np.zeros(len(self.names), bool)

    def again(self, needed, patch, more=0):
        """The same sums, one level after the other. `needed` is what somebody outside this plan asks for. What is made and bought, for each row and step."""
        shown, takes, recipe = len(self.sheet.dates), self.takes + more, self.recipe
        needed, due, stock, start = needed.copy(), longer(self.due, needed.shape[1], 0), self.stock, np.zeros(needed.shape)
        for k, (rows, rule, _) in enumerate(self.rules):
            fed = rows[recipe[:, rows].any(axis=0)]
            needed[fed] = patch(k, np.round(recipe[:, fed].T @ start, 1), self.demand()[fed])
            rule = replace(averaged(rule, shown), first=rule.first + (takes - self.takes)[rows])
            arrive = rule.run(needed[rows], stock[rows], due[rows])[0]
            if limit := next((most for who, most in self.limits if set(who) == set(rows)), None):
                arrive = within(arrive, rule.size, [(np.arange(len(rows)), limit)], rule.first)
            start[rows] = np.round(earlier(arrive, takes[rows]) * self.more[rows][:, None], 1)
            for p in rows[self.fixed[rows] > 0]:
                start[p, :self.fixed[p]] = self.sheet.x[self.start][p, :self.fixed[p]]
        return start


@dataclass
class Chain:
    places: Places = None
    parts: Parts = None

    def __post_init__(self):
        self.patch = Patch()
        self.usual = self.play()                # what the rules make of the plan as it is

    @property
    def plans(self):
        return {name: plan for name, plan in (("places", self.places), ("parts", self.parts)) if plan}

    def play(self, factor=None, slower=None):
        """What the rules send, make and buy, as {"places": rows x steps, "parts": rows x steps}, if customers want `factor` times what the plan expects. There is one factor for each
        row that sells, or without a plan for places, for each part. `slower` is how many steps more things take, for each row of a plan."""
        out, p, m, slower = {}, self.places, self.parts, slower or {}
        if p:
            demand, rows = longer(p.demand(), len(p.sheet.dates) + FURTHER), p.rules["sells"][0]
            demand[rows] *= 1 if factor is None else factor[:, None]
            out["places"] = p.again(demand, self.patch, slower.get("places", 0))
        if m:
            needed, asked = longer(m.demand(), len(m.sheet.dates) + FURTHER), m.asked >= 0
            if asked.any():
                at = p.sheet.dates.get_indexer(m.sheet.dates)
                sent = out["places"][m.asked[asked]]
                needed[asked] = self.patch("asked", longer(sent[:, max(at[0], 0):], needed.shape[1]), m.demand()[asked])
            elif factor is not None:
                needed *= np.where(m.recipe.any(axis=0), 1, factor)[:, None]
            out["parts"] = m.again(needed, self.patch, slower.get("parts", 0))
        return {name: x[:, :len(self.plans[name].sheet.dates)] for name, x in out.items()}

    def same(self, name):
        """Where the rules write again exactly what is sent, made or bought in one of the plans, and which steps count: those that can be known and are not zero."""
        plan, usual = self.plans[name], self.usual[name]
        real = plan.sheet.x[plan.start]
        return np.abs(usual - real) <= .5, ((usual > 0) | (real > 0)) & (np.arange(real.shape[1]) < plan.until()[:, None])

    def right(self):
        """The share that the rules write again, for each of the two plans."""
        return {name: float(same[use].mean()) if use.any() else 1. for name in self.plans for same, use in [self.same(name)]}

    def alike(self, name):
        """The rows of a plan, as one list for each rule."""
        rules = self.plans[name].rules
        return [rows for rows, *_ in (rules.values() if isinstance(rules, dict) else rules)]


def looks_ahead(rule):
    """How many steps after an arrival does a rule look at?"""
    return np.ceil(np.max([np.where(x.unit == "ahead", np.nan_to_num(x.value), 0) for x in rule.line + rule.full], axis=0)).astype(int) + rule.every - 1
