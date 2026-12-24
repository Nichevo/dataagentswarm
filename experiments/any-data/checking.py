"""Checks a story before anyone reads it: is it true to the files, and does it make sense?

The checker reads a line the way a person would. Everything a line claims has to be in its words, and every number in its words has
to be claimed. Then it works out each answer again from the rows in the files, with its own few lines of code. It never looks at the
totals that the storyteller used. The only things it takes from the results are what cannot be in the files: forecasts and beliefs.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from paper import Papers, by_date, file_name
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
        self.folder = Path(folder)
        self.forecast = Papers(Path(folder) / "forecast", "made_on")
        self.made_on = pd.Timestamp(pd.read_csv(Path(folder) / "numbers.csv").made_on.max())
        self.waits = pd.read_csv(Path(folder) / "waits.csv", parse_dates=["started", "promised", "ended", "expected"], dtype=dict(thing=str, row=str))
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
        problems = [] if self.made_on == self.today else ["the forecast was not made from these files"]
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
        return t, next(c for c in t.heads if c.replace("_", " ") == column)

    def names(self, t, column):
        """The different things in a column, such as every store."""
        return self.once("names", t.name, column, make=lambda: (t.names(column) if t.shape == "series" else t.rows[column].dropna()).unique())

    def called(self, t, column):
        """What a person may call each of those: "S1" or "store S1"."""
        def make():
            called = {}
            for v in self.names(t, column):
                for name in (v, f"{column.replace('_', ' ')} {v}"):
                    called.setdefault(name, set()).add(v)
            return called
        return self.once("called", t.name, column, make=make)

    def known(self, about):
        """What the file says about a number until today, as dates x things. Where it has no row for a thing, it says nothing."""
        def make():
            t, column = self.number(about)
            x = t.table(column)
            return x[(x.index <= self.today) & x.notna().any(axis=1).to_numpy()]
        return self.once("known", about, make=make)

    def who(self, about, place, members=()):
        """What a place such as "item 1001 in store S1" is about, as {column: things}."""
        t, _ = self.number(about)
        named = lambda x, c, part: self.called(x, c).get(part, set())
        found = {}
        if group := re.match(r"the group of (\d+) (.*?) with (.*)", place):
            column = next(c for c in t.columns("thing") if plural(c) == group[2])
            few = re.sub(r" and \d+ more$", "", group[3]).replace(" and ", ", ").split(", ")
            if int(group[1]) != len(members) or not set(few) <= set(members):
                raise ValueError("not the same group")
            return {column: set(members)}
        if few := re.match(r"the (smallest|biggest) (\d+) (.*)$", place):
            column, x = next(c for c in t.columns("thing") if plural(c) == few[3]), self.known(about)
            size = x[x.index > self.today - pd.Timedelta(days=364)].sum().groupby(t.names(column)).sum().sort_values()
            return {column: set(size.head(int(few[2])).index if few[1] == "smallest" else size.tail(int(few[2])).index)}
        for part in place.split(" in ") if place else []:
            column = next((c for c in t.columns("thing") if named(t, c, part)), None)
            if column:
                found[column] = named(t, column, part)
                continue
            for facts in [f for f in self.tables.values() if f.shape == "facts"]:       # a family, say: who is in it?
                for c in [c for c in facts.columns("thing") if named(facts, c, part)]:
                    key = next(x for x in facts.columns("thing") if facts.rows[x].is_unique)
                    column = next(k for k in t.columns("thing") if set(self.names(t, k)) & set(facts.rows[key]))
                    found[column] = set(facts.rows.loc[facts.rows[c].isin(named(facts, c, part)), key])
        if len(found) != len(place.split(" in ")) * bool(place):
            raise ValueError("no such place")
        return found

    def there(self, about, place="", members=()):
        """Which of the things in the file belong to a place."""
        t, _ = self.number(about)
        use = np.ones(len(t.things), bool)
        for c, some in self.who(about, place, members).items():
            codes, names = self.once("codes", t.name, c, make=lambda: pd.factorize(t.names(c)))
            at = names.get_indexer(list(some))
            use &= np.isin(codes, at[at >= 0])
        return use

    def real(self, about, place="", members=()):
        """What happened, in total for each date. Where the file has no row for a place, nothing happened there, unless it is a level."""
        total = self.known(about).loc[:, self.there(about, place, members)].sum(axis=1, min_count=1)
        return total.dropna() if self.is_level(about) else total.fillna(0)

    def on_paper(self, about):
        """All that was forecast for a number, today and on earlier days."""
        t, column = self.number(about)
        return self.forecast[f"{t.name}.{column}"]

    def days(self, about):
        """The days on which it was forecast."""
        return sorted(self.on_paper(about).index.unique("made_on"))

    def told(self, about, made_on):
        """What was forecast on a day, as dates x things, with the things in the same order as in the file."""
        def make():
            t, _ = self.number(about)
            if made_on not in self.days(about):
                return pd.DataFrame(columns=t.things)
            lines = self.on_paper(about).xs(made_on, level="made_on").dropna(how="all", axis=1)
            return lines.reindex([", ".join(x) if isinstance(x, tuple) else str(x) for x in t.things]).T.set_axis(t.things, axis=1)
        return self.once("told", about, made_on, make=make)

    def said(self, about, made_on, place="", members=()):
        """The same, in total for each date."""
        return self.told(about, made_on).loc[:, self.there(about, place, members)].sum(axis=1)

    def is_level(self, about):
        """What the brains believe, or what you made of it. They have no opinion about a plan, which is an amount."""
        def make():
            t, column = self.number(about)
            beliefs = self.beliefs[(self.beliefs.about == f"{t.name}.{column}") & (self.beliefs.belief == "is")]
            return any((b.yours or b.details) == "a level" for b in beliefs.itertuples())
        return self.once("is a level", about, make=make)

    def total(self, claim, words):
        """The total over some weeks, or the average if it is a level."""
        if not self.is_level(claim.about):                      # then every thing can be added up by itself once, and a place is the sum of its things
            each = self.once("each", claim.about, words, make=lambda: self.weeks(self.told(claim.about, self.today), self.known(claim.about), words).sum().to_numpy())
            return each[self.there(claim.about, claim.place, claim.members)].sum()
        return self.weeks(self.said(claim.about, self.today, claim.place, claim.members), self.real(claim.about, claim.place, claim.members), words).mean()

    def weeks(self, ahead, real, words):
        """The part of what is ahead, or of what happened, that the words are about."""
        many, months = int((re.search(r"\d+", words) or [len(ahead)])[0]), "month" in words
        if "next" in words:
            if months and len(ahead) != many:
                raise ValueError("another number of months")
            return ahead if months else ahead[ahead.index <= self.today + pd.Timedelta(days=7 * many)]
        if "last year" in words:
            return real.reindex(ahead.index - (pd.DateOffset(years=1) if months else pd.Timedelta(days=364)))
        return real.tail(many) if months else real[real.index > self.today - pd.Timedelta(days=7 * many)]

    def off(self, claim, together):
        """How far off the earlier forecasts were, over blocks of four weeks. A level has to be right on every date in the first four weeks."""
        misses, level, use = [], self.is_level(claim.about), self.there(claim.about, claim.place, claim.members)
        for day in [day for day in self.days(claim.about) if day != self.today]:
            said = self.told(claim.about, day).loc[:, use]
            if said.empty:
                continue
            real = self.known(claim.about).loc[:, use].reindex(said.index)
            step = pd.Series(said.index).diff().median().days if len(said) > 1 else 28
            size = max(round(28 / step), 1)                     # dates in four weeks
            said, real = said.to_numpy(float), real.to_numpy(float)
            if together:
                missing = np.isnan(real).all(axis=1) if level else np.zeros(len(real), bool)
                said, real = np.nansum(said, axis=1)[:, None], np.where(missing, np.nan, np.nansum(real, axis=1))[:, None]
            if level:
                said, real = said[:size], real[:size]
            elif step < 28:
                said, real = (np.add.reduceat(np.nan_to_num(x), np.arange(0, len(x), size), axis=0) for x in (said, real))
            misses.append(np.nansum(np.abs(said - real)) / np.nansum(np.abs(real)))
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

    def from_above(self, source):
        """The numbers from above in a file that end after today, as periods x groups, with the first and the last day of each period, and which list says what is in each group."""
        name, column = source.split(".", 1)
        t = self.tables[name]
        x = t.table(column).dropna(how="all")
        months = round(t.step / 30.44)
        if months and x.index.is_month_end.all():
            x.index = x.index - pd.offsets.MonthBegin(1) - pd.DateOffset(months=months - 1)
        last = x.index + (pd.DateOffset(months=months) if months else pd.Timedelta(days=round(t.step))) - pd.Timedelta(days=1)
        return x[last > self.today], x.index[last > self.today], last[last > self.today], t

    def each_day(self, about, first, last):
        """What happened to each thing from one day to another. A week that is only partly in between counts for that part."""
        x = self.known(about)
        step = pd.Series(x.index).diff().median().days
        long = pd.Series(x.index).diff().shift(-1).dt.days.fillna(step).clip(upper=max(step, 31)).to_numpy()
        ends = x.index + pd.to_timedelta(long - 1, unit="D")
        inside = (ends.where(ends < last, last) - x.index.where(x.index > first, first)).days.to_numpy() + 1
        return np.clip(inside, 0, None) / long @ np.nan_to_num(x.to_numpy(float))

    def asked_for(self, claim):
        x, first, last, _ = self.from_above(claim.members[0])
        day = r"\d{1,2} \w{3} \d{4}"
        a, b = (pd.Timestamp(d) for d in claim.when.split(" to ")) if re.fullmatch(f"{day} to {day}", claim.when) else (pd.Timestamp(int(y), m, d) for y, (m, d) in zip((claim.when[:4], claim.when[-4:]), ((1, 1), (12, 31))))
        use = (first >= a) & (last <= b)
        year = pd.DateOffset(years=1)
        if claim.than == "the last 12 months":
            before = self.each_day(claim.about, self.today - pd.Timedelta(days=363), self.today).sum() / 364 * ((last - first).days.to_numpy() + 1)[use].sum()
        elif (last[use] - year).max() <= self.today:
            before = sum(self.each_day(claim.about, c - year, d - year).sum() for c, d in zip(first[use], last[use]))
        else:
            return f"{claim.than} is not over yet"
        size = x[use].sum().sum() / before - 1
        if claim.says == "about the same":
            return None if abs(size) <= SAME + ROUND else f"it is {100 * size:+.0f}%, not about the same"
        return None if abs(size - percent(claim.says)) <= ROUND else f"it is {100 * size:+.0f}%"

    def shared_out(self, claim):
        """Do all shares together make the number from above, for each group? What came already since the first day of it counts too."""
        x, first, last, t = self.from_above(claim.members[0])
        t_, column = self.number(claim.about)
        shares = by_date(self.folder / "shared" / file_name(f"{t_.name}.{column}"))
        if len(shares) != int(claim.says.split()[0]):
            return f"it is shared out over {len(shares)}"
        wide, groups = self.known(claim.about), []
        for c in t.columns("thing"):
            asked = set(self.names(t, c))
            found = next((dict(zip(o.rows[key], o.rows[fact])) for o in self.tables.values() if o.shape == "facts" for key in o.columns("thing") for fact in o.columns("thing")
                          if fact != key and o.rows[key].is_unique and len(asked & set(o.rows[fact])) >= .8 * len(asked) and any(len(set(self.names(t_, k)) & set(o.rows[key])) > 1 for k in t_.columns("thing"))), None)
            here = [wide.columns.get_level_values(k) for k in range(wide.columns.nlevels)]
            names = next((h for h in here if len(asked & set(h)) >= .8 * len(asked)), None)
            groups.append(names if names is not None else next(h for h in here if len(set(h) & set(found)) > 1).map(found))
        came = sum(self.each_day(claim.about, a, min(b, self.today)) for a, b in zip(first, last))
        did = shares.reindex([", ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in wide.columns]).sum(axis=1).to_numpy() + came
        by = list(zip(*groups)) if groups else ["all"] * len(did)
        did = pd.Series(did).groupby(pd.Series(by)).sum()
        asked = x.sum().set_axis([c if isinstance(c, tuple) else (c,) for c in x.columns] if groups else ["all"])
        off = (did.reindex(asked.index).fillna(0) - asked).abs()
        return f"the shares of {off.idxmax()} do not add up" if (off > 1.5 + .001 * asked.abs()).any() else None

    def biggest_change(self, claim):
        t, _ = self.number(claim.about)
        others = []
        if not claim.members:
            for c, names in [(c, self.names(x, c)) for x in (t, *self.tables.values()) if x is t or x.shape == "facts" for c in x.columns("thing")]:
                if any(claim.place in (v, f"{c.replace('_', ' ')} {v}") for v in names):
                    others = [v if v.startswith(c.replace("_", " ")) else f"{c.replace('_', ' ')} {v}" for v in names]
                    break
        size = lambda place: self.total(other := type(claim)("change", "", claim.about, place, claim.when, claim.than, claim.members), claim.when) / self.total(other, claim.than) - 1
        if bigger := [p for p in others if p != claim.place and np.inf > abs(size(p)) > abs(size(claim.place)) + ROUND]:
            return f"{bigger[0]} changes more"
        return self.change(claim)

    def empty(self, claim):
        """What should be empty within the next weeks, that is not empty now. Returns the date for each, and how many there are in all."""
        (t, _), real = self.number(claim.about), self.known(claim.about)
        real = real[real.index > self.today - pd.Timedelta(days=546)]
        usual, last = real.mean().to_numpy(), real.iloc[-1].to_numpy()
        ahead = self.told(claim.about, self.today)
        ahead = ahead[ahead.index <= self.today + pd.Timedelta(days=7 * int(re.search(r"\d+", claim.when)[0]))]
        empty = (ahead.to_numpy() <= .02 * usual) & (last > .02 * usual)
        dates = pd.Series(ahead.index[empty.argmax(axis=0)], t.things.set_names(t.columns("thing")))
        return dates[empty.any(axis=0)], (~np.isnan(usual)).sum()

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
        def make():
            t = self.tables[claim.about]
            when = t.columns("when")
            first, *_, last = sorted(when, key=lambda c: (t.rows[c] - t.rows[when[0]]).mean())
            code = next((c for c in t.rows if t.kind[c] == "ignore" and t.rows[c].is_unique), None)
            rows = pd.DataFrame(dict(row=t.rows[code] if code else t.rows.index + 1, promised=t.rows[t.columns("ahead")[0]], ended=t.rows[last], started=t.rows[first]))
            return rows, rows[rows.ended.isna()].astype(dict(row=str)).merge(self.waits[self.waits.file == claim.about][["row", "expected"]], on="row")
        return self.once("open", claim.about, make=make)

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
            x = self.tables[file]
            use = np.ones(len(x.things), bool)
            for c, things in self.who(claim.about, claim.place, claim.members).items():
                if same := [k for k in x.columns("thing") if set(x.names(k)[use]) & things]:
                    use &= x.names(same[0]).isin(list(things))
            level = x.table(name).loc[:, use].mean(axis=1)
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
        have = self.known(level)
        for things in self.who(claim.about, claim.place).values():
            for i in range(have.columns.nlevels):               # the same things may be under another heading there
                if (same := have.columns.get_level_values(i).isin(list(things))).any():
                    have = have.loc[:, same]
        have = have[have.notna().any(axis=1)].fillna(0)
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
        known = {v for c in source.columns("thing") for v in self.names(source, c)}
        if who and not set(who[next(iter(who))]) & known:       # through a list of what goes with what
            column, things = next(iter(who.items()))
            for x in links:
                a = next((c for c in x.columns("thing") if set(x.rows[c]) & things), None)
                b = next((c for c in x.columns("thing") if c != a), None)
                if a and set(x.rows[b]) & known:
                    others = set(x.rows.loc[x.rows[a].isin(things), b])
                    key = next(c for c in source.columns("thing") if set(self.names(source, c)) & others)
                    size = self.around(self.known(other).loc[:, source.names(key).isin(list(others))].sum(axis=1), claim.when)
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
