"""The page: puts the tables of one run on one page that opens in any browser. It is not an agent, and decides nothing but the order.

Short lines come first. Each one opens to show a chart, the numbers behind it, and what can be done with it.
"""
import json
from collections import Counter
from html import escape

import numpy as np
import pandas as pd

from . import looking_back, reading, supply
from .look import DASHBOARD_SCRIPT, DASHBOARD_STYLE, SCRIPT, STYLE
from .tools.dates import in_weeks
from .tools.words import amount, date, days, named, percent, period, place, start
from .yours import OURS

AT_TOP = dict(asked=5, focus=3, out=2, late=1, gone=1, jumped=2, change=2, expected=1, new=1, news=1, list=1, group=0, file=1)        # how many lines of each kind go at the top
TOP, ASK = 8, 3                                 # lines and questions
TO_DO = dict(out="Look at these first, while there is still time to do something about it.", late="When you plan, count on the usual delay and not on the promised date.",
             change="Check that whatever it needs, and whatever depends on it, is ready for this.", group="Decide on the total where you can. For each single one, keep more in hand.",
             gone="If they will not come any more, close them where your files are made. If they will, look at these first.",
            new="If this is not right, answer the question about it in questions.csv with “no”.", news="There is nothing to do. If you know better, write it in the memory, in the column “yours”.", file="If it is a mistake, repair it in the file. Until then, everything goes on with what the file says, or with what the line says would fit better.")


def work(run):
    (run.folder / "page.html").write_text(Page(run).make(), encoding="utf-8")


def table(head, rows, words=(0,)):
    """`words` holds the places of the columns that hold text rather than numbers."""
    cell = lambda tag, i, v: f"<{tag}{' class=words' if i in words and i else ''}>{escape(str(v))}</{tag}>"
    return f"<div class=scroll><table><tr>{''.join(cell('th', i, h) for i, h in enumerate(head))}</tr>{''.join('<tr>' + ''.join(cell('td', i, v) for i, v in enumerate(r)) + '</tr>' for r in rows)}</table></div>"


def fold(name, inside):
    return f"<details><summary>{escape(name)}</summary><div class=more>{inside}</div></details>" if inside else ""


class Page:
    def __init__(self, run):
        self.run, self.charts, self.failed = run, [], 0
        self.slices, self.chosen = run.read("slices"), run.read("chosen").set_index("number")

    def part(self, make, *what):
        """One part of the page. If it goes wrong, the rest is still there."""
        try:
            return make(*what)
        except Exception:
            self.failed += 1
            return ""

    # A chart

    def chart(self, number, by="", group="", since=None, title=""):
        """A number through time: what happened, and what is forecast."""
        run, n = self.run, self.run.number(number)
        level, step, real, ahead = run.is_level(n), run.step(n), run.history(n), run.forecast(number)
        real = real.loc[:, run.belongs(n, by, group, real.columns)].sum(axis=1)
        ahead = ahead.loc[:, run.belongs(n, by, group, ahead.columns)].sum(axis=1) if ahead is not None else real[:0]
        if step < 7:                            # a day is too short to see anything in
            real, ahead = (in_weeks(s, run.today, "mean" if level else "sum") for s in (real, ahead))
        real = real[real.index > run.today - pd.Timedelta(days=364 if step < 28 else 1460)]
        points = lambda s: [[f"{d:%Y-%m-%d}", float(f"{v:.5g}")] for d, v in s.items()]
        off = self.slices[["below", "above"]][(self.slices.number == number) & (self.slices.by == by) & (self.slices.group == (group or "everything"))]
        off = [float(f"{x:.3g}") for x in np.nan_to_num(off.iloc[0].to_numpy(float))] if len(off) else [0., 0.]
        if not len(real):
            return ""
        mark = [f"{since:%Y-%m-%d}", f"{real.index[-1]:%Y-%m-%d}"] if since is not None else None
        self.charts.append(dict(title=title or named(number), real=points(real), ahead=points(ahead), off=off, mark=mark))
        every = "week" if step <= 7 else "month" if step < 60 else "step"
        note = f"{start(named(number))}{f' of {place(by, group)}' if by else ''}, for each {every}{', on average' if level and step < 7 else ''}. The dashed part is the forecast" + \
            (f", and about 8 out of 10 {every}s should end up in the shaded area." if max(off) > .005 else ".")
        return f"<div class=chart data-chart={len(self.charts) - 1}></div><p class=quiet>{escape(note)}</p>"

    # Behind a line

    def more(self, line):
        out = [f"<p>{escape(TO_DO[line.kind])}</p>"] if line.kind in TO_DO else []
        if line.kind in ("asked", "focus", "out", "jumped", "change", "expected", "new", "group"):
            since = self.run.read("changes").query("what == 'jumped' and number == @line.number and by == @line.by and group == @line.group").since if line.kind == "jumped" else []
            out.append(self.part(self.chart, line.number, line.by, line.group, since.iloc[0] if len(since) else None, line.text))
        if line.kind in ("change", "focus", "group"):
            out.append(self.part(self.cut, line))
        if line.kind == "late":
            out.append(self.part(self.waiting, line))
        return "".join(out)

    def cut(self, line):
        s = self.slices[self.slices.number == line.number]
        way = line.by or next((w for w in s.by.unique() if w and "|" not in w), "")
        s = s[(s.by == "") | (s.by == way)] if way else s[s.by == ""]
        rows = [[r.group if r.by else "Everything", amount(r.last), amount(r.next), f"{100 * (r.next / r.last - 1):+.0f}%" if r.last else "", f"{amount(r.low)} to {amount(r.high)}" if r.high > r.low else "", percent(r.miss)] for r in s.rename(columns={"last": "last"}).head(10).itertuples()]
        method = self.chosen.method.get(line.number, "")
        links = self.run.read("connections").query("number == @line.number and kind != 'forecast of'")
        return table(["", "Before", "Next", "Change", "8 out of 10 times", "Off by"], rows) + f"<p class=quiet>{escape(f'Method: {method}.' + (f' It goes together with {', '.join(dict.fromkeys(map(named, links.other)))}.' if len(links) else ''))}</p>"

    def waiting(self, line):
        file, _, to = line.number.partition(".")
        rows = self.run.read("expected").query("file == @file and to == @to")
        rows = rows.assign(late=(rows.expected - rows.promised).dt.days).query("late > 0").sort_values("late", ascending=False)
        short = lambda d: f"{d.day} {d:%b}"
        return table(["", "Started", "Promised", "Expected", "Late by"], [[r.things, short(r.started), short(r.promised), short(r.expected), days(r.late)] for r in rows.head(8).itertuples()]) + \
            (f"<p class=quiet>The 8 latest of {len(rows)}. All of them are in expected.csv.</p>" if len(rows) > 8 else "")

    # The rest of the page

    def lines(self, some):
        about = lambda line: "" if line.kind == "asked" else f" data-number=\"{escape(line.number)}\" data-by=\"{escape(line.by)}\" data-group=\"{escape(line.group)}\""
        return "".join(f"<details{about(line)}><summary>{escape(line.text)}</summary><div class=more>{self.more(line)}</div></details>" for line in some)

    def boards(self):
        """The numbers for the dashboard that the Dashboard checker agrees with, the ones that are connected to most others first."""
        boards, checked = self.run.read("boards"), self.run.read("boards_checked").set_index("number")
        self.nobody = len(boards) > 0 and not len(checked)
        self.off = [(b, checked.why[b]) for b in boards.number if b in checked.index and checked.fine[b] != "yes"]
        out = [json.loads((self.run.folder / b.file).read_text(encoding="utf-8")) for b in boards.itertuples() if b.number not in dict(self.off)]
        return sorted(out, key=lambda b: (not b["ways"], -len(b["near"])))

    def focus(self, boards):
        """What the dashboard begins with, as pairs of a way to split the numbers and a name."""
        ways = {(b["number"], w["column"]): w["key"] for b in boards for w in b["ways"]}
        pairs = [(ways.get((r.number, by)), name) for r in self.run.read("directions").query("do == 'focus on' and wrong == ''").itertuples() for by, name in zip(r.by.split("|"), r.group.split(", ") if "|" in r.by else [r.group])]
        return [list(p) for p in dict.fromkeys(pairs) if p[0]]

    def story(self):
        """The lines that the Story checker agrees with, in their order, and those that it does not."""
        story, checked = self.run.read("story").sort_values("rank", kind="stable"), self.run.read("checked").set_index("line")
        self.unchecked = len(story) > 0 and not len(checked)
        fine = story.line.map(checked.fine).fillna("yes" if self.unchecked else "no")
        self.wrong = story.assign(why=story.line.map(checked.why))[(fine == "no") | (fine == "first part")]
        story = story.assign(text=np.where(fine == "first part", story.instead, story.text))[fine != "no"]
        return story

    def questions(self):
        q = self.run.questions()
        said = set(self.run.read("answers").query("answer != ''").question)
        q = q[~q.question.isin(said)]
        if not len(q):
            return ""
        more = f" {len(q) - ASK} more are in there too." if len(q) > ASK else ""
        return "<h2>Questions for you</h2>" + "".join(f"<p>{escape(x)}</p>" for x in q.question.head(ASK)) + f"<p class=quiet>{escape(('The run went on without your answer. ' if self.waiting() else 'Nothing waits for your answer. ') + 'You can write it in questions.csv, behind the question, and the next run will use it.' + more)}</p>"

    def directions(self, story):
        """What became of each line of directions.csv: those that could not be followed in sight, and the others behind a fold."""
        d, followed = self.run.read("directions"), self.run.read("followed")
        said, wrong, refused = {}, {}, {start(x) for x in getattr(self, "wrong", story[:0]).text}
        for r in [*followed.itertuples(), *d.itertuples()]:
            where, text = (wrong, f"Not followed. {r.wrong}") if r.wrong else (said, "" if start(r.said) in refused else start(r.said))
            if text and text not in where.setdefault(r.line, []):
                where[r.line].append(text)
        kinds = dict(zip(d.line, d.do))
        wrong |= {line: ["Something went wrong with this one, so it may not have been followed."] for line in kinds if line not in said and line not in wrong}
        show = lambda some: "".join(f"<p><span class=quiet>Line {line:.0f}, {escape(kinds[line])}.</span> {escape(' '.join(some[line]))}</p>" for line in sorted(some))
        good = {line: text for line, text in said.items() if line not in wrong}
        return "<h2>Your directions</h2>" + show(wrong) + fold(f"{len(good)} {'line was' if len(good) == 1 else 'lines were'} followed", show(good)) if len(d) else ""

    def how_many(self, story):
        """The table with counts and measures."""
        claims, rows = self.run.read("claims"), []
        for line in story[story.kind == "count"].itertuples():
            said = {c.more.split("|")[0]: c.words for c in claims[claims.line == line.line].itertuples()}
            rows.append([line.text, *(said.get(k, "") for k in ("0", "1", "5", "next"))])
        if not rows:
            return ""
        use = [0] + [k for k in range(1, 5) if any(r[k] for r in rows)]
        head = ["", "Now", "A year ago", "5 years ago", "Next"]
        show = lambda some: table([head[k] for k in use], [[r[k] for k in use] for r in some])
        return "<h2>How many, and how much</h2>" + show(rows[:10]) + (fold(f"{len(rows) - 10} more", show(rows[10:])) if len(rows) > 10 else "")

    def plans(self):
        """What the forecast would be with other plans, such as no promotions."""
        out = []
        for r in self.run.read("could").query("planned > 0").itertuples():
            what, says = named(r.other), lambda x: f"about {amount(x)} ({100 * (x / r.planned - 1):+.0f}%)"
            without = f"Without {what} it would be {says(r.none)}." if abs(r.none / r.planned - 1) > .005 else f"Hardly any of that comes from {what}."
            size = period(self.run.step(self.run.number(r.number))).removeprefix("in ").removeprefix("a ")                                            # 4 weeks, or month
            out.append(f"{start(named(r.number))} should be {amount(r.planned)} in the next {size}. {without} With as much of it as in the {size} from {date(r.since)}, the busiest so far, it would be {says(r.most)}.")
        return "<h2>What another plan could change</h2>" + "".join(f"<p>{escape(x)}</p>" for x in out) + "<p class=quiet>The same forecast again, with everything else as it is.</p>" if out else ""

    def forecasts(self):
        s, rows = self.slices, []
        for number, c in self.chosen.iterrows():
            all_, one = (s.loc[(s.number == number) & (s.by == ""), k] for k in ("miss", "one_by_one"))
            rows.append([start(named(number)), percent(all_.iloc[0]) if len(all_) else "", percent(one.iloc[0]) if len(one) else "", c.method if c.days else f"{c.method}, because {c.why}"])
        return table(["", "Total", "One by one", "Method"], rows, (0, 3)) + "<p class=quiet>How far off the forecasts were on earlier days, over four weeks or a month at a time, with everything after that day hidden.</p>" if rows else ""

    def beliefs(self):
        words = {"column": "{} is an {}", "link": "{} goes together with {}", "time": "{}: how long it takes is told best by {}"}
        rows = []
        for b in self.run.read("memory").itertuples():
            if b.kind in words and b.yours != "no" and (b.yours or b.score >= .5):
                says = b.yours or b.says
                says = f"{named(says.split(': ')[1])} ({says.split(': ')[0]})" if b.kind == "link" else {"level": "level: a reading at one moment", "amount": "amount: it adds up over time", "ahead": "thing that is known in advance", "state": "word for how far a row is, so nothing is split up by it"}.get(says, says)
                rows.append([start(words[b.kind].format(named(b.about), says)).replace("is an level", "is a level").replace("is an thing", "is a thing").replace("is an word", "is a word"), "yours" if b.yours else percent(b.score)])
        return table(["", "Score"], rows) + "<p class=quiet>All of it is in memory.csv. Write what is right in the column “yours”, or “no” if a line is wrong.</p>" if rows else "", len(rows)

    def nothing(self):
        if not self.run.about("today"):
            return "What went wrong is at the bottom of this page."
        return "Nothing important has changed." if len(self.chosen) else "There is no number in your files with enough dates to say what comes next. It takes at least 8."

    # Putting it together

    def sort(self):
        """The lines of the story: those for the top, the others that are new, and those that a person has seen before."""
        story = self.part(self.story)
        self.told = story = story if isinstance(story, pd.DataFrame) else self.run.read("story")[:0]
        old, seen, top, rest = story[story.told == "yes"], Counter(), [], []
        if (self.run.read("advice").kind == "short").any():
            seen["out"] = AT_TOP["out"]         # what to do first says it better, because it knows what is on the way
        for line in story[((story.told != "yes") | story.kind.isin(["asked", "focus"])) & ~story.kind.isin(["count", "yours"])].itertuples():
            (top if seen[line.kind] < AT_TOP.get(line.kind, 1) and len(top) < TOP else rest).append(line)
            seen[line.kind] += line in top
        return top, rest, list(old[~old.kind.isin(["count", "yours", "asked", "focus"])].itertuples())

    def folded(self, rest, old):
        return "".join(fold(f"{len(some)} {one if len(some) == 1 else more}", self.lines(some)) if some else "" for some, one, more in (
            (rest, "more thing that stands out", "more things that stand out"), (old, "thing you were told last time and that is still true", "things you were told last time and that are still true")))

    def unsure(self, first):
        """The lines at the top, with a warning if nobody checked them, and a sentence if there are none."""
        return ("<p>Nobody checked these lines, because the Story checker did not finish.</p>" if getattr(self, "unchecked", False) else "") + (first or f"<p>{escape(self.nothing())}</p>")

    def upto(self):
        wait = f" {self.waiting()} newer files are in the folder, but they wait for your answer to a question below." if self.waiting() else ""
        return f"Made from the files up to {date(self.run.today)}.{wait}" if self.run.about("today") else "The files could not be read, so there is nothing to tell this time."

    def waiting(self):
        """How many files are not used, because one of them looks wrong and the others belong with it."""
        return int(self.run.read("guarded").what.str.contains("waits", regex=False).sum())

    def problems(self):
        return [*self.run.read("problems").what, *(f"{start(named(n))} is not on the dashboard, because the Dashboard checker does not agree with it: {why}." for n, why in getattr(self, "off", [])),
                *([f"{self.failed} parts of this page could not be made."] if self.failed else [])]

    def how_read(self):
        """How every file was read, and in one line if all of them were."""
        said, wrong = self.part(reading.short, self.run) or ("", False)
        return said, wrong, self.part(reading.page, self.run, table)

    def trust(self, boards):
        """How sure all of it is, in parts: (name, what is in it)."""
        wrong, claims, (beliefs, many) = getattr(self, "wrong", self.told[:0]), self.run.read("claims"), self.part(self.beliefs) or ("", 0)
        check = "<p>A separate checker worked out every number in these lines again from your files, with its own sums. Only the forecasts themselves cannot be in the files.</p>" + \
            "".join(f"<p>{escape(w.text)}<br><span class=quiet>The checker: {escape(str(w.why))}.{' A simpler line took its place.' if w.instead else ' Left out.'}</span></p>" for w in wrong.itertuples()) + \
            (f"<p>Another checker did the same for the {len(boards)} numbers on the dashboard: in total, and for some names of each kind.</p>" if boards and not self.nobody else "")
        supplied = self.part(supply.trust, self.run)
        checked = f"How all of this was checked: {len(claims) - len(wrong)} claims agree with your files, {len(wrong)} {'line was' if len(wrong) == 1 else 'lines were'} changed or left out"
        forecasts, problems, back = self.part(self.forecasts), self.problems(), self.part(looking_back.short, self.run)
        return [(f"Did it come true? {back}" if back else "Did it come true?", self.part(looking_back.page, self.run, table)), ("How far off the forecasts usually are", forecasts), ("How sure the map and the plan are", supplied), (f"What the swarm believes, and how sure it is ({many} lines)", beliefs), (checked, check if len(claims) and not self.unchecked else ""),
                (f"What went wrong in this run ({len(problems)})", "".join(f"<p>{escape(p)}</p>" for p in problems))]

    def dashboard(self, title, lines, whole="", above="", do=""):
        nobody = "<p>Nobody checked the numbers on the dashboard, because the Dashboard checker did not finish.</p>" if self.nobody else ""
        return f"""<h1>{escape(title)}</h1><p class=quiet>{self.upto()} Tap a card for a closer look. The filters work on the cards, the chart, the table and the lines.</p>{nobody}{above}<div id=dashboard></div>
<div class=columns><section>{do}<h2>What stands out</h2><p class=quiet id=about hidden></p>{lines}</section><section class=closer id=closer></section><section id=whole>{whole}</section></div>"""

    def supplies(self):
        """The parts about the supply chain that there is something to say about: (id, name, what the script needs, what is on the page)."""
        out = []
        for id_, (name, find, body, _) in supply.PARTS.items():
            data = self.part(find, self.run)
            if data and (html := self.part(body, self.run, data)):
                out.append((id_, name, data, html))
        return out

    def document(self, title, body, boards=(), focus=(), supplies=()):
        """A whole file that needs no other one."""
        inside = lambda x: json.dumps(x).replace("<", "\\u003c")
        style, script, more = (STYLE + DASHBOARD_STYLE, SCRIPT + DASHBOARD_SCRIPT, f"<script type=application/json id=boards>{inside(boards)}</script><script type=application/json id=focus>{inside(focus)}</script>") if boards else (STYLE, SCRIPT, "")
        if supplies:
            style += supply.SUPPLY_STYLE
            script += "".join(supply.PARTS[id_][3] for id_, *_ in supplies)
            more += "".join(f"<script type=application/json id={id_}>{inside(data)}</script>" for id_, _, data, _ in supplies)
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8>{OURS}<meta name=viewport content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{style}</style></head>" + \
            f"<body><main{' class=wide' if boards or supplies else ''}>{body}</main><script type=application/json id=data>{inside(self.charts)}</script>{more}<script>{script}</script></body></html>"

    def make(self):
        """Everything in one file."""
        top, rest, old = self.sort()
        first, asked, whole, more = self.lines(top), self.part(self.questions) + self.part(self.directions, self.told), self.part(self.how_many, self.told) + self.part(self.plans), self.folded(rest, old)
        boards = self.part(self.boards) or []
        focus, trust, lines = self.part(self.focus, boards) or [], "".join(fold(*x) for x in self.trust(boards)), self.unsure(first)
        supplies, do = self.supplies(), self.part(supply.first, self.run, fold)
        said, wrong, read = self.how_read()
        trust, asked = fold("How your files were read", read) + trust, (f"<p>{escape(said)} Which ones is below, under “How your files were read”.</p>" if wrong else "") + asked
        do = do and f"<h2>What to do first</h2>{do}"
        behind = "".join(f"<details><summary>{escape(name)}</summary><div class=more>{html}</div></details>" for _, name, _, html in supplies)
        if boards:
            return self.document("How it is going", self.dashboard("How it is going", lines + more + asked, whole, do=do) + f"{behind and f'<h2>The supply chain</h2>{behind}'}<div class=text><h2>If you want more</h2>{trust}</div>", boards, focus, supplies)
        return self.document("What stands out", f"<h1>What stands out</h1><p class=quiet>{self.upto()}{' Tap a line to see what is behind it.' if first else ''}</p>{lines}{do}{asked}{whole}<div><h2>If you want more</h2>{more}{behind}{trust}</div>", supplies=supplies)
