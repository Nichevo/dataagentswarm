"""What if? Plays the same weeks again with another forecast, another lead time or another safety stock.

    the past            next to what really happened. If nothing is changed, the two should be about the same. If they are not, the
                        brains do not understand the system well enough, and nothing else here can be trusted
    the weeks to come   nobody knows what customers will buy, so what happened after so many earlier weeks happens again: sales move
                        away from the forecast as they did then, and so does the next forecast. Otherwise a safety stock would have
                        nothing to do, and none at all would look best

A forecast of an earlier week only knows what was known at that time. The best safety stock is set on the first part of the past, and
what it does is shown on the last part. It belongs to a forecast and a lead time, so it is worked out again for each pair of those.
"""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from answering import Forecaster, as_at, ends
from comparing import BOTH, could_go_out, usual_lean
from expecting import with_wanted
from planning import facts_about
from replaying import Played, replay, usual_error

GIVEN, CORRECTED, RECENT, OWN, RIGHT = "The one in your files", "The same, without its usual lean", "The average of the last 8 weeks", "What the brains expect", "Always right"
NOW, COUNTED, FASTER, SLOWER, ON_TIME = "As it is now", "The plan counts on the trucks that are always late", "Every trip a week shorter", "Every trip a week longer", "No truck is ever late"
LISTED, BEST, SAME, HALF, MORE = "The one in your files", "The best that serves {:.0%}", "The best that serves as much as now", "Half of what it is now", "Half as much again"
SHORT, ENOUGH = "Ran short, as it did", "Always had enough"
SAFE = "safety", "buffer", "minimum", "min_", "min ", "reserve", "ss_"
NEAR = .25                                              # weeks of sales. A safety stock that is this close to the best one is about right
TIMES = 5                                               # so many earlier weeks are what the weeks to come may look like


@dataclass
class Outcome:
    """What one set of choices does. `past` and `coming` hold the stock, what was sold, what was wanted and what was sent, for each row and week."""
    past: object
    coming: list
    line: np.ndarray                                    # the safety stock, in pieces for each row. None if it is as it was

    def ahead(self, rows=slice(None)):
        """The average of all the ways in which the weeks to come may go."""
        each = [p.summary(rows) for p in self.coming]
        return {k: float(np.mean([e[k] for e in each])) for k in each[0]}


class Scenarios:
    """Every choice there is for the files of a company, and what comes of them. `f` are its findings, see findings.py."""

    def __init__(self, f, goal=.98, processes=1, own=True, weeks=13):
        self.f, self.goal, self.learned, self.past = f, goal, f.learned, f.past
        self.rows, self.rule, _ = f.learned.rules["sells"]
        self.count, self.size = f.past.sold.shape[1], np.maximum(f.past.wanted.mean(axis=1), 1e-9)
        lead = int(f.learned.weeks.max())
        self.middle = (max(lead + 1, self.count // 3) + self.count) // 2
        self.start, self.weeks = max(self.middle - lead - int(self.rule.every.max()) - 2, 1), min(weeks, len(f.learned.sheet.dates) // 2)
        self.longer = np.array([np.round(x.mean()) for x in f.past.longer]).astype(int)
        self.known = {}
        self.forecasts = self.each_forecast(processes, own)
        self.trips = {NOW: {}} | ({COUNTED: dict(expect=self.longer), ON_TIME: dict(late=0.)} if self.longer.any() else {})
        self.trips |= ({FASTER: dict(truck=-1)} if f.learned.weeks[self.rows].min() > 1 else {}) | {SLOWER: dict(truck=1)}
        if f.week != "week":
            self.trips = {k.replace("a week", "a " + f.week): v for k, v in self.trips.items()}
        self.listed = self.in_the_files()
        now = replay(self.learned, self.past, start=self.start, settle=self.middle - self.start, short=0).summary()["served"]
        self.goals = {BEST.format(goal): goal, SAME: now}
        self.safeties = [NOW, *([LISTED] if self.listed is not None and not self.listed[2] else []), *self.goals, HALF, MORE]
        self.supply = {SHORT: 1, ENOUGH: 0} if self.past.given[:, self.start:].min() < .95 else {SHORT: 1}

    # What there is to choose from

    def each_forecast(self, processes, own):
        """For each forecast: what it said just before each week of the past, what it says about the weeks to come, how far it is off (0 is never, 1 is as far as it was), and since when it is known."""
        f, past, n = self.f, self.past, self.weeks
        now, shape = f.learned.sheet.x[f.learned.expected][self.rows][:, :n], past.shape[:self.count]
        level = pd.DataFrame((past.wanted / shape).T).rolling(8, min_periods=1).mean()
        out = {GIVEN: (past.forecast, now, 1., 0)}
        if past.names["forecast"]:
            out[CORRECTED] = self.corrected(), f.guesses["corrected"][:, :n], 1., 0
        out[RECENT.replace("week", f.week) if f.week != "week" else RECENT] = level.shift().bfill().to_numpy().T * shape, level.iloc[-1].to_numpy()[:, None] * past.shape[self.count:self.count + n], 1., 0
        if own:
            since = min(self.start - 1, max(int(f.learned.weeks.max()) + 1, self.count // 3))
            out[OWN] = self.made_by_the_brains(since, processes), f.guesses["their own"][:, :n], 1., since
        return out | {RIGHT: (past.forecast, now, 0., 0)}

    def corrected(self):
        """The forecast in the files, with the lean of the 26 steps before each week taken out. Only for the first few it is the lean of the first 8."""
        f, past = self.f, self.past
        n, columns = past.names["sold"], pd.MultiIndex.from_frame(past.things) if past.things.shape[1] > 1 else pd.Index(past.things.iloc[:, 0])
        real, given = (pd.DataFrame(x.T, past.dates, columns) for x in (past.wanted, past.forecast))
        there, ask, out = could_go_out(f.data, f.found, n, real), Forecaster(f.data, f.found), past.forecast.copy()
        groups = ask.groupings(f.data, n, real)
        for t in range(self.count):
            known = real.index[max(t - 26, 0):max(t, 8)]
            use = there.loc[known]
            out[:, t] *= usual_lean(given.loc[known].where(use).fillna(0), real.loc[known].where(use).fillna(0), groups)[1]
        return out

    def made_by_the_brains(self, since, processes):
        """What the brains would have said just before each week, with the method that has the job now."""
        f, past = self.f, self.past
        weeks = range(since, self.count)
        said = at_once(said_before, (with_wanted(f.data, past), f.found, past.names["sold"], f.method, past.dates), weeks, processes)
        out, mine = past.forecast.copy(), pd.MultiIndex.from_frame(past.things) if past.things.shape[1] > 1 else pd.Index(past.things.iloc[:, 0])
        for t, x in zip(weeks, said):
            out[:, t] = x.reindex(mine).fillna(0).to_numpy()
        return out

    def in_the_files(self):
        """The safety stock that is written in a list: its name, the number for each row in pieces, and whether the plan goes by it. None if there is no such list."""
        numbers, _ = facts_about(self.learned.sheet, self.f.tables, self.rows)
        used = {x.source for x in (*self.rule.line, *self.rule.full) if x.source}
        name = next((n for n in numbers if n in used), None) or next((n for n in numbers if any(w in n.split(".", 1)[1].lower() + " " for w in SAFE)), None)
        if name is None:
            return None
        unit = next((x.unit for x in self.rule.line if x.source == name), None) or ("pieces" if np.corrcoef(np.nan_to_num(numbers[name]), self.size)[0, 1] > .3 else "ahead")
        return name, np.nan_to_num(numbers[name]) * (1 if unit == "pieces" else self.size), name in used

    # The safety stock

    def held_now(self):
        """What the stock may not fall under now, in pieces for each row. For a rule that looks some weeks ahead, the average over the plan."""
        demand = self.learned.demand()[self.rows]
        return np.max([np.broadcast_to(x.level(demand), demand.shape) for x in self.rule.line], axis=0)[:, :max(demand.shape[1] // 2, 1)].mean(axis=1)

    def best_line(self, goal, forecast=GIVEN, trips=NOW, until=None):
        """The least that serves this share of what customers want, in pieces for each row: how far its forecast is usually off and how late its trucks are, times one dial for all.

        `until` is the week up to which the past may be used. The warehouse always has enough here. No safety stock in a store makes up for that at a sensible price.
        A safety stock is there for surprises. If the forecast in the files is always too low, that is added. If it is always too high, nothing is taken off, or
        the shelves would be empty as soon as somebody puts the forecast right.
        """
        key = goal, forecast, trips, until
        if key not in self.known:
            said, _, off, since = self.forecasts[forecast]
            end, more = until or self.count, self.trips[trips]
            known = lambda said: usual_error(self.learned, replace(self.past, forecast=said), slice(since, end), **more)
            if forecast == GIVEN and CORRECTED in self.forecasts:
                self.known[key] = self.best_line(goal, CORRECTED, trips, until) + np.maximum(known(said)[0] - known(self.forecasts[CORRECTED][0])[0], 0)
                return self.known[key]
            average, spread = known(said if off else self.past.wanted)                              # if it is never off, only late trucks are left
            line = lambda dial: np.maximum(average + dial * spread, 0)
            first = replace(self.past, forecast=said, guessed=end - self.count)
            first = replace(first, **{k: getattr(first, k)[:, :end] for k in ("sold", "stock", "forecast", "wanted")})
            start = max(since + 1, min(self.start, max(int(self.learned.weeks.max()) + 1, end // 3)))
            play = lambda dial: replay(self.learned, first, start=start, short=0, error=off, line=line(dial), **more).summary()["served"]
            low, high, a, b = -1.5, 5., play(-1.5) - goal, 1 - goal
            for _ in range(7 if a < 0 else 0):                                                      # a little nearer each time, from both sides
                dial = low + (high - low) * np.clip(-a / max(b - a, 1e-12), .2, .8)
                c = play(dial) - goal
                low, high, a, b = (low, dial, a, c) if c >= 0 else (dial, high, c, b)
            self.known[key] = line(high if a < 0 else low)
        return self.known[key]

    def settings(self, safety, forecast, trips, until=None):
        """What a choice of safety stock means for the replay."""
        return {NOW: {}, HALF: dict(safety=.5), MORE: dict(safety=1.5)}.get(safety) if safety in (NOW, HALF, MORE) else dict(line=self.listed[1] if safety == LISTED else self.best_line(self.goals[safety], forecast, trips, until))

    # What comes of it

    def play(self, forecast=GIVEN, trips=NOW, safety=NOW, supply=SHORT, coming=True):
        """Plays one set of choices."""
        said, says, off, _ = self.forecasts[forecast]
        more = self.trips[trips] | dict(error=off)
        past = replay(self.learned, replace(self.past, forecast=said), start=self.start, settle=self.middle - self.start, short=self.supply[supply], **more, **self.settings(safety, forecast, trips, self.middle))
        after = self.settings(safety, forecast, trips) if coming else {}
        return Outcome(past, [self.go_on(said, says, after | more, k) for k in range(TIMES)] if coming else [], after.get("line"))

    def go_on(self, said, says, settings, k):
        """The weeks to come, if they go as the weeks after an earlier one. All choices get the same customers."""
        past, n, shape, best = self.past, self.weeks, self.past.shape, self.f.best
        real, from_ = self.guess_of_then(), self.start - 1 + (self.count - self.start - n + 1) * k // TIMES
        weeks = np.arange(from_, from_ + n)
        moved = lambda x, base: np.clip(np.nan_to_num(x[:, weeks] / shape[weeks] / np.maximum(base[:, [from_]] / shape[from_], 1e-9), nan=1.), 0, 5)
        wanted = self.f.guesses[best][:, :n] * moved(past.wanted, real)
        wanted = np.round(wanted * self.f.guesses[best][:, :n].sum() / max(wanted.sum(), 1e-9))
        told = says * moved(said, said)
        add = lambda x, more: np.concatenate([x, more], axis=1)
        takes = self.learned.weeks[self.rows]
        trips = past.trips.assign(arrived=past.trips["arrived"].fillna(np.maximum(past.trips["left"] + (takes + self.longer)[past.trips["row"]], self.count)))
        decided = [pd.DataFrame(dict(row=np.arange(len(takes)), left=self.count + w, arrived=self.count + w + takes + self.longer, asked=x, sent=x))[x > 0] for w in range(self.learned.fixed) for x in [self.learned.sheet.x[self.learned.ship][self.rows, w]]]
        ahead = replace(past, sold=add(past.sold, wanted), stock=add(past.stock, 0 * wanted), forecast=add(said, told), wanted=add(past.wanted, wanted), given=add(past.given, 1 + 0 * wanted), trips=pd.concat([trips, *decided], ignore_index=True), guessed=n)
        return replay(self.learned, ahead, start=self.count, settle=0, **settings)

    def guess_of_then(self):
        """What the forecast that is best now said at the time."""
        name = {"given": GIVEN, "corrected": CORRECTED, "their own": OWN}.get(self.f.best)
        if name in self.forecasts:
            return self.forecasts[name][0]
        return (self.forecasts[CORRECTED][0] + self.forecasts[OWN][0]) / 2 if self.f.best == BOTH and OWN in self.forecasts else self.forecasts[CORRECTED if CORRECTED in self.forecasts else GIVEN][0]

    def everything(self, processes=1):
        """Every choice with every other one. The weeks to come are the same whatever the warehouse did, so they are only played once."""
        pairs = [(a, b) for a in self.forecasts for b in self.trips]
        return {k: v for some in at_once(each_safety, self, pairs, processes) for k, v in some.items()}

    def safety_stocks(self):
        """The safety stock of now next to the best ones, for each row. The best that serves as much as now needs less stock for the same, so only the difference with that one is a mistake."""
        f, (goal, same) = self.f, self.goals
        now = self.listed[1] if self.listed else self.held_now()
        out = f.past.things.assign(sold=self.size.round(2), now=now.round(1), **{k: self.best_line(self.goals[k]).round(1) for k in (goal, same)})
        gap = (out["now"] - out[same]) / self.size
        out["is"] = np.where(np.abs(gap) < NEAR, "about right", np.where(gap > 0, "too high", "too low"))
        return out.rename(columns={"sold": f"sold in a {f.week}", "now": "safety stock now"})

    def chart(self, processes=1, most=5):
        """Everything that can be picked on the page: for each set of choices, week by week and in short, for everything and for each group."""
        f, played = self.f, self.everything(processes)
        groups = [(str(g), of == g) for label, of in f.labels.items() if label != "everything" and 1 < len(np.unique(of)) <= most for g in np.unique(of)]
        whole = lambda x: [int(round(v)) for v in x]
        weekly = lambda p: [whole(np.maximum(p.stock, 0).sum(axis=0)), [] if p.sent is None else whole(p.sent.sum(axis=0)), whole(1000 * ((p.stock <= 0) & (p.wanted > 0)).mean(axis=0)), whole(p.sold.sum(axis=0))]
        short = lambda x: [round(1000 * x["served"]), round(1000 * x["empty"]), round(100 * x["stock"])]
        middle = lambda many: [whole(np.mean(x, axis=0)) for x in zip(*(weekly(p) for p in many))]
        names = [list(x) for x in (self.forecasts, self.trips, self.safeties, self.supply)]
        past = [[[[dict(w=weekly(o.past), s=short(o.past.summary()), g=[short(o.past.summary(g)) for _, g in groups]) for d in names[3] for o in [played[a, b, c, d]]] for c in names[2]] for b in names[1]] for a in names[0]]
        soon = [[[dict(w=middle(o.coming), s=short(o.ahead())) for c in names[2] for o in [played[a, b, c, SHORT]]] for b in names[1]] for a in names[0]]
        sent = f.past.trips.groupby(["row", "left"])["sent"].sum().unstack(fill_value=0).reindex(index=range(len(self.rows)), columns=range(self.middle, self.count), fill_value=0).to_numpy()
        real = replace(self.real(), sent=sent)
        return dict(kind="whatif", names=names, dates=[f"{d:%Y-%m-%d}" for d in [*f.past.dates[self.middle:], *f.learned.sheet.dates[:self.weeks]]], real=dict(w=weekly(real), s=short(real.summary())), groups=[g for g, _ in groups], past=past, soon=soon), played

    def real(self):
        """What really happened in the same weeks."""
        past, weeks = self.past, slice(self.middle, None)
        return Played(past.stock[:, weeks], past.sold[:, weeks], past.wanted[:, weeks], None)


# Several at once

def at_once(work, about, jobs, processes):
    """work(about, job) for each job. What they are all about goes to each process only once."""
    if processes < 2:
        return [work(about, j) for j in jobs]
    with ProcessPoolExecutor(processes, initializer=remember, initargs=(work, about)) as pool:
        return list(pool.map(do, jobs))


def remember(*what):
    globals()["HERE"] = what


def do(job):
    work, about = HERE                                                                          # noqa: F821
    return work(about, job)


def said_before(about, t):
    """What the brains say about the first week after `t` weeks, from what was known by then."""
    data, found, n, method, dates = about
    step = data.tables[n.table].step
    then = as_at(data, ends(pd.Series(dates), step).iloc[t - 1])
    return Forecaster(then, found, {n: {"method": method}}, look=False, ahead=round(1.5 * step) if step < 20 else 40).answer(then, n).iloc[0]


def each_safety(self, pair):
    return {(*pair, c, d): self.play(*pair, c, d, coming=d == SHORT) for c in self.safeties for d in self.supply}
