"""Adjuster: changes the forecast of one number where a person wants something different, and says what came of it.

Reads   directions, successors, and the forecast by the method that got the job
Writes  directed (the changed forecast, in the folder `tried`), and followed
Cares   that a total is really kept, and that nothing changes that nobody asked for

The order is fixed: first what sells like something else, then what stops, then changes, and totals at the end, because those have to be right whatever else was asked for.
What leans on this number, such as the stock on the sales, begins after this, so it goes along.
"""
import numpy as np
import pandas as pd

from ..tools.dates import ends, share_within
from ..tools.folder import at_once, slug
from ..tools.words import a_list, amount, change, date, kinds, named, place, start, subject

ORDER = ["sells like", "replaces", "stops", "expect a change", "keep a total", "tell me when"]
ROUNDS, CLOSE = 200, .001                       # totals that overlap are gone through again and again, until all of them are this close


class CannotDo(Exception):
    """What a person should know about it."""


def adjust(run, number, slot):
    mine = run.read("directions").query("number == @number and wrong == '' and do in @ORDER")
    if not len(mine):
        return
    now = Forecast(run, number)
    mine = mine.assign(at=mine.do.map(ORDER.index)).sort_values(["at", "line"])
    followed, totals = [], []
    for r in mine.itertuples():
        try:
            if r.do == "keep a total":
                totals.append((r, now.room(r)))
            elif r.do != "tell me when":
                followed.append((r, now.change(r)))
                now.after[r.line] = now.total(now.said, r)
        except CannotDo as why:
            followed.append((r, str(why)))
    now.keep(totals)
    followed += [(r, None) for r, _ in totals]
    file = f"tried/{slug(number)}/directed-{run.today:%Y-%m-%d}.quick"
    if len(mine[mine.do != "tell me when"]):
        with at_once(run.folder / file) as part:
            now.said.astype(float).to_pickle(part)
        run.write("directed", [(number, file)], slot)
    followed += [(r, None) for r in mine[mine.do == "tell me when"].itertuples()]
    run.write("followed", [(r.line, r.do, number, r.by, r.group, *(("", "", "", "", "", wrong) if wrong else now.tell(r))) for r, wrong in followed], slot)


class Forecast:
    def __init__(self, run, number):
        self.run, self.n, self.before = run, run.number(number), run.forecast(number)
        if self.before is None or not len(self.before):
            raise ValueError("there is no forecast")
        self.said, self.step, self.level = self.before.copy(), run.step(self.n), run.is_level(self.n)
        self.end, self.after = ends(self.said.index, self.step)[-1], {}         # and what it added up to after each line

    def mine(self, r, things=None):
        """Which things a line is about."""
        return self.run.belongs(self.n, r.by, r.group, self.said.columns if things is None else things)

    def share(self, r, first=None):
        """How much of each step a line is about."""
        return share_within(self.said.index, self.step, r.first if first is None else first, r.until)

    def reaches(self, day):
        if pd.notna(day) and day > self.end:
            return f"the forecast ends on {date(self.end)}. To look further, write {(day - self.run.today).days + 1} behind “days ahead” in settings.csv"

    # What can be wanted

    def change(self, r):
        """Follows one line, and says what is wrong if that cannot be done."""
        if r.do in ("sells like", "replaces"):
            return self.like(r)
        use, share = self.mine(r), self.share(r)
        if not use.any():
            raise CannotDo("There is no forecast for this.")
        if not share.any():
            raise CannotDo(f"Those dates are not in the forecast: {self.reaches(r.first) or 'they are over'}.")
        size = -1 if r.do == "stops" else r.amount
        self.said.loc[:, use] *= 1 + size * share[:, None]

    def like(self, r):
        """The new one gets the forecast of the other one. If it took its place, the other one ends."""
        run, n, share = self.run, self.n, self.share(r)[:, None]
        if r.do == "replaces" and len(run.read("successors").query("new == @r.group and old == @r.value and sure >= .5")):
            return                                              # then the Successor has put their past together, which is better
        if r.by in n.things:
            k, names = n.things.index(r.by), self.said.columns
            other = names.get_level_values(k).astype(str) == r.value
            if not other.any():
                raise CannotDo(f"There is no forecast for {place(r.by, r.value)}.")
            theirs = self.said.loc[:, other]
            new = names[other].map(lambda x: tuple(r.group if i == k else v for i, v in enumerate(x))) if len(n.things) > 1 else pd.Index([r.group], name=names.name)
            new = new.set_names(names.names)
            self.said = self.said.reindex(columns=names.append(new.difference(names, sort=False)), fill_value=0.)
            self.said.loc[:, new] = self.said.loc[:, new].to_numpy() * (1 - share) + theirs.to_numpy() * r.amount * share
        else:                                                   # a whole family: together it does what the other one does, and everything in it keeps its own part of that
            mine, other = self.mine(r), run.belongs(n, r.by, r.value, self.said.columns)
            if not mine.any() or not other.any():
                raise CannotDo(f"There is no forecast for anything in {place(r.by, r.group if not mine.any() else r.value)}.")
            part = self.said.loc[:, mine].sum().to_numpy()
            part = part / part.sum() if part.sum() > 0 else np.full(mine.sum(), 1 / mine.sum())
            theirs = self.said.loc[:, other].sum(axis=1).to_numpy()[:, None] * part * r.amount
            self.said.loc[:, mine] = self.said.loc[:, mine].to_numpy() * (1 - share) + theirs * share
        if r.do == "replaces":
            self.said.loc[:, run.belongs(n, r.by, r.value, self.said.columns)] *= 1 - share

    def past(self, r):
        """What already happened between the dates of a line."""
        y = self.run.history(self.n)
        return float(y.loc[:, self.mine(r, y.columns)].sum(axis=1).to_numpy() @ share_within(y.index, self.step, r.first, r.until)) if pd.notna(r.first) else 0.

    def room(self, r):
        """What is left of a total for the time to come."""
        if why := self.reaches(r.until):
            raise CannotDo(f"This total goes on for longer than the forecast: {why}.")
        if not self.mine(r).any() or not self.share(r).any():
            raise CannotDo("There is no forecast for this, so there is nothing that could add up to it.")
        left = r.amount - self.past(r)
        if left < 0:
            raise CannotDo(f"It cannot stay at {amount(r.amount)}, because it was already {amount(r.amount - left)} by {date(self.run.today)}.")
        return left

    def keep(self, totals):
        """Makes everything add up. Every part keeps its own share of the total, and its own shape over the weeks."""
        parts = [(self.mine(r), self.share(r), left) for r, left in totals]
        x = self.said.to_numpy(float).copy()
        for use, share, left in parts:                          # out of nothing comes nothing, so what has no forecast at all begins evenly
            if left and not (x[:, use] * share[:, None]).any():
                x[np.ix_(share > 0, use)] = 1.
        for _ in range(ROUNDS if len(parts) > 1 else 1):
            far = 0.
            for use, share, left in parts:
                w = share[:, None]
                have, change_ = (x[:, use] * w).sum(), (x[:, use] * w * w).sum()
                x[:, use] *= np.maximum(1 + w * (left - have) / max(change_, 1e-12), 0)
                far = max(far, abs(have - left) / max(left, 1e-9))
            if far < CLOSE / 10:
                break
        self.said = pd.DataFrame(x, self.said.index, self.said.columns)

    # What came of it: the line, a shorter one, and what the Story checker can ask

    def total(self, x, r):
        """What it adds up to between the dates of a line, or how it is on average if it is a reading."""
        use, share = self.run.belongs(self.n, r.by, r.group, x.columns), share_within(x.index, self.step, r.first, r.until)
        each = x.loc[:, use].sum(axis=1).to_numpy()
        return (each * share).sum() / (max(share.sum(), 1e-9) if self.level else 1)

    def tell(self, r):
        if r.do == "tell me when":
            return self.watch(r)
        what, now, was = start(subject(r)), self.total(self.said, r), self.total(self.before, r)
        dates = "|".join(f"{d:%Y-%m-%d}" if pd.notna(d) else "" for d in (r.first, r.until))
        if r.do == "keep a total":
            past = self.past(r)
            if abs(now + past - r.amount) > max(CLOSE * r.amount, .5):
                return "", "", "", "", "", f"This total cannot be kept together with the others: it would be {amount(now + past)}, and not {amount(r.amount)}."
            words = f"{amount(now)} in the forecast"
            text = f"{what}: together {amount(r.amount)}, as you want it. That is {f'{amount(past)} so far, and ' if past else ''}{words}, where it said {amount(was)} before."
        else:
            words, before = f"{'on average ' if self.level else ''}{amount(now)}", f", where it was {amount(was)} before" if was > 0 else ""
            if r.do in ("sells like", "replaces"):
                how = f"like {place(r.by, r.value)}" + (f", at {100 * r.amount:.0f}%" if r.amount != 1 else "") if r.do == "sells like" else f"takes over from {place(r.by, r.value)}"
            elif r.do == "expect a change":
                how = change(r.amount).replace("about ", "")
            else:                                               # the step in which it stops still has something in it
                left = self.said.index[self.share(r) == 1]
                if not len(left):
                    return f"{what}: nothing any more, as you said{before}.", "", "", "", "", ""
                how, words, dates = "nothing any more", "0 from then on", f"{left[0]:%Y-%m-%d}|"
            text = f"{what}: {how}, as you said. The forecast is {words}{before}." + (" Another line of yours changed it too." if r.do != "stops" and abs(now - self.after[r.line]) > CLOSE * max(now, 1) else "")
        return text, "", "in the forecast", words, dates, ""

    def watch(self, r):
        """When does it fall below a line, or rise above it? For everything in a group together, or for each store or item apart."""
        run, n, x = self.run, self.n, self.said
        past = lambda v: v < r.amount if r.value == "below" else v > r.amount
        line = f"{r.value} {amount(r.amount)}" + ("" if self.level else " a day" if self.step < 2 else " a week" if self.step < 8 else " a month" if 27 < self.step < 32 else "")
        weeks = f"the next {run.ahead // 7} weeks"
        if r.group == "each":
            by = run.called(n, x.columns)[r.by].astype(str)
            hit = past(x.T.groupby(by).sum().T)
            if not hit.any().any():
                return f"{start(named(r.number))}: no {r.by.replace('_', ' ')} is {line} in {weeks}.", "", "ever each", f"no {r.by.replace('_', ' ')} is {line}", f"{r.value}|{r.amount}", ""
            when = hit.idxmax()[hit.any()].sort_values(kind="stable")
            of = f"{len(when)} of the {hit.shape[1]} {kinds((r.by,))}"
            text = f"{start(named(r.number))} should be {line} for {of} at some time in {weeks}"
            return f"{text}: {a_list([f'{place(r.by, g)} around {date(d)}' for g, d in when.items()])}.", f"{text}.", "ever each", of, f"{r.value}|{r.amount}", ""
        what, y = f"{start(named(r.number))}{f' of {place(r.by, r.group)}' if r.by else ''}", run.history(n)
        now, ahead = y.loc[:, self.mine(r, y.columns)].sum(axis=1).iloc[-1], x.loc[:, self.mine(r)].sum(axis=1)
        if past(now):
            return f"{what} is {line} now: {amount(now)}.", "", "is now", amount(now), f"{r.value}|{r.amount}", ""
        hit = past(ahead)
        if not hit.any():
            return f"{what} is not {line} in {weeks}.", "", "ever", f"not {line}", f"{r.value}|{r.amount}", ""
        return f"{what} should be {line} around {date(hit.idxmax())}.", "", "ever", date(hit.idxmax()), f"{r.value}|{r.amount}", ""
