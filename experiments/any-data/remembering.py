"""Remembers what the brains believe, keeps score, and corrects itself.

The memory is one small table. Every line is one belief about one number:

    about       the number, as file.column
    belief      what kind of belief it is
    details     what is believed
    score       how often it was right lately
    tests       y or n for each time it was put to the test, the newest last
    since       when it was first believed
    yours       empty, until a person writes something there

Nobody has to look after it. Whenever there is new data, every belief is put to the test on the new rows alone: would
the brains have done better with it than without it? Newer tests count for more. A belief that scores under a half is
no longer used. It stays in the table and is still tested, so it comes back if it becomes true again.

A person can change anything. What is written in `yours` always wins, and "no" switches a belief off. A line that is
deleted stays away, until it is also taken out of removed.csv.
"""
import re
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from answering import EVERY_YEAR, Forecaster, as_at, comes_back, ends, expected, how_long_tools, in_spells, late_by, moved_by, recent, shape_of_week, shape_of_year, wave, with_context
from connecting import Data, connect, learn_mix, name_of
from paper import by_date, on_paper, one_file
from reading import CLOSED, Grid, read, stages

FADES = .8                                      # every test counts a fifth less than the one after it
GROWN = 1.25                                    # look for new connections when there is a quarter more history
BROKEN = 2                                      # a method that misses by this many times what it promised has to win its job again,
SMALL = .05                                     # unless it is only a few points
IS, FLOWS, FOLLOWS, PLAN, MOVED, YEAR, METHOD = "is", "in and out", "follows", "planned by", "moved by", "time of year", "method"
CONNECTIONS = (FLOWS, FOLLOWS, PLAN, MOVED)
OTHER = {"a level": "an amount", "an amount": "a level"}
KNOWN = "known in advance"                      # a plan, a price list or a list of holidays
COLUMNS = ["about", "belief", "details", "score", "tests", "since", "yours"]
BY = ("the chosen method", "the simplest one")


@dataclass
class Belief:
    about: str
    belief: str
    details: str
    tests: str = "yy"                           # it is only believed because it already held in the past
    since: str = ""
    yours: str = ""

    @property
    def score(self):
        weights = FADES ** np.arange(len(self.tests))[::-1]
        return (1 + sum(weights[[t == "y" for t in self.tests]])) / (2 + weights.sum())

    @property
    def used(self):
        return self.yours.lower() != "no" and (self.yours != "" or self.score >= .5)

    @property
    def says(self):
        return self.details if self.yours.lower() in ("", "no") else self.yours

    @property
    def key(self):
        """What makes it the same belief, even if a size or a date in it has shifted a little."""
        return self.about, self.belief, "" if self.belief in (IS, FLOWS, METHOD) else re.split(r"[:,]", self.details)[0]


def say(data, n):
    """Such as "sales.units", or "deliveries.units at arrived" for something with several dates, or "moves.bikes by to" if it goes from one shop to another."""
    t = data.tables[n.table]
    twins = [c for c in n.things if any(o not in n.things and data.family[t.name, o][0] == data.family[t.name, c][0] for o in t.columns("thing"))]
    return str(n) + (f" at {n.when}" if len(stages(t)) > 1 else "") + "".join(f" by {c}" for c in twins)


def named(data, families=None):
    """Every number by its name. For something with several things, `families` says which of them to look at."""
    numbers = data.numbers("amount", "level", "ahead") if families is None else data.grouped(families, 99)
    return {say(data, n): n for n in numbers}


def day(text):
    return pd.to_datetime(f"{text} 2024", format="%d %b %Y")                    # a leap year, so that 29 Feb is a day too


def spell(text):
    """Reads "20 Dec to 3 Jan: +52%"."""
    first, last, share = re.fullmatch(r"(\d+ \w{3}) to (\d+ \w{3}): ([+-]?\d+)%", text.strip()).groups()
    return day(first), day(last), int(share) / 100


def top(text):
    """Reads "highest around 14 Jul: +24%", as the sizes that go with `wave`."""
    peak, share = re.fullmatch(r"highest around (\d+ \w{3}): \+?(\d+)%", text.strip()).groups()
    angle = 2 * np.pi * day(peak).dayofyear / 365.25
    return np.array([1, np.sin(angle) * int(share) / 100, np.cos(angle) * int(share) / 100])


class Memory:
    def __init__(self):
        self.beliefs, self.removed = [], set()
        self.last = self.looked = None                                          # the last day in the files, on the last run, and when it last looked for connections
        self.said = {}                                                          # what was forecast on that day, with the chosen tool and with the simplest one
        self.on_paper = None                                                    # the same, if it was read from a file and not looked at yet
        self.looks_like = {}                                                    # what each column looks like today, before anything is remembered
        self.broke = set()                                                      # the numbers that were forecast much worse than promised since the last run

    def about(self, name, *beliefs):
        return [b for b in self.beliefs if b.about == name and b.belief in beliefs]

    def add(self, today, about, belief, details, tests="yy"):
        """Takes in something that was found. What is already known keeps its score, and what a person removed stays away."""
        new = Belief(about, belief, details, tests, f"{today:%b %Y}")
        same = [b for b in self.about(about, belief) if b.key == new.key or belief == YEAR and overlap(b.details, details)]
        if same:
            same[0].details = details if belief != IS else same[0].details
        elif new.key not in self.removed:
            self.beliefs.append(new)

    # One run

    def recall_kinds(self, data):
        """What is remembered about a column goes before what it looks like today."""
        for name, n in named(data).items():
            kind, table = data.tables[n.table].kind, data.tables[n.table]
            self.looks_like.setdefault(name, None if n.column in table.unsure else {"level": "a level", "amount": "an amount"}.get(kind[n.column]))
            for b in self.about(name, IS):
                if kind[n.column] in ("amount", "level") and b.says != KNOWN:
                    kind[n.column] = {"a level": "level", "an amount": "amount"}[b.says]
                    table.unsure.discard(n.column)

    def never_seen(self, data):
        """The columns that nobody looked at yet, or that were filled in for the past alone when somebody did, and go on after today now."""
        known = lambda name, n: data.tables[n.table].kind[n.column] == "ahead"
        return [name for name, n in named(data).items() if not any(known(name, n) == (b.says == KNOWN) for b in self.about(name, IS))]

    def learn(self, data, found):
        """Takes in everything that was found in the files."""
        add = lambda *what: self.add(data.today, *what)
        for name, n in named(data).items():
            table = data.tables[n.table]
            add(name, IS, {"level": "a level", "amount": "an amount", "ahead": KNOWN}[table.kind[n.column]], "" if n.column in table.unsure else "yy")
        for level, (flows, (late, ahead)) in found["balance"].items():
            part = lambda sign: ", ".join((f"{abs(size):.2g} x " if abs(abs(size) - 1) > .1 else "") + say(data, n) for n, size in flows if np.sign(size) == sign)
            add(say(data, level), FLOWS, f"in: {part(1)}; out: {part(-1)}" + "; read before the day starts" * ahead + "; dates mark the end" * late)
        for target, (source, (link, a, b)) in found["mix"].items():
            add(say(data, target), FOLLOWS, f"{say(data, source)}, through {link} ({a} to {b})")
        for real, plan in found["plan"].items():
            add(say(data, real), PLAN, say(data, plan))
        for number, drivers in found["driver"].items():
            if data.tables[number.table].shape == "series":                     # events are not forecast from outside influences
                for _, slope, driver in drivers:
                    add(say(data, number), MOVED, f"{say(data, driver)}: 1 more is {100 * slope:+.3g}%")
        self.looked = data.today

    def found(self, data, beliefs=None):
        """Everything that is believed and not failing, or only these beliefs, in the form the forecaster works with."""
        found, series = dict(balance={}, mix={}, plan={}, driver={}, ask=[], used=[]), named(data)
        for b in [b for b in self.beliefs if b.used] if beliefs is None else beliefs:
            if b.belief == FLOWS and (n := series.get(b.about)):
                known = named(data, data.families(n.table, n.things))
                late, ahead = "dates mark the end" in b.says, "read before the day starts" in b.says
                flows = [(known.get(name), sign * float(size or 1)) for sign, part in zip((1, -1), re.match(r"in: (.*?); out: ([^;]*)", b.says).groups())
                         for size, name in re.findall(r"(?:([\d.]+) x )?([^,]+)(?:, |$)", part)]
                if all(f for f, _ in flows):
                    found["balance"][n] = flows, (late, ahead)
                    found["used"].append(b)
            elif b.belief == FOLLOWS and (n := series.get(b.about)):
                source, link, a, to = re.fullmatch(r"(.*), through (.*) \((.*) to (.*)\)", b.says).groups()
                if link in data.tables and (source := named(data, data.families(link, [a])).get(source)):
                    found["mix"][n] = source, (link, a, to)
                    found["used"].append(b)
            elif b.belief == PLAN and (plan := series.get(b.says)):
                real = (series | named(data, data.families(plan.table, plan.things))).get(b.about)
                if real and data.tables[real.table].step <= data.tables[plan.table].step:
                    found["plan"][real] = plan
                    found["used"].append(b)
            elif b.belief == MOVED and (driver := series.get(b.says.split(": ")[0])):
                if number := named(data, data.families(driver.table, driver.things)).get(b.about):
                    found["driver"].setdefault(number, []).append((0, float(b.says.split(" is ")[1][:-1]) / 100, driver))
                    found["used"].append(b)
        return found

    def hints(self, data):
        """What the forecaster should know about the year, and which tool has the job."""
        out = {}
        for name, n in named(data).items():
            year = [b for b in self.about(name, YEAR) if b.used]
            method = [b for b in self.about(name, METHOD) if b.used and name not in self.broke]
            out[n] = dict(year=next((top(b.says) for b in year if b.says.startswith("highest")), None),
                          spells=[spell(b.says) for b in year if not b.yours and not b.says.startswith("highest")],
                          told=[spell(b.says) for b in year if b.yours and not b.says.startswith("highest")],
                          method=method[0].says.split(", using ")[-1] if method else None)
        for b in self.beliefs:
            if b.belief == METHOD and b.about in data.tables and b.used and b.about not in self.broke:
                out[b.about] = dict(method=b.says.split(", using ")[-1])
        return out


    # Keeping score

    def doubts(self):
        """What a person wrote always counts. But if the new rows say otherwise three times in a row, it is worth a question."""
        return [(b.about, f"About {b.about}, you wrote “{b.belief}: {b.yours}”. Three times in a row, the new rows said otherwise. Is it still right?")
                for b in self.beliefs if b.yours and b.yours.lower() != "no" and b.tests.endswith("nnn")]

    def test(self, data):
        """Puts every belief to the test on the rows that are new since the last run, also those that are not used at the moment."""
        believed, past, series, self.broke = self.found(data), as_at(data, self.last), named(data), set()
        if self.on_paper is not None:
            self.said, self.on_paper = {name: self.read_back(data, series[name], self.on_paper.xs(name)) for name in self.on_paper.index.unique("about") if name in series}, None
        for b in [b for b in self.beliefs if b.yours.lower() != "no"]:
            if b.belief == YEAR and not b.says.startswith("highest") and b.about in series:
                years = self.each_year(b, data, series[b.about])                # it only comes round once a year, so look at every year in the files
                b.tests = (b.tests[:max(len(b.tests) - len(years), 0)] + years)[-20:]
                continue
            found = self.found(data, [b]) if b.belief in CONNECTIONS else believed
            result = self.trial(b, data, found, past)
            if b.belief in CONNECTIONS and not found["used"] and b.used and b.about.split(".")[0] in data.tables:
                result = 1, 0                                                   # it makes no sense for these files
            if result is None:
                continue
            with_it, without = result
            if abs(with_it - without) > .02 * max(with_it, without):            # otherwise these rows cannot tell
                b.tests = (b.tests + "ny"[bool(with_it < without)])[-20:]
            if b.belief == IS and b.score < .5 and not b.yours:                  # it must be one or the other
                b.details, b.tests = OTHER[b.details], "y" * (len(b.tests) - len(b.tests.rstrip("n")))

    def read_back(self, data, n, rows):
        """The last forecast for this number, with the chosen tool and with the simplest one, the way they were before they went on paper."""
        columns = data.wide(n).columns
        return tuple(rows.xs(by, level="by").dropna(axis=1, how="all").T.reindex(columns=list(map(name_of, columns))).set_axis(columns, axis=1).dropna(axis=1, how="all") for by in BY)

    def trial(self, b, data, found, past):
        """How far off the brains would have been on the new rows, with this belief and without it. None if those rows cannot tell."""
        series = named(data)
        n, off = series.get(b.about), lambda a, b: np.nansum(np.abs(np.asarray(a, float) - np.asarray(b, float)))
        split = lambda y: (y[y.index <= self.last], y[y.index > self.last])
        if b.belief == METHOD:
            if b.about in self.said:
                forecasts = [f[f.index.isin(data.wide(n).dropna(how="all").index)] for f in self.said[b.about]]
                marks = [Forecaster(data, found).mark(data, n, f) for f in forecasts] if len(forecasts[0]) else [(0, 0)] * 2
                miss, lean, tool = self.how_good(b)
                if len(forecasts[0]):
                    if marks[0][0] > max(BROKEN * miss, miss + SMALL):
                        self.broke.add(b.about)
                    b.details = self.words(.7 * miss + .3 * marks[0][0], .7 * lean + .3 * marks[0][1], tool)
                return marks[0][0], marks[1][0]
            if n is None and b.about in data.tables:
                (now, by), t = with_context(data, b.about), with_context(past, b.about)[0]
                tools, (miss, lean, tool) = how_long_tools(now, by), self.how_good(b)
                days = [late_by(now, t, self.last, tools[x](t, self.last)) for x in (tool, "usual time") if x in tools]
                if len(days) < 2 or not len(days[0]):
                    return None
                if np.abs(days[0]).mean() > max(BROKEN * miss, miss + 1):
                    self.broke.add(b.about)
                b.details = self.words(.7 * miss + .3 * np.abs(days[0]).mean(), .7 * lean + .3 * days[0].mean(), tool, days=True)
                return np.abs(days[0]).mean(), np.abs(days[1]).mean()
            return None
        if b.belief == IS and n:
            now = "a level" if n in found["balance"] else self.looks_like.get(b.about)      # the file, read again with the new rows in it
            return None if now is None else (0, 1) if now == b.says else (1, 0)
        if b.belief == FLOWS and n in found["balance"]:
            flows, (late, ahead) = found["balance"][n]
            have = data.wide(n)
            change = have.diff().shift(-1 if ahead else 0)
            total = sum(size * data.wide(f, have.index, late).reindex(columns=have.columns).fillna(0) for f, size in flows)
            new = (change.index > self.last) & change.notna().all(axis=1)
            return (off(change[new], total[new]), off(change[new], 0)) if new.any() else None
        if b.belief == FOLLOWS and n in found["mix"]:
            source, (link, a, to) = found["mix"][n]
            y = data.wide(n).fillna(0)
            x, t = data.wide(source, y.index).fillna(0), data.tables[link]
            pairs = set(zip(t.rows[a], t.rows[to]))
            (x0, x1), (y0, y1) = split(x), split(y)
            mix = learn_mix(x0.to_numpy()[-104:], y0.to_numpy()[-104:], np.array([[(i, j) in pairs for j in y.columns] for i in x.columns]))
            return (off(x1.to_numpy() @ mix, y1), off(y1, np.tile(recent(y0, t.step or 7), (len(y1), 1)))) if len(y1) else None
        if b.belief == PLAN:
            real, plan = next(((r, p) for r, p in found["plan"].items() if say(data, r) == b.about), (None, None))
            if real:
                p = data.wide(plan)
                done = ends(pd.Series(p.index), data.tables[plan.table].step)
                p = p[(done <= data.today).to_numpy()]
                r = data.wide(real, p.index).reindex(columns=p.columns).fillna(0)
                before = (done[p.index] <= self.last).to_numpy()
                ratio = r[before].tail(26).sum() / p[before].tail(26).sum().replace(0, np.nan)
                return (off(p[~before] * ratio, r[~before]), off(r[~before], np.tile(r[before].tail(8).mean(), ((~before).sum(), 1)))) if (~before).any() else None
        if b.belief == MOVED:
            for number, drivers in found["driver"].items():
                for _, slope, driver in drivers:
                    if say(data, number) == b.about and b.says.startswith(say(data, driver) + ": "):
                        grid = max((data.grid(driver), data.grid(number) if data.tables[number.table].shape == "series" else data.grid(driver)), key=lambda g: -len(g))
                        y = data.wide(number, grid[grid <= data.today]).fillna(0)
                        effect = moved_by(data, number, replace(driver, things=number.things), slope, y)
                        (_, r), (_, e) = split(y / expected(y)), split(effect / expected(effect))
                        return (off(r / e, 1), off(r, 1)) if len(e) and (e - 1).abs().mean().mean() > .02 else None
        if b.belief == YEAR and n:
            y = data.wide(n).dropna(how="all").fillna(0).sum(axis=1).to_frame()
            old, new = split(y / shape_of_week(y)[y.index.dayofweek].clip(.05))
            old = old[old.index > self.last - pd.Timedelta(days=56)]
            if not len(old) or not len(new):
                return None
            then, now = ((wave(part.index) @ top(b.says)).mean() for part in (old, new))
            return (off(new.mean(), old.mean() * now / then), off(new.mean(), old.mean())) if abs(now / then - 1) > .03 else None

    def each_year(self, b, data, n):
        """Did it happen, in each year that the files still cover?"""
        y = data.wide(n).dropna(how="all").fillna(0).sum(axis=1).to_frame()
        size = in_spells(y.index, [spell(b.says)])
        r, out = (y / expected(y)).iloc[:, 0][size != 1], ""
        for _, part in r.groupby((r.index.to_series().diff() > pd.Timedelta(days=60)).cumsum()):
            if len(part) * data.tables[n.table].step >= 5:
                out += "ny"[int((part / size.max() - 1).abs().sum() < (part - 1).abs().sum() if size.max() > 1 else (part / size.min() - 1).abs().sum() < (part - 1).abs().sum())]
        return out

    def how_good(self, b):
        """Reads "misses by 8.1%, 0.4% too low, using recent average", or the same in days."""
        miss, unit, lean, way, tool = re.fullmatch(r"misses by ([\d.]+)(%| days), ([\d.]+)(?:%| days) too (\w+), using (.*)", b.details).groups()
        size = 100 if unit == "%" else 1
        return float(miss) / size, float(lean) / size * (-1 if way in ("low", "early") else 1), tool

    def words(self, miss, lean, tool, days=False):
        size, unit, ways = (1, " days", ("early", "late")) if days else (100, "%", ("low", "high"))
        return f"misses by {size * miss:.1f}{unit}, {size * abs(lean):.1f}{unit} too {ways[int(lean > 0)]}, using {tool}"

    def remember(self, data, ask):
        """Writes down which tool has the job, what it forecasts, and what was seen of the year."""
        self.said, self.broke = {}, set()                                       # whoever has the job now has won it
        for name, n in named(data).items():
            if data.tables[n.table].kind[n.column] == "ahead" or not ask.pick(n):
                continue
            forecast, tools = ask.answer(data, n), ask.tools(data, n, ask.dates(data, n))
            self.said[name] = forecast, next(iter(tools.values()))()
            old = [b for b in self.about(name, METHOD) if self.how_good(b)[2] == ask.picks[n]]
            if not old:                                                         # a new tool starts with a clean sheet
                self.beliefs = [b for b in self.beliefs if (b.about, b.belief) != (name, METHOD)]
                self.add(data.today, name, METHOD, self.words(np.nan_to_num(ask.promised.get(n, 0)), 0, ask.picks[n]))
            y = ask.history(data, n).sum(axis=1).to_frame()
            flat = y / shape_of_week(y)[y.index.dayofweek].clip(.05)
            if "pattern" not in ask.picks[n]:                                   # only what is used is worth remembering
                continue
            if (year := shape_of_year(flat)) is not None and (size := np.hypot(*year[1:, 0])) > .05:
                peak = pd.Timestamp("2023-12-31") + pd.Timedelta(days=round(np.arctan2(*year[1:, 0]) / 2 / np.pi * 365.25) % 365 or 365)
                self.add(data.today, name, YEAR, f"highest around {peak.day} {peak:%b}: +{100 * size:.0f}%")
            if EVERY_YEAR not in ask.picks[n]:
                continue
            dates = pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=364)
            back = pd.Series(comes_back(y, dates)[1], dates)
            back = back[(back - 1).abs() > .05]
            for _, run in back.groupby((back.index.to_series().diff() > pd.Timedelta(days=CLOSED + 1)).cumsum()):
                if len(run) * data.tables[n.table].step >= 5:
                    self.add(data.today, name, YEAR, f"{run.index[0].day} {run.index[0]:%b} to {run.index[-1].day} {run.index[-1]:%b}: {100 * (run.mean() - 1):+.0f}%")
        for t in [t for t in data.tables.values() if t.shape == "events" and len(stages(t)) > 1]:
            tool, *_, promised = ask.wait(t.name)
            if not any(self.how_good(b)[2] == tool for b in self.about(t.name, METHOD)):
                self.beliefs = [b for b in self.beliefs if (b.about, b.belief) != (t.name, METHOD)]
                self.add(data.today, t.name, METHOD, self.words(promised, 0, tool, days=True))
        self.last = data.today


    # On paper

    def save(self, folder):
        """Four small files. memory.csv is for people. The others hold what they deleted, a copy to see what they changed, and the last forecasts, to be marked next time."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        lines = [Belief("the files", "last day", str(self.last.date())), Belief("the files", "looked for connections", str(self.looked.date()))]
        order = {b.about: i for i, b in reversed(list(enumerate(self.beliefs)))}
        lines += sorted(self.beliefs, key=lambda b: order[b.about])
        table = pd.DataFrame([[b.about, b.belief, b.details, f"{100 * b.score:.0f}%", b.tests, b.since, b.yours] for b in lines], columns=COLUMNS)
        for name in ("memory.csv", "memory-as-written.csv"):
            table.to_csv(folder / name, index=False)
        pd.DataFrame(sorted(self.removed), columns=["about", "belief", "details"]).to_csv(folder / "removed.csv", index=False)
        said = [on_paper(f, about=name, by=by) for name, both in self.said.items() if len(both[0]) for by, f in zip(BY, both)]
        (one_file(said) if said else pd.DataFrame(columns=["about", "by", "thing"])).to_csv(folder / "last-forecast.csv", index=False)

    @classmethod
    def load(cls, folder):
        """Reads the memory back, with everything a person changed in it."""
        folder, memory = Path(folder), cls()
        if not (folder / "memory.csv").exists():
            return memory
        lines, written = ([Belief(*row) for row in pd.read_csv(folder / name, dtype=str, keep_default_na=False).drop(columns="score").itertuples(index=False)]
                          for name in ("memory.csv", "memory-as-written.csv"))
        first = {b.belief: pd.Timestamp(b.details) for b in written if b.about == "the files"}
        memory.last, memory.looked = first["last day"], first["looked for connections"]
        memory.beliefs = [b for b in lines if b.about != "the files"]
        memory.removed = {tuple(row) for row in pd.read_csv(folder / "removed.csv", dtype=str, keep_default_na=False).itertuples(index=False)}
        memory.on_paper = by_date(folder / "last-forecast.csv", "about", "by")
        here = {b.key for b in memory.beliefs}
        memory.removed |= {b.key for b in written if b.about != "the files" and b.key not in here and b.belief not in (IS, METHOD)}
        return memory


def think(files, memory, clock=None, look=None):
    """One run of the brains. It starts from what is remembered, and leaves the memory up to date."""
    tables, today = read(files, clock)
    data, memory.looks_like = Data(tables, today), {}
    memory.recall_kinds(data)
    first = min((t.dates[0] if isinstance(t, Grid) else t.rows[c].min()) for t in tables for c in t.columns("when"))
    if look is None:
        look = bool(memory.never_seen(data)) or memory.looked is None or today - first > GROWN * (memory.looked - first)
    if look:
        memory.learn(data, connect(data))
        memory.recall_kinds(data)
    if memory.last is not None and today > memory.last:
        memory.test(data)
        memory.recall_kinds(data)
    found = memory.found(data)
    ask = Forecaster(data, found, memory.hints(data), look)
    memory.remember(data, ask)
    return data, found, ask


def overlap(a, b):
    """Are two beliefs about the time of year the same one?"""
    if "highest" in a or "highest" in b:
        return "highest" in a and "highest" in b
    (a1, a2, _), (b1, b2, _) = spell(a), spell(b)
    days = lambda first, last: set(np.arange(first.dayofyear, last.dayofyear + 1 + 366 * (last < first)) % 366)
    return bool(days(a1, a2) & days(b1, b2))
