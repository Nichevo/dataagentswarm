"""Checks a story before anyone reads it: is it true to the files, and does it make sense?

The checker reads a line the way a person would. Everything a line claims has to be in its words, and every number in its words has
to be claimed. Then it works out each answer again from the rows in the files, with its own few lines of code. It never looks at the
totals that the storyteller used. The only things it takes from the results are what cannot be in the files: forecasts and beliefs.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from remembering import Belief
from telling import days, in_words, plural

ROUND = .0055                                   # how far a percentage in words may be from the real one
SAME = .03


def percent(says):
    """ "about 9% lower" becomes -0.09."""
    size = float(re.search(r"([\d.]+)%", says)[1]) / 100
    return -size if re.search("lower|less|down", says) else size


class Checker:
    def __init__(self, tables, today, folder):
        """`tables` are the files as they were read, with nothing worked out yet."""
        self.tables, self.today = {t.name: t for t in tables}, today
        read = lambda name, *dates: pd.read_csv(Path(folder) / f"{name}.csv", parse_dates=list(dates), dtype=dict(thing=str, row=str))
        self.forecast, self.waits = read("forecast", "date", "made_on"), read("waits", "started", "promised", "ended", "expected")
        self.beliefs = pd.read_csv(Path(folder) / "memory.csv", dtype=str, keep_default_na=False)
        self.ready = {}

    def once(self, *name, make):
        """Rows that are needed for many claims are only looked up once."""
        if name not in self.ready:
            self.ready[name] = make()
        return self.ready[name]

    # Reading a line

    def check(self, line):
        """What is wrong with this line. An empty list means that nothing is."""
        text, left = line.text.lower(), line.text.lower()
        for claim in line.claims:
            for words in filter(None, (claim.says, claim.about, claim.place, claim.when, claim.than)):
                if words.lower() not in text:
                    return [f'it claims something about "{words}", but does not say so']
        for words in sorted({w.lower() for c in line.claims for w in (c.says, c.about, c.place, c.when, c.than) if w}, key=len, reverse=True):
            left = left.replace(words, " ")
        if re.search(r"\d", left):
            return [f'the number {re.search(r"[0-9][0-9.,%]*", left)[0]} does not come from anywhere']
        problems = [] if self.forecast.made_on.max() == self.today else ["the forecast was not made from these files"]
        for claim in line.claims:
            try:
                problem = getattr(self, claim.asks.replace(" ", "_"))(claim)
            except (KeyError, ValueError, IndexError, TypeError, StopIteration) as error:
                problem = f'"{claim.says}" cannot be checked ({type(error).__name__})'
            problems += [problem] if problem else []
        return problems

    def check_page(self, lines):
        """Lines that are fine by themselves can still contradict or repeat each other. Returns what is wrong with each line that has to go."""
        said, wrong = {}, {}
        for i, line in enumerate(lines):
            for c in line.claims:
                topic = c.asks.replace("biggest ", ""), c.about, c.place, c.when, c.than
                if topic in said and said[topic] != c.says:
                    wrong[i] = f'"{c.says}" contradicts "{said[topic]}" further up'
                said.setdefault(topic, c.says)
            if line.text in [other.text for other in lines[:i]]:
                wrong[i] = "it is on the page twice"
        return wrong

    # Finding the rows

    def number(self, about):
        """ "stock (on hand)" is the column on_hand in the file stock."""
        file, column = re.fullmatch(r"(.*?)(?: \((.*)\))?", about).groups()
        t, column = self.tables[file], column or file
        return t, next(c for c in t.rows if c.replace("_", " ") == column)

    def who(self, about, place, members=()):
        """What a place such as "item 1001 in store S1" is about, as {column: things}."""
        t, number = self.number(about)
        there = lambda x, c: self.once("things", x.name, c, make=lambda: x.rows[c].dropna().unique())
        named = lambda x, c, part: {v for v in there(x, c) if part in (v, f"{c.replace('_', ' ')} {v}")}
        found = {}
        if group := re.match(r"the group of (\d+) (.*?) with (.*)", place):
            column = next(c for c in t.columns("thing") if plural(c) == group[2])
            few = re.sub(r" and \d+ more$", "", group[3]).replace(" and ", ", ").split(", ")
            if int(group[1]) != len(members) or not set(few) <= set(members):
                raise ValueError("not the same group")
            return {column: set(members)}
        if few := re.match(r"the (smallest|biggest) (\d+) (.*)$", place):
            column = next(c for c in t.columns("thing") if plural(c) == few[3])
            when = t.columns("when")[0]
            size = t.rows[(t.rows[when] > self.today - pd.Timedelta(days=364)) & (t.rows[when] <= self.today)].groupby(column)[number].sum().sort_values()
            return {column: set(size.head(int(few[2])).index if few[1] == "smallest" else size.tail(int(few[2])).index)}
        for part in place.split(" in ") if place else []:
            column = next((c for c in t.columns("thing") if named(t, c, part)), None)
            if column:
                found[column] = named(t, column, part)
                continue
            for facts in [f for f in self.tables.values() if f.shape == "facts"]:       # a family, say: who is in it?
                for c in [c for c in facts.columns("thing") if named(facts, c, part)]:
                    key = next(x for x in facts.columns("thing") if facts.rows[x].is_unique)
                    column = next(k for k in t.columns("thing") if set(there(t, k)) & set(facts.rows[key]))
                    found[column] = set(facts.rows.loc[facts.rows[c].isin(named(facts, c, part)), key])
        if len(found) != len(place.split(" in ")) * bool(place):
            raise ValueError("no such place")
        return found

    def real(self, about, place="", members=(), by=False):
        """What happened, in total for each date. With `by`, for each date and each combination of things.
        Where the file has no row for a place, nothing happened there, unless it is a level."""
        t, column = self.number(about)
        when, things = t.columns("when")[0], t.columns("thing")

        def rows():
            some = t.rows[t.rows[column].notna() & (t.rows[when] <= self.today)]
            return some, pd.DatetimeIndex(some[when].unique()).sort_values(), {c: pd.factorize(some[c]) for c in things}
        rows, dates, codes = self.once("rows", about, make=rows)
        who = self.who(about, place, members)
        if by:                                                  # everything apart is a large table, so it is made once, and the right part of it is taken
            total = self.once("each", about, make=lambda: rows.groupby([when] + things)[column].sum())
            for c, some in who.items():
                total = total[total.index.get_level_values(c).isin(some)]
            return total
        mine = np.ones(len(rows), bool)
        for c, some in who.items():
            code, names = codes[c]
            mine &= np.append(names.isin(list(some)), False)[code]
        total = (rows[mine] if who else rows).groupby(when)[column].sum()
        return total if self.is_level(about) else total.reindex(dates, fill_value=0)

    def said(self, about, made_on, place="", members=(), by=False):
        """What was forecast on a day, in the same way."""
        t, column = self.number(about)
        things = t.columns("thing")

        def rows():
            some = self.forecast[(self.forecast.about == f"{t.name}.{column}") & (self.forecast.made_on == made_on)]
            code, names = pd.factorize(some.thing)              # each name is only taken apart once
            parts = pd.Series(names).str.split(", ")
            return some.assign(**{c: parts.str[i].to_numpy()[code] for i, c in enumerate(things)})
        rows = self.once("said", about, made_on, make=rows)
        for c, some in self.who(about, place, members).items():
            rows = rows[rows[c].isin(some)]
        return rows.groupby(["date"] + (things if by else [])).forecast.sum()

    def is_level(self, about):
        """What the brains believe, or what you made of it. They have no opinion about a plan, which is an amount."""
        t, column = self.number(about)
        beliefs = self.beliefs[(self.beliefs.about == f"{t.name}.{column}") & (self.beliefs.belief == "is")]
        return any((b.yours or b.details) == "a level" for b in beliefs.itertuples())

    def total(self, claim, words):
        """The total over some weeks, or the average if it is a level."""
        ahead, real = self.said(claim.about, self.today, claim.place, claim.members), self.real(claim.about, claim.place, claim.members)
        many, months = int((re.search(r"\d+", words) or [len(ahead)])[0]), "month" in words
        if "next" in words:
            part = ahead if months else ahead[ahead.index <= self.today + pd.Timedelta(days=7 * many)]
            if months and len(ahead) != many:
                raise ValueError("another number of months")
        elif "last year" in words:
            part = real.reindex(ahead.index - (pd.DateOffset(years=1) if months else pd.Timedelta(days=364)))
        else:
            part = real.tail(many) if months else real[real.index > self.today - pd.Timedelta(days=7 * many)]
        return part.mean() if self.is_level(claim.about) else part.sum()

    def off(self, claim, together):
        """How far off the earlier forecasts were, over blocks of four weeks. A level has to be right on every date in the first four weeks."""
        misses, level = [], self.is_level(claim.about)
        real = self.real(claim.about, claim.place, claim.members, by=not together)
        for day in sorted(set(self.forecast.made_on) - {self.today}):
            said = self.said(claim.about, day, claim.place, claim.members, by=not together)
            if said.empty:
                continue
            pair = pd.DataFrame(dict(said=said, real=real.reindex(said.index)))
            dates = pd.DatetimeIndex(pair.index.get_level_values(0))
            step = pd.Series(dates.unique()).diff().median().days if dates.nunique() > 1 else 28
            block = dates.unique().get_indexer(dates) // max(round(28 / step), 1)
            if level:
                pair = pair[block == 0]
            elif step < 28:
                pair = pair.groupby([block, *([] if together else [pair.index.get_level_values(i) for i in range(1, pair.index.nlevels)])]).sum()
            misses.append((pair.said - pair.real).abs().sum() / pair.real.abs().sum())
        return np.mean(misses)

    # One question each. The answer is what is wrong, or nothing

    def change(self, claim):
        size, sure = self.total(claim, claim.when) / self.total(claim, claim.than) - 1, self.off(claim, together=True)
        sure = 0 if np.isnan(sure) else sure
        if claim.says == "about the same":
            return None if abs(size) <= max(SAME, sure) + ROUND else f"it is {100 * size:+.0f}%, not about the same"
        if abs(size - percent(claim.says)) > ROUND:
            return f'it is {100 * size:+.0f}%, not "{claim.says}"'
        return f"{100 * size:+.0f}% is too small to be sure of, as this is usually off by {100 * sure:.0f}%" if abs(size) < sure - ROUND else None

    def biggest_change(self, claim):
        t, _ = self.number(claim.about)
        others = []
        if not claim.members:
            for c, rows in [(c, x.rows) for x in (t, *self.tables.values()) if x is t or x.shape == "facts" for c in x.columns("thing")]:
                if any(claim.place in (v, f"{c.replace('_', ' ')} {v}") for v in rows[c].unique()):
                    others = [v if v.startswith(c.replace("_", " ")) else f"{c.replace('_', ' ')} {v}" for v in rows[c].dropna().unique()]
                    break
        size = lambda place: self.total(other := type(claim)("change", "", claim.about, place, claim.when, claim.than, claim.members), claim.when) / self.total(other, claim.than) - 1
        if bigger := [p for p in others if p != claim.place and np.inf > abs(size(p)) > abs(size(claim.place)) + ROUND]:
            return f"{bigger[0]} changes more"
        return self.change(claim)

    def empty(self, claim):
        """What should be empty within the next weeks, that is not empty now. Returns the date for each, and how many there are in all."""
        real = self.real(claim.about, by=True)
        real = real[real.index.get_level_values(0) > self.today - pd.Timedelta(days=546)]
        names = list(range(1, real.index.nlevels))
        usual, last = real.groupby(level=names).mean(), real[real.index.get_level_values(0) == real.index.get_level_values(0).max()].droplevel(0)
        ahead = self.said(claim.about, self.today, by=True)
        ahead = ahead[ahead.index.get_level_values(0) <= self.today + pd.Timedelta(days=7 * int(re.search(r"\d+", claim.when)[0]))]
        key = lambda s: s.index.droplevel(0) if s.index.nlevels > 2 else s.index.get_level_values(1)
        empty = ahead[(ahead <= .02 * usual.reindex(key(ahead)).to_numpy()) & (last.reindex(key(ahead)).to_numpy() > .02 * usual.reindex(key(ahead)).to_numpy())]
        return empty.reset_index().iloc[:, :-1].groupby(list(ahead.index.names[1:])).date.min(), len(usual)

    def run_out(self, claim):
        dates, all_ = self.empty(claim)
        return None if claim.says.startswith(f"{len(dates)} of the {all_} ") else f"{len(dates)} of {all_} should run out"

    def first_to_run_out(self, claim):
        dates, _ = self.empty(claim)
        t, _ = self.number(claim.about)
        who = self.who(claim.about, claim.place)
        mine = [d for key, d in dates.items() if all(v in who[c] for c, v in zip(dates.index.names, key if isinstance(key, tuple) else (key,)))]
        if not mine or mine[0] != dates.min():
            return "it is not the first to run out"
        return None if claim.says.endswith(f"{mine[0].day} {mine[0]:%b %Y}") else f"it should run out in the week of {mine[0].day} {mine[0]:%b %Y}"

    def open_rows(self, claim):
        """What has not ended, with the promised date from the file and the expected one from the forecast."""
        t = self.tables[claim.about]
        when = t.columns("when")
        last = max(when, key=lambda c: (t.rows[c] - t.rows[when[0]]).mean())
        code = next((c for c in t.rows if t.kind[c] == "ignore" and t.rows[c].is_unique), None)
        rows = pd.DataFrame(dict(row=(t.rows[code] if code else t.rows.index + 1).astype(str), promised=t.rows[t.columns("ahead")[0]], ended=t.rows[last], started=t.rows[min(when, key=lambda c: (t.rows[c] - t.rows[when[0]]).mean())]))
        return rows, rows[rows.ended.isna()].merge(self.waits[self.waits.file == claim.about][["row", "expected"]], on="row")

    def late(self, claim):
        _, open_ = self.open_rows(claim)
        many = (open_.expected > open_.promised).sum()
        return None if claim.says == f"{many} of the {len(open_)}" else f"{many} of {len(open_)} should be late"

    def latest(self, claim):
        _, open_ = self.open_rows(claim)
        by = (open_.expected - open_.promised).dt.days
        return None if open_.row[by.idxmax()] == claim.place and claim.says == f"about {days(by.max())} late" else f"the latest is {open_.row[by.idxmax()]}, by {by.max()} days"

    def usually_late(self, claim):
        rows, _ = self.open_rows(claim)
        rows = rows[rows.started > self.today - pd.Timedelta(days=364)]
        by = (rows.ended - rows.promised).dt.days.mean()
        return None if claim.says == f"{days(abs(by))} {'late' if by > 0 else 'early'} on average" else f"they were {by:+.1f} days late on average"

    def dates(self, when):
        """ "the 3 weeks from 20 Apr 2026" starts on that day and lasts 21 days."""
        many, unit, day = re.fullmatch(r"(?:the )?(?:(\d+) )?(?:(day|week|month)s? (?:from|of) )?(\d+ \w{3} \d{4})", when).groups()
        return pd.to_datetime(day, format="%d %b %Y"), pd.Timedelta(days=int(many or 1) * dict(day=1, week=7, month=30)[unit or "day"])

    def around(self, real, when, back=0):
        """How far these dates were from the ones around them, on the same days of the week: a rough look of its own."""
        first, long = self.dates(when)
        first = first - pd.Timedelta(days=back)
        inside = (real.index >= first) & (real.index < first + long)
        step = pd.Series(real.index).diff().median()
        near = (abs(real.index - first) <= max(pd.Timedelta(days=42), 4 * step) + long) & ~inside
        if not inside.any() or near.sum() < 4:
            raise ValueError("nothing to compare with")
        daily = step < pd.Timedelta(days=2)
        usual = real[near].groupby(real.index[near].dayofweek).median() if daily else pd.Series(real[near].median(), range(7))
        if not (usual := usual.reindex(real.index[inside].dayofweek).sum()):
            raise ValueError("nothing to compare with")
        return real[inside].sum() / usual - 1

    def without_influences(self, claim):
        """What happened, had the outside influences been as usual. How strong they are is a belief. When they were there is in the files."""
        real, (t, column) = self.real(claim.about, claim.place, claim.members), self.number(claim.about)
        for b in self.beliefs[(self.beliefs.about == f"{t.name}.{column}") & (self.beliefs.belief == "moved by")].itertuples():
            driver, slope = re.fullmatch(r"(.*): 1 more is (.*)%", b.yours or b.details).groups()
            file, _, name = driver.partition(".")
            x, rows = self.tables[file], self.tables[file].rows
            for c, things in self.who(claim.about, claim.place, claim.members).items():
                if same := [k for k in x.columns("thing") if set(rows[k]) & things]:
                    rows = rows[rows[same[0]].isin(things)]
            level = rows.groupby(x.columns("when")[0])[name].mean()
            at = level.reindex(real.index, method="ffill")
            real = real / (1 + float(slope) / 100 * (at - level[level.index <= self.today].mean())).clip(lower=.2).fillna(1)
        return real

    def odd(self, claim):
        """What to expect is a matter of opinion, so the size only has to be of the same order. The direction has to be right."""
        mine = self.around(self.without_influences(claim), claim.when)
        if claim.says.startswith("well "):
            return None if abs(mine) > .05 and (mine > 0) == ("above" in claim.says) else f"next to the dates around it, it was {100 * mine:+.0f}%"
        size = percent(claim.says)
        if size < -1:
            return "nothing can be more than 100% lower"
        return None if np.sign(size) == np.sign(mine) and .6 * abs(size) < abs(mine) < 1.6 * abs(size) else f"next to the dates around it, it was {100 * mine:+.0f}%"

    def fed_by(self, claim):
        """The levels that this number is taken out of, by what is believed."""
        t, column = self.number(claim.about)
        for b in self.beliefs[self.beliefs.belief == "in and out"].itertuples():
            if f"{t.name}.{column}" in (b.yours or b.details).split("; out: ")[1]:
                file, _, level = b.about.partition(".")
                yield f"{file} ({level.replace('_', ' ')})"

    def was_empty(self, level, claim):
        """Was more of this level empty at that time than usual?"""
        have = self.real(level, by=True)
        for things in self.who(claim.about, claim.place).values():
            for i in range(1, have.index.nlevels):              # the same things may be under another heading there
                if (same := have.index.get_level_values(i).isin(things)).any():
                    have = have[same]
        have = have.unstack(list(range(1, have.index.nlevels))).fillna(0) if have.index.nlevels > 1 else have.to_frame()
        empty = (have <= .02 * have.mean()).mean(axis=1)
        (first, long), step = self.dates(claim.when), pd.Series(have.index).diff().median()
        then = empty[(empty.index >= first - step) & (empty.index < first + long)]
        return then.mean() > max(.1, min(2 * empty.mean(), .5))

    def ran_out(self, claim):
        level = claim.says.removesuffix(" had run out")
        if level not in self.fed_by(claim):
            return f"{level} is not where it comes from"
        return None if self.was_empty(level, claim) else f"{level} had not run out"

    def as_unusual(self, claim):
        """Was the number it follows, or its plan, high or low at the same time?"""
        other, way = re.fullmatch(r"(.*\)) was (higher|lower) too", claim.says).groups()
        t, _ = self.number(claim.about)
        source, _ = self.number(other)
        who = self.who(claim.about, claim.place)
        links = [x for x in self.tables.values() if x.shape == "links"]
        if who and not set(who[next(iter(who))]) & {v for c in source.columns("thing") for v in source.rows[c]}:       # through a list of what goes with what
            column, things = next(iter(who.items()))
            for x in links:
                a = next((c for c in x.columns("thing") if set(x.rows[c]) & things), None)
                b = next((c for c in x.columns("thing") if c != a), None)
                if a and set(x.rows[b]) & {v for c in source.columns("thing") for v in source.rows[c]}:
                    others = set(x.rows.loc[x.rows[a].isin(things), b])
                    key = next(c for c in source.columns("thing") if set(source.rows[c]) & others)
                    when, value = source.columns("when")[0], next(c for c in source.rows if c.replace("_", " ") == re.search(r"\((.*)\)", other)[1])
                    size = self.around(source.rows[source.rows[key].isin(others)].groupby(when)[value].sum(), claim.when)
                    return None if (size > 0) == (way == "higher") and abs(size) > .03 else f"{other} was {100 * size:+.0f}% then"
        size = self.around(self.real(other, claim.place), claim.when)
        return None if (size > 0) == (way == "higher") and abs(size) > .03 else f"{other} was {100 * size:+.0f}% then"

    def every_year(self, claim):
        now, before = (self.around(self.real(claim.about, claim.place), claim.when, back) for back in (0, 364))
        return None if np.sign(now) == np.sign(before) and abs(before) > .3 * abs(now) else f"a year earlier it was {100 * before:+.0f}%"

    def not_explained(self, claim):
        if level := next((level for level in self.fed_by(claim) if self.was_empty(level, claim)), None):
            return f"{level} had run out"
        return None

    def off_one_by_one(self, claim):
        off = self.off(claim, together=False)
        return None if abs(off - percent(claim.says)) <= ROUND else f"one by one it is off by {100 * off:.0f}%"

    def off_together(self, claim):
        off = self.off(claim, together=True)
        return None if abs(off - percent(claim.says)) <= ROUND else f"together it is off by {100 * off:.0f}%"

    def believed(self, claim):
        """Has the brains' own score just crossed the line, and is this the belief it is about?"""
        rows = self.beliefs[(self.beliefs.about == claim.members[0]) & (self.beliefs.belief == claim.members[1]) & (self.beliefs.details == claim.members[2])]
        b = Belief(*rows.drop(columns="score").iloc[0])
        right = re.search("(y+|n+)$", b.tests)[0]
        now, before = b.score >= .5, Belief(b.about, b.belief, b.details, b.tests[:-1]).score >= .5
        fine = in_words(b) == claim.about and now != before and ("right" in claim.says) == now and (f" {len(right)} " in claim.says or len(right) == 1)
        return None if fine else f"its last tests are {b.tests[-6:]}"
