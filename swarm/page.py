"""The page: puts the tables of one run on one page that opens in any browser. It is not an agent, and decides nothing but the order.

Short lines come first. Each one opens to show a chart, the numbers behind it, and what can be done with it.
"""
import json
from collections import Counter
from html import escape

import numpy as np
import pandas as pd

from .look import SCRIPT, STYLE
from .tools.words import amount, date, days, named, percent, place, start

AT_TOP = dict(out=2, late=1, jumped=2, change=2, expected=1, new=1, news=1, list=1, group=0, file=1)        # how many lines of each kind go at the top
TOP, ASK = 8, 3                                 # lines and questions
TO_DO = dict(out="Look at these first, while there is still time to do something about it.", late="When you plan, count on the usual delay and not on the promised date.",
             change="Check that whatever it needs, and whatever depends on it, is ready for this.", group="Decide on the total where you can. For each single one, keep more in hand.",
             new="If this is not right, answer the question about it in questions.csv with “no”.", news="There is nothing to do. If you know better, write it in the memory, in the column “yours”.", file="If it is a mistake, repair it in the file. Until then, everything goes on with what the file says, or with what the line says would fit better.")


def work(run):
    page = Page(run)
    (run.folder / "page.html").write_text(page.make(), encoding="utf-8")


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

    def mine(self, n, by, group, columns):
        """Which columns belong to a group."""
        use = np.ones(len(columns), bool)
        ways = {c: columns.get_level_values(k).astype(str).to_numpy() for k, c in enumerate(n.things)} | {way: pd.Series(g, self.run.wide(n).columns).reindex(columns).astype(str).to_numpy() for way, g in self.run.groups(n).items()}
        for way, value in zip(by.split("|"), [group] if "|" not in by else group.split(", ")) if by else ():
            use &= ways[way] == value
        return use

    def chart(self, number, by="", group="", since=None, title=""):
        """A number through time: what happened, and what is forecast."""
        run, n = self.run, self.run.number(number)
        level, step, real, ahead = run.is_level(n), run.step(n), run.history(n), run.forecast(number)
        real = real.loc[:, self.mine(n, by, group, real.columns)].sum(axis=1)
        ahead = ahead.loc[:, self.mine(n, by, group, ahead.columns)].sum(axis=1) if ahead is not None else real[:0]
        if step < 7:                            # a day is too short to see anything in
            week = lambda s: s.groupby(run.today - pd.to_timedelta((run.today - s.index).days // 7 * 7 + 6, unit="D")).agg(["mean" if level else "sum", "size"])
            real, ahead = (w[w["size"] >= w["size"].max()].iloc[:, 0] if len(w) else w.iloc[:, 0] for w in (week(real), week(ahead)))
        real = real[real.index > run.today - pd.Timedelta(days=364 if step < 28 else 1460)]
        points = lambda s: [[f"{d:%Y-%m-%d}", float(f"{v:.5g}")] for d, v in s.items()]
        miss = self.slices.miss[(self.slices.number == number) & (self.slices.by == by) & (self.slices.group == (group or "everything"))]
        miss = float(np.nan_to_num(miss.iloc[0])) if len(miss) else 0.
        if not len(real):
            return ""
        mark = [f"{since:%Y-%m-%d}", f"{real.index[-1]:%Y-%m-%d}"] if since is not None else None
        self.charts.append(dict(title=title or named(number), real=points(real), ahead=points(ahead), miss=miss, mark=mark))
        every = "week" if step <= 7 else "month" if step < 60 else "step"
        note = f"{start(named(number))}{f' of {place(by, group)}' if by else ''}, for each {every}{', on average' if level and step < 7 else ''}. The dashed part is the forecast" + \
            (f", and the shaded area shows how far off it usually is ({percent(miss)})." if miss > .005 else ".")
        return f"<div class=chart data-chart={len(self.charts) - 1}></div><p class=quiet>{escape(note)}</p>"

    # Behind a line

    def more(self, line):
        out = [f"<p>{escape(TO_DO[line.kind])}</p>"] if line.kind in TO_DO else []
        if line.kind in ("out", "jumped", "change", "expected", "new", "group"):
            since = self.run.read("changes").query("what == 'jumped' and number == @line.number and by == @line.by and group == @line.group").since if line.kind == "jumped" else []
            out.append(self.part(self.chart, line.number, line.by, line.group, since.iloc[0] if len(since) else None, line.text))
        if line.kind in ("change", "group"):
            out.append(self.part(self.cut, line))
        if line.kind == "late":
            out.append(self.part(self.waiting, line))
        return "".join(out)

    def cut(self, line):
        s = self.slices[self.slices.number == line.number]
        way = line.by or next((w for w in s.by.unique() if w and "|" not in w), "")
        s = s[(s.by == "") | (s.by == way)] if way else s[s.by == ""]
        rows = [[r.group if r.by else "Everything", amount(r.last), amount(r.next), f"{100 * (r.next / r.last - 1):+.0f}%" if r.last else "", percent(r.miss)] for r in s.rename(columns={"last": "last"}).head(10).itertuples()]
        method = self.chosen.method.get(line.number, "")
        links = self.run.read("connections").query("number == @line.number and kind != 'forecast of'")
        return table(["", "Before", "Next", "Change", "Off by"], rows) + f"<p class=quiet>{escape(f'Method: {method}.' + (f' It goes together with {', '.join(dict.fromkeys(map(named, links.other)))}.' if len(links) else ''))}</p>"

    def waiting(self, line):
        file, _, to = line.number.rpartition(".")
        rows = self.run.read("expected").query("file == @file and to == @to")
        rows = rows.assign(late=(rows.expected - rows.promised).dt.days).query("late > 0").sort_values("late", ascending=False)
        short = lambda d: f"{d.day} {d:%b}"
        return table(["", "Started", "Promised", "Expected", "Late by"], [[r.things, short(r.started), short(r.promised), short(r.expected), days(r.late)] for r in rows.head(8).itertuples()]) + \
            (f"<p class=quiet>The 8 latest of {len(rows)}. All of them are in expected.csv.</p>" if len(rows) > 8 else "")

    # The rest of the page

    def lines(self, some):
        return "".join(f"<details><summary>{escape(line.text)}</summary><div class=more>{self.more(line)}</div></details>" for line in some)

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
        return "<h2>Questions for you</h2>" + "".join(f"<p>{escape(x)}</p>" for x in q.question.head(ASK)) + f"<p class=quiet>{escape('Nothing waits for your answer. You can write it in questions.csv, behind the question, and the next run will use it.' + more)}</p>"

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

    def forecasts(self):
        s, rows = self.slices, []
        for number, c in self.chosen.iterrows():
            all_, one = (s.loc[(s.number == number) & (s.by == ""), k] for k in ("miss", "one_by_one"))
            rows.append([start(named(number)), percent(all_.iloc[0]) if len(all_) else "", percent(one.iloc[0]) if len(one) else "", c.method if c.days else f"{c.method}, because {c.why}"])
        return table(["", "Total", "One by one", "Method"], rows, (0, 3)) + "<p class=quiet>How far off the forecasts were on earlier days, over four weeks at a time, with everything after that day hidden.</p>" if rows else ""

    def beliefs(self):
        words = {"column": "{} is an {}", "link": "{} goes together with {}", "time": "{}: how long it takes is told best by {}"}
        rows = []
        for b in self.run.read("memory").itertuples():
            if b.kind in words and b.yours != "no" and (b.yours or b.score >= .5):
                says = b.yours or b.says
                says = f"{named(says.split(': ')[1])} ({says.split(': ')[0]})" if b.kind == "link" else {"level": "level: a reading at one moment", "amount": "amount: it adds up over time", "ahead": "thing that is known in advance"}.get(says, says)
                rows.append([start(words[b.kind].format(named(b.about), says)).replace("is an level", "is a level").replace("is an thing", "is a thing"), "yours" if b.yours else percent(b.score)])
        return table(["", "Score"], rows) + "<p class=quiet>All of it is in memory.csv. Write what is right in the column “yours”, or “no” if a line is wrong.</p>" if rows else "", len(rows)

    def nothing(self):
        if not self.run.about("today"):
            return "What went wrong is at the bottom of this page."
        return "Nothing important has changed." if len(self.chosen) else "There is no number in your files with enough dates to say what comes next. It takes at least 8."

    def make(self):
        run, story = self.run, self.part(self.story)
        story = story if isinstance(story, pd.DataFrame) else run.read("story")[:0]
        told, seen, top, rest = story[story.told == "yes"], Counter(), [], []
        for line in story[(story.told != "yes") & (story.kind != "count")].itertuples():
            (top if seen[line.kind] < AT_TOP.get(line.kind, 1) and len(top) < TOP else rest).append(line)
            seen[line.kind] += line in top
        old = list(told[told.kind != "count"].itertuples())
        beliefs, many = self.part(self.beliefs) or ("", 0)
        claims = run.read("claims")
        wrong = getattr(self, "wrong", story[:0])
        first, questions, many_, forecasts = self.lines(top), self.part(self.questions), self.part(self.how_many, story), self.part(self.forecasts)
        rest, old = (fold(f"{len(some)} {what}", self.lines(some)) if some else "" for some, what in ((rest, "more things that stand out"), (old, "things you were told last time and that are still true")))
        problems = [*run.read("problems").what, *([f"{self.failed} parts of this page could not be made."] if self.failed else [])]
        check = "<p>A separate checker worked out every number in these lines again from your files, with its own sums. Only the forecasts themselves cannot be in the files.</p>" + \
            "".join(f"<p>{escape(w.text)}<br><span class=quiet>The checker: {escape(str(w.why))}.{' A simpler line took its place.' if w.instead else ' Left out.'}</span></p>" for w in wrong.itertuples())
        body = f"""<h1>What stands out</h1><p class=quiet>{f'Made from the files up to {date(run.today)}. Tap a line to see what is behind it.' if run.about('today') else 'The files could not be read, so there is nothing to tell this time.'}</p>
{'<p>Nobody checked these lines, because the Story checker did not finish.</p>' if getattr(self, 'unchecked', False) else ''}{first or f'<p>{escape(self.nothing())}</p>'}
{questions}{many_}
<h2>If you want more</h2>
{rest}{old}{fold('How far off the forecasts usually are', forecasts)}{fold(f'What the swarm believes, and how sure it is ({many} lines)', beliefs)}
{fold(f'How this page was checked: {len(claims) - len(wrong)} claims agree with your files, {len(wrong)} {"line was" if len(wrong) == 1 else "lines were"} changed or left out', check) if len(claims) and not self.unchecked else ''}
{fold(f'What went wrong in this run ({len(problems)})', ''.join(f'<p>{escape(p)}</p>' for p in problems)) if problems else ''}"""
        inside = json.dumps(self.charts).replace("</", "<\\/")
        return f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>What stands out</title><style>{STYLE}</style></head><body><main>{body}</main><script type=application/json id=data>{inside}</script><script>{SCRIPT}</script></body></html>"
