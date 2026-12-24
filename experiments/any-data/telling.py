"""Tells the story. This is a swarm of its own: it reads only the result files, and never changes a number.

Each small brain below knows one kind of line. It writes the sentence, and next to it what the sentence claims, so that the
checker can work it out again: see checking.py. A line may carry a simpler one, for when the checker does not agree with it.
If the checker does not agree with that one either, the line is left out, and the page says so.

Only a few lines make it to the top of the page. The rest is there for whoever wants more. What was already told last time,
and is still true, is not told again as if it was new.
"""
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from paper import Papers, by_date, file_name
from remembering import Belief

SAME = .03                                      # a change of less than 3% is not worth a sentence
EMPTY = .02                                     # a level has run out below 2% of its average
ROOT = {"planned": .1, "follows": .2, "every year": .5}             # what somebody planned, or what only follows from something else, is less of a surprise
FIRST = dict(out=1, late=2, target=3, change=4, odd=5, news=6, group=7)       # what comes first on the page
MOST = dict(out=1, late=1, target=1, change=2, odd=1, news=1, group=1)        # and how many lines of each kind go at the top
ENOUGH = 20                                     # lines of one kind. Nobody reads more, and each of them has to be checked


@dataclass(frozen=True)
class Claim:
    asks: str                                   # the question it answers: see checking.py
    says: str                                   # the words in the line that hold the answer, such as "about 9% higher"
    about: str                                  # what it is about, such as "sales (units)"
    place: str = ""                             # which part of it, such as "item 1001 in store S1". Everything, if empty
    when: str = ""                              # such as "the next 12 weeks"
    than: str = ""                              # such as "the last 12 weeks"
    members: tuple = ()                         # who is in a group that the brains found


@dataclass(frozen=True)
class Line:
    kind: str
    text: str
    claims: tuple
    weight: float = 0.                          # within one kind, the clearest comes first
    detail: dict = field(default_factory=dict, compare=False)
    instead: "Line" = None


# Words

def named(about):
    """ "stock.on_hand" becomes "stock (on hand)", and "requests.requests" just "requests"."""
    file, _, column = about.partition(".")
    return file if column == file else f"{file} ({column.replace('_', ' ')})"


def plural(word):
    word = word.replace("_", " ")
    return word if word.endswith("s") else word[:-1] + "ies" if word.endswith("y") else word + "s"


def one_of(column, value):
    """ "item 1001", but "family 1" and not "family family 1"."""
    column = column.replace("_", " ")
    return value if str(value).startswith(column) else f"{column} {value}"


def date(d):
    return f"{d.day} {d:%b %Y}"


def spell(first, last, every):
    """ "the week of 20 Apr 2026", or "the 3 weeks from 20 Apr 2026"."""
    many = round((last - first).days / dict(day=1, week=7, month=30.4)[every]) + 1
    return f"the {every} of {date(first)}" if many == 1 and every != "day" else date(first) if many == 1 else f"the {many} {every}s from {date(first)}"


def source_of(source):
    """ "targets.target" becomes "targets (target)". A file with years as headings has no name for its numbers."""
    return source.split(".(")[0] if ".(" in source else named(source)


def time_of(first, last):
    """ "2027", or "1 Jul 2026 to 30 Sep 2026"."""
    whole = (first.month, first.day, last.month, last.day) == (1, 1, 12, 31)
    return str(first.year) if whole and first.year == last.year else f"{first.year} and {last.year}" if whole and last.year == first.year + 1 else f"{date(first)} to {date(last)}"


def change(size):
    return "about the same" if abs(size) < SAME else f"about {100 * abs(size):.0f}% {'higher' if size > 0 else 'lower'}"


def a_list(words, most=3):
    words = list(map(str, words))
    more = f" and {len(words) - most} more" if len(words) > most + 1 else ""
    shown = words[:most] if more else words
    return ", ".join(shown) + more if more or len(shown) < 2 else ", ".join(shown[:-1]) + f" and {shown[-1]}"


def start(text):
    return text[0].upper() + text[1:]


def same_news(a, b):
    """The same words, and numbers that are about the same."""
    number = r"\d[\d.]*"
    if re.sub(number, "#", a) != re.sub(number, "#", b):
        return False
    return all(abs(float(x) - float(y)) <= max(3, .25 * float(x)) for x, y in zip(*([w.rstrip(".") for w in re.findall(number, text)] for text in (a, b))))


def days(many):
    return f"{many:.0f} day{'' if round(many) == 1 else 's'}"


def in_words(b):
    """What the brains believe, as a sentence without its first capital and its full stop."""
    about, says = named(b.about), b.says
    if b.belief == "is":
        return f"{about} is {'a level: a reading at one moment' if says == 'a level' else 'an amount: it adds up over time'}"
    if b.belief == "in and out":
        into, out = ([re.sub(r"^[\d.]+ x ", "", x) for x in part.split(": ")[1].split(", ") if x] for part in says.split("; ")[:2])
        say = lambda x: named(x.split(" at ")[0].split(" by ")[0]).replace("(count)", "").strip() + (f" that have {x.split(' at ')[1].replace('_', ' ')}" if " at " in x else "")
        return f"{about} goes up with {a_list(map(say, into))} and down with {a_list(map(say, out))}"
    if b.belief == "follows":
        source, link = re.match(r"(.*), through (.*) \(", says).groups()
        return f"{about} follows from {named(source)}, through the list in {link}"
    if b.belief == "planned by":
        return f"{about} follows the plan in {named(says)}"
    if b.belief == "moved by":
        return f"{about} goes {'up' if ' is +' in says else 'down'} when {named(says.split(': ')[0])} goes up"
    if b.belief == "time of year":
        return f"{about} is {says.split(':')[0]}" if says.startswith("highest") else f"{about} is unusual every year from {says.split(':')[0]}"
    return f"{named(b.about) if '.' in b.about else b.about}: {says}"


class Storyteller:
    def __init__(self, folder):
        read = lambda name, *dates: pd.read_csv(Path(folder) / f"{name}.csv", parse_dates=list(dates), keep_default_na=True, dtype=dict(thing=str, group=str, members=str, row=str, why=str, other=str))
        self.numbers, self.totals = read("numbers"), read("totals")
        self.history, self.forecast, self.real, self.said = Papers(Path(folder) / "history"), Papers(Path(folder) / "forecast", "made_on"), {}, {}
        self.odd, self.waits = read("odd", "first", "last"), read("waits", "started", "promised", "ended", "expected")
        self.folder, self.split = Path(folder), {}
        self.shared = read("shared", "first", "last")
        self.memory, self.questions = pd.read_csv(Path(folder) / "memory.csv", dtype=str, keep_default_na=False), read("questions")
        self.beliefs = [Belief(*row) for row in self.memory.drop(columns="score").itertuples(index=False) if row.about != "the files"]
        self.today, self.told_before = pd.Timestamp(self.numbers.made_on.max()), Path(folder) / "told.csv"

    def happened(self, about):
        """What happened to one number: things x dates."""
        if about not in self.real:
            self.real[about] = self.history[about].dropna(how="all", axis=1)
        return self.real[about]

    def ahead(self, about):
        """What is forecast for it today."""
        if about not in self.said:
            self.said[about] = self.forecast[about].xs(self.today, level="made_on").dropna(how="all", axis=1)
        return self.said[about]

    def lines(self):
        """Every line there is to tell, in the order of the page."""
        lines = [line for brain in (self.runs_out, self.late, self.targets, self.changes, self.oddities, self.news, self.groups) for line in brain()]
        lines, count, kept = sorted(lines, key=lambda line: (FIRST[line.kind], -line.weight)), Counter(), []
        for line in lines:
            count[line.kind] += 1
            if count[line.kind] <= ENOUGH:
                kept.append(line)
        self.more = len(lines) - len(kept)
        return kept

    def tell(self, checker):
        """Takes every line past the checker. Returns the lines for the top of the page, the others, those already told last time, and what was left out and why."""
        fine, left_out = [], []
        for line in self.lines():
            tried = line
            while tried and (problems := checker.check(tried)):
                tried = tried.instead
            if tried:
                fine.append(tried)
            if tried is not line:
                left_out.append((line, checker.check(line), tried))
        wrong = checker.check_page(fine)
        left_out += [(line, [wrong[i]], None) for i, line in enumerate(fine) if i in wrong]
        fine = [line for i, line in enumerate(fine) if i not in wrong]

        before = pd.read_csv(self.told_before, dtype=str, keep_default_na=False) if self.told_before.exists() else pd.DataFrame(columns=["text"])
        old = [line for line in fine if any(same_news(line.text, text) for text in before.text)]
        top, rest = [], []
        for line in [line for line in fine if line not in old]:
            (top if sum(t.kind == line.kind for t in top) < MOST[line.kind] else rest).append(line)
        pd.DataFrame(dict(told=self.today, text=[line.text for line in fine])).to_csv(self.told_before, index=False)
        return top, rest, old, left_out

    def follows(self, about):
        """The numbers this one goes along with: what it follows from, and what goes in where this comes out."""
        sources = {re.split(r", through | at ", b.yours or b.details)[0] for b in self.memory[(self.memory.about == about) & (self.memory.belief == "follows")].itertuples()}
        for b in self.memory[self.memory.belief == "in and out"].itertuples():
            into, out = (b.yours or b.details).split("; ")[:2]
            sources |= {b.about} | {x for x in into[4:].split(", ") if x} if about in out[5:].split(", ") else set()
            sources |= {b.about} if about in into[4:].split(", ") else set()
        return sources

    def periods(self, n):
        """How to say the next and the last 12 weeks, and the same weeks a year ago."""
        many = f"{n.steps} months" if n.every == "month" else "12 weeks"
        return f"the next {many}", f"the last {many}", f"the same {many.split()[1]} last year"

    def place(self, level, row):
        """How to say which part of a number it is, and who is in it if it is a group that the brains found."""
        if level.startswith("group found in "):
            who, column = tuple(row.members.split("; ")), level.split()[-1]
            return (f"the group of {len(who)} {plural(column)} with {a_list(who)}", who) if len(who) > 1 else (one_of(column, who[0]), ())
        if level.startswith("size of "):
            return f"{row.group} {plural(level[8:])}", ()
        columns = [level.split(" of ")[0]] if " of " in level else level.split(", ")
        values = [row.group] if len(columns) == 1 else row.group.split(", ")
        return " in ".join(one_of(c, v) for c, v in reversed(list(zip(columns, values)))), ()

    # One kind of line each

    def needed_by(self, about):
        """How many other numbers are worked out from this one."""
        inside = lambda b: re.split(r", through | at |; |, |: ", b.yours or b.details)
        return sum(about in inside(b) for b in self.memory[self.memory.belief.isin(("follows", "in and out"))].itertuples())

    def changes(self):
        """What will be higher or lower than before, and where that is clearest. What other numbers depend on comes first.
        What only goes along with another number is not told again."""
        lines = {n.about: replace(line, weight=line.weight * (1 + self.needed_by(n.about))) for n in self.numbers.itertuples() if (line := self.change_of(n))}
        for about, line in sorted(lines.items(), key=lambda pair: -pair[1].weight):
            if not self.follows(about) & (set(lines) - {about}) or not any(self.told(other) == self.told(line) for name, other in lines.items() if name in self.follows(about)):
                yield line

    def told(self, line):
        """Only the direction: higher, lower or about the same."""
        return [c.says.split()[-1] for c in line.claims if c.asks == "change"]

    def change_of(self, n):
        rows = self.totals[self.totals.about == n.about]
        all_ = rows[rows.level == "everything"].iloc[0]
        next_, last, year = self.periods(n)
        sure = max(SAME, 0 if np.isnan(all_.misses_by) else all_.misses_by)
        parts, about = [], named(n.about)
        for than, before in ((last, all_["last"]), (year, all_.year_before)):
            if before > 0:
                parts.append((all_.next / before - 1, than))
        clear = [abs(size) for size, _ in parts if abs(size) > sure]
        if not clear or n.things != n.things:                                    # nothing new, or a number about nothing in particular
            return None
        say = lambda size: change(size if abs(size) > sure else 0)
        text = f"{start(about)} should be {say(parts[0][0])} in {next_} {'as' if say(parts[0][0]) == 'about the same' else 'than'} in {parts[0][1]}"
        claims = [Claim("change", say(parts[0][0]), about, "", next_, parts[0][1])]
        if len(parts) > 1:
            text += f", and {say(parts[1][0])} {'as' if say(parts[1][0]) == 'about the same' else 'than'} in {parts[1][1]}"
            claims.append(Claim("change", say(parts[1][0]), about, "", next_, parts[1][1]))
        simple = Line("change", text + ".", tuple(claims), max(clear), dict(about=n.about))
        return self.with_biggest(n, rows, simple, claims, next_, last) or simple

    def with_biggest(self, n, rows, line, claims, next_, last):
        """Adds where the change is biggest, for the simplest way to split the number that accounts for at least half of the differences."""
        fine = rows[rows.level == ", ".join(n.things.split(", "))]
        size = lambda r: (r.next / r["last"].where(r["last"] > 0) - 1)
        spread = np.average((size(fine).fillna(0) - np.average(size(fine).fillna(0), weights=fine["last"])) ** 2, weights=fine["last"]) if fine["last"].sum() else 0
        for level in sorted(set(rows.level) - {"everything", ", ".join(n.things.split(", "))}, key=lambda v: (rows.level == v).sum()):
            r = rows[(rows.level == level) & (rows["last"] > 0)]
            between = np.average((size(r) - np.average(size(r), weights=r["last"])) ** 2, weights=r["last"])
            if len(r) > 1 and spread and between > .5 * spread:
                top = r.loc[size(r).abs().idxmax()]
                total = rows[rows.level == "everything"].iloc[0]
                if abs(size(r)[top.name]) > max(2 * SAME, np.nan_to_num(top.misses_by)) and abs(size(r)[top.name] - total.next / total["last"] + 1) > 2 * SAME:
                    place, who = self.place(level, top)
                    single = rows[(rows.level == level.split()[-1]) & (rows["last"] > 0)]
                    if level.startswith("group found") and not who and size(single).abs().max() > abs(size(r)[top.name]):
                        continue                                # one thing alone has to change more than every other one
                    more = Claim("biggest change", change(size(r)[top.name]), claims[0].about, place, next_, last, who)
                    return replace(line, text=f"{line.text} The biggest change is in {place}: {more.says} than in {last}.", claims=(*line.claims, more), instead=line, detail=line.detail | dict(level=level, group=top.group))
        return None

    def runs_out(self):
        """What should be empty within four weeks, how many, and which one first."""
        for n in self.numbers[self.numbers.kind == "a level"].itertuples():
            real, ahead = self.happened(n.about), self.ahead(n.about)
            usual, now = real.mean(axis=1), real.iloc[:, -1]
            ahead = ahead.loc[:, ahead.columns <= self.today + pd.Timedelta(days=28)]
            line = usual.reindex(ahead.index) * EMPTY
            out = (ahead.le(line, axis=0) & now.reindex(ahead.index).gt(line).to_numpy()[:, None]).stack()
            empty = out[out].rename_axis(["thing", "date"]).reset_index()[["thing", "date"]]
            if n.things != n.things or empty.empty or usual.min() < 0:
                continue
            first = empty.sort_values(["date", "thing"]).iloc[0]
            many, about, when = empty.thing.nunique(), named(n.about), "the next 4 weeks"
            columns = n.things.split(", ")
            place = " in ".join(one_of(c, v) for c, v in reversed(list(zip(columns, first.thing.split(", ")))))
            by, detail = spell(first.date, first.date, n.every), dict(about=n.about, thing=first.thing, rows=empty.sort_values("date").drop_duplicates("thing"))
            of = f"{many} of the {len(usual)} {plural(columns[0]) if len(columns) == 1 else ('pairs' if len(columns) == 2 else 'combinations') + ' of ' + ' and '.join(columns)}"
            yield Line("out", f"{start(about)} should run out for {of} in {when}. The first is {place}, {'on' if n.every == 'day' else 'in'} {by}.",
                       (Claim("run out", of, about, "", when), Claim("first to run out", by, about, place, when)), many / len(usual), detail)

    def late(self):
        """What has not ended yet, and should end after it was promised."""
        for file, rows in self.waits.groupby("file"):
            open_, ended = rows[rows.expected.notna()], rows[rows.ended.notna()]
            if open_.promised.isna().all() or open_.empty:
                continue
            by = (open_.expected - open_.promised).dt.days
            if (by > 0).any():
                worst, usual = open_.loc[by.idxmax()], (ended.ended - ended.promised).dt.days.mean()
                text = f"In {file}, {(by > 0).sum()} of the {len(open_)} that are still open should end after the promised date. The latest is {worst.row}, about {days(by.max())} late."
                claims = (Claim("late", f"{(by > 0).sum()} of the {len(open_)}", file), Claim("latest", f"about {days(by.max())} late", file, worst.row))
                line = Line("late", text, claims, (by > 0).mean(), dict(file=file, rows=open_.assign(late=by)[by > 0].sort_values("late", ascending=False)))
                if abs(usual) >= 1:
                    says = f"{days(abs(usual))} {'late' if usual > 0 else 'early'} on average"
                    line = replace(line, text=f"{text} Over the last year they were {says}.", claims=(*claims, Claim("usually late", says, file)), instead=line)
                yield line

    def targets(self):
        """What a number from above asks for, such as the target for next year, and that it is shared out over everything below it."""
        for source, rows in self.shared.groupby("source", sort=False):
            to_come = rows[rows["first"] > self.today] if (rows["first"] > self.today).any() else rows
            rows = to_come[to_come.than == to_come.than.iloc[0]]                # what is held against the same thing
            n, about, given, first, last = self.numbers[self.numbers.about == rows.about.iloc[0]].iloc[0], named(rows.about.iloc[0]), source_of(source), rows["first"].min(), rows["last"].max()
            if rows.before.sum() <= 0:
                continue
            says, when, than = change(rows.given.sum() / rows.before.sum() - 1), time_of(first, last), rows.than.iloc[0]
            during = f"from {when}" if " to " in when else f"in {when}"
            columns, many = n.things.split(", "), len(self.shares(rows.about.iloc[0]))
            over = f"{many} {plural(columns[0]) if len(columns) == 1 else ('pairs' if len(columns) == 2 else 'combinations') + ' of ' + ' and '.join(columns)}"
            text = f"{start(given)} asks for {about} to be {says} {during} {'as' if says == 'about the same' else 'than'} in {than}."
            simple = Line("target", text, (Claim("asked for", says, about, given, when, than, (source,)),), abs(rows.given.sum() / rows.before.sum() - 1), dict(source=source, about=rows.about.iloc[0]))
            yield replace(simple, text=f"{text} It has been shared out over {over}, and adds up.", claims=(*simple.claims, Claim("shared out", over, about, given, when, members=(source,))), instead=simple)

    def shares(self, about):
        """What each thing has to do to make the numbers from above come true: things x dates."""
        if about not in self.split:
            self.split[about] = by_date(self.folder / "shared" / file_name(about))
        return self.split[about]

    def oddities(self):
        """What was at least a tenth away from what was expected, in the last 12 weeks. What made the biggest difference to the total comes first."""
        for s in self.odd[(self.odd["last"] > self.today - pd.Timedelta(days=84)) & self.odd["size"].abs().between(.1, 5)].itertuples():
            n, rows = self.numbers[self.numbers.about == s.about].iloc[0], self.totals[self.totals.about == s.about].set_index(["level", "group"])["last"]
            when, about = spell(s.first, s.last, n.every), named(s.about)
            column = next((c for c in str(n.things).split(", ") if (c, s.thing) in rows.index), None)
            share = rows[column, s.thing] / rows["everything", "everything"] if column else 1
            place = "" if s.thing == "all" else one_of(column, s.thing)
            says = f"about {100 * abs(s.size):.0f}% {'higher' if s.size > 0 else 'lower'} than expected"
            text = f"{'On' if when[0].isdigit() else 'In'} {when}, {about}{f' of {place}' if place else ''} came out {says}"
            claims = (Claim("odd", says, about, place, when),)
            unknown = Line("odd", f"{text}, and nothing in the files explains it.", (*claims, Claim("not explained", "nothing in the files explains it", about, place, when)), abs(s.size) * share * ROOT.get(s.why, 1), dict(about=s.about, thing=s.thing, first=s.first, last=s.last))
            rough = f"well {'above' if s.size > 0 else 'below'} what was expected"
            plain = replace(unknown, text=f"{text}.", claims=claims, instead=replace(unknown, text=f"{text.replace(says, rough)}.", claims=(replace(claims[0], says=rough),)))
            other = named(s.other) if isinstance(s.other, str) else ""
            way = "higher" if s.size > 0 else "lower"
            why = {"ran out": ("ran out", f"{other} had run out", ", because {}."), "follows": ("as unusual", f"{other} was {way} too", ". It follows from another number: {}."),
                   "planned": ("as unusual", f"{other} was {way} too", ". That was the plan: {}."), "every year": ("every year", "the same happened a year earlier", ". It may come back every year: {}.")}.get(s.why)
            if why:
                yield replace(unknown, text=text + why[2].format(why[1]), claims=(*claims, Claim(why[0], why[1], about, place, when)), instead=plain)
            else:
                yield replace(unknown, instead=plain)

    def news(self):
        """What the brains have just stopped counting on, or count on again."""
        for b in [b for b in self.beliefs if b.belief not in ("is", "method") and not b.yours and len(b.tests) > 2]:
            before, run = replace(b, tests=b.tests[:-1]), len(b.tests) - len(b.tests.rstrip(b.tests[-1]))
            if b.used != before.used:
                says = f"{'right' if b.used else 'wrong'} {run} times in a row" if run > 1 else f"{'right' if b.used else 'wrong'} again"
                text = f"The brains {'count on this again' if b.used else 'no longer count on this'}: {in_words(b)}. It was {says}."
                yield Line("news", text, (Claim("believed", says, in_words(b), members=(b.about, b.belief, b.details)),), 1., dict(about=b.about))

    def groups(self):
        """Where the group can be forecast well, and the single things in it cannot."""
        for n in self.numbers[self.numbers.things.notna()].itertuples():
            rows = self.totals[(self.totals.about == n.about) & self.totals.level.str.match("size of |group found in |.* of ")]
            for r in rows[(rows.one_by_one > .2) & (rows.misses_by < rows.one_by_one / 2) & (rows["last"] > 0)].itertuples():
                place, who = self.place(r.level, r)
                one, all_ = f"about {100 * r.one_by_one:.0f}%", f"about {100 * r.misses_by:.0f}%"
                yield Line("group", f"Plan {named(n.about)} of {place} as a group. One by one the forecast is off by {one}, and together by {all_}.",
                           (Claim("off one by one", one, named(n.about), place, members=who), Claim("off together", all_, named(n.about), place, members=who)), r.one_by_one, dict(about=n.about, level=r.level, group=r.group))
