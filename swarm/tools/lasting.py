"""How long things take: from the first date in a row, such as an order, to a later one, such as its arrival."""
import numpy as np
import pandas as pd

RECENT = 182                                    # days. What took place longer ago counts only if there is little else
ENOUGH = 10                                     # rows
NEVER, MANY_WORDS = 1.5, 20                      # what waited this many times as long as 99 of 100 ever took will most likely never come, and a column that says how far a row is has only so many different words
PROMISE, USUAL, STAGES = "the promised date", "usual time", "stage by stage"


def is_state(t, c):
    """Does this column say how far a row is, such as "delivered", "shipped" or "cancelled"? Then its words nearly always tell whether the last date is there. No supplier, item or place does that."""
    word, blank = t.rows[c].astype(object).fillna(""), t.rows[t.stages()[-1]].isna()
    if not 1 < word.nunique() <= MANY_WORDS or blank.sum() < ENOUGH or word[blank].nunique() > blank.sum() / 3:
        return False
    each = blank.groupby(word).agg(["sum", "size"])
    return np.minimum(each["sum"], each["size"] - each["sum"]).sum() <= .1 * min(blank.sum(), (~blank).sum())


def given_up(run, t, to):
    """Rows that will probably never get this date, as {row: (column, word)}: they say something like "cancelled", as most rows that still say so have for a long time. If the words are empty, they only waited too long."""
    began = t.rows[t.stages()[0]]
    took, waited, blank = (t.rows[to] - began).dt.days.dropna(), (run.today - began).dt.days, t.rows[to].isna()
    if len(took) < 2 * ENOUGH:
        return {}
    long, out = max(took.quantile(.99), 1), {}
    for c in t.columns("state") if run.whole is None else ():               # nobody knows what such a column said on an earlier day
        old = (waited > long)[blank].groupby(t.rows[c][blank].astype(object)).agg(["mean", "size"])
        for word in old.index[(old["mean"] >= 2 / 3) & (old["size"] >= ENOUGH)]:
            out |= dict.fromkeys(t.rows.index[blank & (t.rows[c] == word)], (c, word))
    return dict.fromkeys(t.rows.index[blank & (waited > NEVER * long)], ("", "")) | out


class Lasted:
    """How long things took, for each group apart: sorted, so that the middle one of those that took longer than a number of days is quickly found."""

    def __init__(self, days, group, many):
        self.many = np.bincount(group, minlength=many)
        self.first, self.size = np.cumsum(self.many) - self.many, 1. + 2 * np.abs(days).max(initial=0)
        self.key = np.sort(group * self.size + days)            # goes up all the way, through one group after the other
        self.days = self.key - np.repeat(np.arange(many), self.many) * self.size
        middle = lambda k: self.days[np.minimum(self.first + k, max(len(self.days) - 1, 0))] if len(self.days) else np.zeros(many)
        self.median = (middle(np.maximum(self.many - 1, 0) // 2) + middle(self.many // 2)) / 2

    def left_to_run(self, group, so_far):
        """The middle one of those in the same group that lasted longer than this one already has."""
        first, many = self.first[group], self.many[group]
        longer = np.searchsorted(self.key, group * self.size + np.clip(so_far, -self.size / 2, self.size / 2), "right") - first
        at = first + np.minimum((longer + many) // 2, many - 1)
        return np.where(longer < many, self.days[np.minimum(at, len(self.days) - 1)], so_far + 1)


def days_from(rows, column, day):
    """The days from this day to each date in a column. Below zero is in the past."""
    return (rows[column] - day).dt.days.to_numpy(float)


def expected_end(rows, day, through, group, many):
    """In how many days will each unfinished row reach the last of these dates? `through` holds the stages to go through. In a group where nothing has finished yet, things take as long as anywhere."""
    x = [days_from(rows, c, day) for c in through]
    open_ = np.flatnonzero(np.isnan(x[-1]))                 # a stage in between can be empty on a row that is finished
    mine, at, moving = group[open_], x[0][open_].copy(), np.zeros(len(open_), bool)          # `moving` is past its latest known stage: from here on it is all guesswork
    for a, b in zip(x[:-1], x[1:]):
        done = ~np.isnan(b) & ~np.isnan(a)
        if not done.any():
            return np.full(len(rows), np.nan)
        late = done & (b > -RECENT)
        use = late | done & (np.bincount(group[late], minlength=many) < ENOUGH)[group]
        lasted, everything = Lasted((b - a)[use], group[use], many), Lasted((b - a)[done], np.zeros(done.sum(), int), 1)
        none, guess, b = lasted.many[mine] == 0, np.empty(len(open_)), b[open_]
        for which, past, g in ((~none, lasted, mine), (none, everything, np.zeros(len(open_), int))):
            if which.any():
                guess[which] = np.where(np.isnan(b[which]) & ~moving[which], at[which] + past.left_to_run(g[which], -at[which]), at[which] + past.median[g[which]])
        moving |= np.isnan(b)
        at = np.where(np.isnan(b), guess, b)
    out = np.full(len(rows), np.nan)
    out[open_] = at
    return out


def ways(run, name, to):
    """Every way to tell when a row will get to the stage `to`, simplest first, as functions of an earlier day. Each says in how many days, for every row that is not there yet."""
    t = run.table(name)
    stages = t.stages()
    stages = stages[:stages.index(to) + 1]
    facts = {f"{fact} of {c}": (c, known) for (c, fact), known in run.context(name).items()}
    again = [c for c in t.columns("thing") if t.rows[c].nunique() <= len(t.rows) / 3]                      # what hardly ever comes back, such as the number of an order, says nothing about the next one
    alone = {"": []} | {c: [c] for c in [*again, *facts]}
    if len(again) > 1:
        alone[" and ".join(again)] = again

    def grouped(rows, by):
        group = np.zeros(len(rows), np.int64)
        for c in by:
            x = rows[facts[c][0]].astype(object).map(facts[c][1]) if c in facts else rows[c]
            group = pd.factorize(group * 1_000_003 + pd.factorize(x)[0] + 1)[0]
        return group, int(group.max(initial=0)) + 1

    def timed(through, by):
        return lambda day: expected_end(rows := run.at(day).table(name).rows, run.at(day).today, through, *grouped(rows, by))
    out = {}
    about = lambda c: min(t.stages()[1:], key=lambda r: (t.rows[r] - t.rows[c]).abs().median())            # the stage that a promise is about: the one that comes closest to it
    for c in [c for c in t.columns("ahead") if about(c) == to][:1]:
        out[PROMISE] = lambda day: np.where(run.at(day).table(name).rows[to].isna(), days_from(run.at(day).table(name).rows, c, run.at(day).today), np.nan)
    for way, through in ((USUAL, [stages[0], to]), (STAGES, stages)):
        for label, by in alone.items() if way == USUAL or len(stages) > 2 else ():
            out[way + (f", for each {label}" if label else "")] = timed(through, by)
    return out


def days_left(run, name, to):
    """In how many days each unfinished row is expected at this stage, by the method that the Timer chose. If it chose none, by the usual time."""
    chosen, every = run.read("waits"), ways(run, name, to)
    method = next(iter(chosen.method[(chosen.file == name) & (chosen.to == to)]), "")
    left, t = every.get(method, every[USUAL])(run.today), run.table(name)
    left[t.rows.index.get_indexer(list(given_up(run, t, to)))] = np.nan
    return left
