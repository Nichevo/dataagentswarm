"""Successor: finds out which new thing took over from which old one, such as an item that goes on under another code.

Reads   the rows of every file, things, answers
Writes  successors
Cares   that a new item does not start from nothing if it has a past under another name

If a list says it, that is that. Otherwise it looks for a thing that ends while another one begins: around the same week, in the same family, and about as large. How often
would that happen by chance? That is worked out for each pair, and then tested: the same search on wrong dates should find a lot less. If a pair is more likely to be right than
not, it is used, and a person is asked once.
"""
import numpy as np
import pandas as pd

from ..tools.dates import DAY

BEFORE = .2                                     # share of the new things that take over from another one, before looking at anything
GAP = (-6, 4)                                   # weeks from the end of the old one until the new one begins. Mostly both are there for a while
ALIKE = .35                                     # how much the size may change, as a logarithm
SAME = .95                                      # how often a successor is in the same family, and so on
OFTEN = .5                                      # share of the weeks in which something has to happen, or nobody can see where it begins or ends
SURE, ASK, MAYBE = .5, .3, .1                   # how sure it has to be to use a pair, to ask about it, and to write it down
FEW, WEEKS = 6, 8
WRONG = [k * 11 * way for k in range(1, 5) for way in (1, -1)]                               # weeks. Pairs that fit on such wrong dates are luck
MOST = 5                                        # questions at a time
BEGINS = " Until you say so, the new one begins from nothing."


def work(run):
    out, done = [], set()
    numbers = [n for n in run.numbers("amount") if n.things and not (n.events and n.column)]
    for n in sorted(numbers, key=lambda n: (n.events, -len(run.table(n.table).rows))):
        for k, column in enumerate(n.things):
            family = run.family(n.table, column)
            if family not in done:
                done.add(family)
                weekly = by_week(run, n, k)
                if weekly.shape[1] >= FEW and len(weekly) >= 3 * WEEKS:
                    out += [(family, str(n), column, *pair) for pair in pairs(run, n, column, weekly)]
    run.write("successors", out)


def by_week(run, n, k):
    y = run.history(n).T.groupby(level=k, observed=True).sum().T
    week = (run.today - y.index).days // 7
    return y.groupby(-week).sum()


def pairs(run, n, column, weekly):
    """(new, old, since, how sure, how it is known)"""
    x, some = weekly.to_numpy(float), weekly.to_numpy() > 0
    there = pd.DataFrame(dict(first=some.argmax(axis=0), last=len(x) - 1 - some[::-1].argmax(axis=0)), weekly.columns)[some.any(axis=0)]
    day = lambda week: run.today - DAY * (7 * int(-weekly.index[week]) + 6)
    told = {new: old for a, b in in_a_list(run, n.table, column) if a in there.index and b in there.index for old, new in [sorted((a, b), key=lambda c: there["last"][c] + there["first"][c])]}
    out = [(new, old, day(there["first"][new]), 1., "a list says so") for new, old in told.items()]
    often = {c: some[a:b + 1, weekly.columns.get_loc(c)].mean() >= OFTEN for c, a, b in there.itertuples()}
    news = [c for c in there.index if there["first"][c] >= WEEKS and often[c] and c not in told]
    olds = [c for c in there.index if there["last"][c] < len(x) - 1 and there["last"][c] - there["first"][c] >= 3 and often[c] and c not in told.values()]
    if not news or not olds:
        return out
    found = Search(run, n, column, weekly, there, news, olds)
    real, luck = found.matched(0), [sure for weeks in WRONG for *_, sure in found.matched(weeks)]
    by_size, asked = weekly.sum(), 0
    for new, old, sure in sorted(real, key=lambda pair: -by_size[pair[0]]):
        as_sure = sum(other >= sure for *_, other in real)      # items come and go all the time in some shops. If as many pairs are found with wrong dates, the right ones prove nothing
        sure, since = min(sure, max(1 - sum(other >= sure for other in luck) / len(WRONG) / as_sure, 0)), day(there["first"][new])
        question = f"Did {column} {new} take over from {column} {old}, around {since.day} {since:%b %Y}?"
        said = run.answer(question) or run.answer(question + BEGINS)
        if said in ("yes", "y"):
            sure = 1.
        elif said in ("no", "n"):
            continue
        if ASK <= sure < 1 and asked < MOST:
            asked += 1
            run.ask("Successor", n.table, question + ("" if sure >= SURE else BEGINS))
        if sure >= MAYBE:
            out.append((new, old, since, sure, "it began when the other one ended"))
    return out


class Search:
    """All pairs of a new thing and one that ended, and how likely it is that the one took over from the other."""

    def __init__(self, run, n, column, weekly, there, news, olds):
        self.news, self.olds, self.weeks = news, olds, len(weekly)
        self.new, self.old = (there.loc[some].to_numpy() for some in (news, olds))           # the first and the last week of each
        x, gaps, tiny = weekly.to_numpy(float), range(GAP[0], GAP[1] + 1), 1e-9
        size = lambda c: x[there["first"][c]:there["last"][c] + 1, weekly.columns.get_loc(c)]
        mean = lambda some: some.mean() if len(some) else 0.
        self.after = np.array([[mean(size(c)[max(1 - gap, 0):][:WEEKS]) for gap in gaps] for c in news])                   # each while the other was not there
        self.before = np.array([[mean(size(c)[:gap - 1 if gap < 1 else None][-WEEKS:]) for gap in gaps] for c in olds])
        self.spread = max(np.std([np.log(max(size(c).mean(), tiny)) for c in there.index]), ALIKE)
        self.facts = []
        for fact in [f for (c, _), f in run.context(n.table).items() if c == column]:
            code, names = pd.factorize(pd.Series([fact.get(c) for c in there.index], there.index), use_na_sentinel=False)
            share = pd.Series(np.bincount(code)[code] / len(code), there.index)
            code = pd.Series(np.where(pd.isna(names)[code], -1, code), there.index)
            self.facts.append((code[news].to_numpy(), code[olds].to_numpy(), share[news].to_numpy()))

    def matched(self, wrong):
        """The best pairs first, and nobody twice, as (new, old, how sure). With `wrong` they are matched on dates that are that many weeks off."""
        (begins, stays), (began, ends) = self.new.T, self.old.T + wrong
        gap = begins[:, None] - ends[None]
        i, j = np.nonzero((gap >= GAP[0]) & (gap <= GAP[1]) & (begins[:, None] > began[None]) & (stays[:, None] > ends[None]))
        before, after = self.before[j, gap[i, j] - GAP[0]], self.after[i, gap[i, j] - GAP[0]]
        i, j, far = (z[(before > 0) & (after > 0)] for z in (i, j, np.log(np.maximum(after, 1e-9) / np.maximum(before, 1e-9))))
        odds = self.weeks / (GAP[1] - GAP[0] + 1) * np.exp(-(far / ALIKE) ** 2 / 2) / ALIKE / (np.exp(-(far / self.spread) ** 2 / 4) / self.spread / 2 ** .5)
        for new, old, share in self.facts:
            odds *= np.where(new[i] == old[j], np.where(new[i] >= 0, SAME / share[i], 1), (1 - SAME) / np.maximum(1 - share[i], .05))
        odds /= len(self.olds)                                  # by chance, any of those that ended could have done so then
        sure = odds / (np.bincount(i, odds, len(self.news))[i] + np.bincount(j, odds, len(self.olds))[j] - odds + (1 - BEFORE) / BEFORE)
        out, done = [], (set(), set())
        for k in np.argsort(-odds, kind="stable"):
            if odds[k] > 0 and i[k] not in done[0] and j[k] not in done[1]:
                done[0].add(i[k]), done[1].add(j[k])
                out.append((self.news[i[k]], self.olds[j[k]], float(sure[k])))
        return out


def in_a_list(run, table, column):
    """Pairs of things on one row of a list, both of this kind: that is a list of what replaces what."""
    family = run.family(table, column)
    for t in map(run.table, run.names()):
        mine = [c for c in t.columns("thing") if run.family(t.name, c) == family]
        if not t.columns("when", "amount", "level") and len(mine) == 2:
            both = t.rows[mine].dropna().astype(object)
            yield from ((a, b) for a, b in both.to_numpy() if a != b)
