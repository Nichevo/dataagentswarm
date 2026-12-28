"""Storyteller: says in plain words what stands out. It never works anything out, and never changes a number.

Reads   what all the others wrote down
Writes  story (the lines), and claims (what each line says, so that the Story checker can work it out again)
Cares   about few and clear lines, the most important first

A line may carry a simpler one in `instead`, for when the Story checker does not agree with a part of it.
"""
import re

import numpy as np

from ..tools.dates import DAY
from ..tools.words import a_list, amount, change, date, days, kinds, named, percent, period, place, start

EMPTY = .02                                     # a level has run out below 2% of its average
FIRST = dict(yours=0, asked=.5, focus=.8, out=1, late=2, gone=2.5, jumped=3, change=4, expected=5, new=5.5, news=6, list=7, group=8, file=9, count=20)       # what comes first on the page
MOST = 12                                       # lines of one kind. Nobody reads more, and each of them has to be checked
SOON = 28                                       # days


def work(run):
    story, claims, failed, before = [], [], [], run.before()
    old = [] if before is None else list(before.read("story").text)
    quiet = run.read("directions").query("do == 'stay quiet about'")
    for tell in (yours, focus, runs_out, late, gone, jumped, changes, expected, took_over, news, lists, groups, files, counts, measures):
        try:
            lines = sorted((line for line in tell(run) if not hushed(quiet, line)), key=lambda line: -line[1])[:MOST if tell not in (counts, yours) else 99]
        except Exception as error:              # one kind of line that goes wrong is no reason to say nothing at all
            failed.append(error)
            continue
        for kind, weight, about, text, said, *instead in lines:
            k = len(story) + 1
            number, by, group = about if isinstance(about, tuple) else (about, "", "")
            story.append((k, kind, FIRST[kind] - min(weight, 1e6) / 1e7, number, by, group, start(text), start(instead[0]) if instead else "", "yes" if any(same_news(start(text), t) for t in old) else ""))
            claims += [(k, *claim) for claim in said]
    run.write("story", story)
    run.write("claims", claims)
    if failed:                                  # what could be told is told, and the page says that something is missing
        raise failed[0]


def hushed(quiet, line):
    """Did a person ask for no lines about this? It is about the whole number, or about this name and everything inside it."""
    if line[0] in ("yours", "asked"):
        return False
    number, by, group = line[2] if isinstance(line[2], tuple) else (line[2], "", "")
    mine = dict(zip(by.split("|"), group.split(", "))) if "|" in by else {by: group}
    for q in quiet.itertuples():
        same = q.number == number or number.startswith(f"{q.number}.") or q.number.startswith(f"{number}.") and not q.by
        if same and (not q.by or all(mine.get(b) == g for b, g in zip(q.by.split("|"), q.group.split(", ") if "|" in q.by else [q.group]))):
            return True
    return False


def same_news(a, b):
    """The same words, and numbers that are about the same."""
    number = r"\d[\d.,]*"
    if re.sub(number, "#", a) != re.sub(number, "#", b):
        return False
    return all(abs(x - y) <= max(3, .25 * x) for x, y in zip(*([float(w.rstrip(".,").replace(",", "")) for w in re.findall(number, text)] for text in (a, b))))


# One kind of line each. Every line is (kind, how important, what it is about, the text, its claims, and maybe a simpler text that only makes the first claim)

def yours(run):
    """What came of each line that a person wrote. What they wanted to be told about is news, if it is there."""
    for r in run.read("followed").query("wrong == ''").itertuples():
        kind = "asked" if r.do == "tell me when" and not r.words.startswith("no") else "yours"
        by, group = (r.by, "" if r.group == "each" else r.group)
        yield (kind, 100 - r.line, (r.number, by if group else "", group), r.said, [(r.asks, r.number, by, group, r.words, r.more)] if r.asks else [], *([r.instead] if r.instead else []))


def focus(run):
    """How it goes on with what a person wants to look at first."""
    slices, weeks = run.read("slices"), f"{run.ahead // 7} weeks"
    for f in run.read("directions").query("do == 'focus on' and number != ''").itertuples():
        for r in slices[(slices.number == f.number) & (slices.by == f.by) & (slices.group == f.group) & (slices["last"] > 0)].itertuples():
            size = change(r.next / r.last - 1, max(np.nan_to_num(r.miss), 0))
            yield "focus", r.last, (r.number, r.by, r.group), f"{named(r.number)} of {place(r.by, r.group)} should be {size} in the next {weeks} {'as' if size == 'about the same' else 'than'} in the last {weeks}.", \
                [("next to last", r.number, r.by, r.group, size, "")]


def runs_out(run):
    """What should be empty within four weeks, how much of it, and which one first. Where there is a plan, the Adviser says it, because that knows what is on the way."""
    planned = {f"{r.file}.{r.column}" for r in run.read("reading").query("what == 'stock'").itertuples()} & set(run.read("runs_out").number)
    for r in run.read("numbers").query("kind == 'level' and things != ''").itertuples():
        n, ahead = run.number(r.number), run.forecast(r.number)
        if ahead is None or r.number in planned:
            continue
        y = run.history(n).reindex(columns=ahead.columns)
        line, soon = EMPTY * y.mean(), ahead[ahead.index <= run.today + SOON * DAY]
        out = (soon <= line) & (y.iloc[-1] > line)
        if y.min().min() < 0 or not out.to_numpy().any():
            continue
        when = out.idxmax()[out.any()].sort_values(kind="stable")
        who = ", ".join(map(str, when.index[0])) if isinstance(when.index[0], tuple) else str(when.index[0])
        of = f"{len(when)} of the {y.shape[1]} {kinds(n.things)}"
        text = f"{named(r.number)} should run out for {of} in the next 4 weeks."
        yield "out", len(when) / y.shape[1], (r.number, "|".join(n.things), who), f"{text} The first is {place('|'.join(n.things), who)}, around {date(when.iloc[0])}.", \
            [("runs out", r.number, "", "", of, ""), ("first out", r.number, "|".join(n.things), who, date(when.iloc[0]), "")], text


def late(run):
    """What has not arrived yet, or whatever the last step is, and should do so after it was promised."""
    all_ = run.read("expected")
    for (file, to), rows in all_[all_.promised.notna()].groupby(["file", "to"]):
        by = (rows.expected - rows.promised).dt.days
        if not (by > 0).any():
            continue
        worst, of = rows.loc[by.idxmax()], f"{(by > 0).sum()} of the {len(rows)}" if (by <= 0).any() else f"all {len(rows)}"
        text = f"In {file}, {of} rows without a date in “{to}” should get one after the promised date."
        who = place("|".join(run.table(file).columns("thing")), worst.things)
        yield "late", (by > 0).mean(), (f"{file}.{to}", "", ""), f"{text} The latest is {who}, started on {date(worst.started)}, about {days(by.max())} late.", \
            [("late", f"{file}.{to}", "", "", of, ""), ("latest", f"{file}.{to}", "", worst.things, f"about {days(by.max())} late", worst.row)], text


def gone(run):
    """What has been open for so long that it will probably stay so, such as orders that were cancelled."""
    for file, rows in run.read("given_up").groupby("file"):
        to = run.table(file).stages()[-1]
        words = rows[rows.to == to].word.value_counts()
        says = [a_list(f"{n:,} {'says' if n == 1 else 'say'} “{word}”" for word, n in words.items() if word) + ", as rows have done that never went any further"] if words.index.any() else []
        says += [f"{words['']:,} {'has' if words[''] == 1 else 'have'} waited a lot longer than nearly all others ever did"] if "" in words else []
        many, asks = f"{words.sum():,}", f"{file}.{to}"
        if says:
            yield "gone", float(words.sum()), (asks, "", ""), f"In {file}, {many} {'row' if many == '1' else 'rows'} without a date in “{to}” will probably never get one: {", and ".join(says)}. {'It is' if many == '1' else 'They are'} left out of what is still expected.", [("given up", asks, "", "", many, "")]


def jumped(run):
    for r in run.read("changes").query("what == 'jumped'").itertuples():
        where, fresh = place(r.by, r.group), r.why != "told"
        was, now = float(r.was), float(r.now)
        why = {"ran out": " There was probably not enough: {} had run out.", "planned": " That was the plan, see {}.", "follows": " It follows {}, which did the same.", "replaced": " It was replaced by {}."}.get(r.why.split(":")[0], "")
        text = f"{named(r.number)}{f' of {where}' if where else ''} {'jumped up' if r.size > 0 else 'dropped'} in the week of {date(r.since)}: about {amount(now)} a week since then, and about {amount(was)} in the 8 weeks before."
        if fresh or r.since > run.today - 28 * DAY:
            yield "jumped", abs(r.size) * (1 if fresh else .1), (r.number, r.by, r.group), text + why.format(other if (other := r.why.partition(": ")[2]) and "." not in other else named(other)), \
                [("before and after", r.number, r.by, r.group, f"about {amount(now)} a week since then, and about {amount(was)} in the 8 weeks before", f"{r.since:%Y-%m-%d}")], text


def changes(run):
    """What will be higher or lower than before, and where that is clearest."""
    slices, sure = run.read("slices"), run.read("chosen").set_index("number").miss
    weeks = f"{run.ahead // 7} weeks"
    links = run.read("connections")
    links = links[links.kind.isin(["goes into", "in and out"])]
    leads, follow = links.groupby("other").size(), set(links.number)            # what other numbers follow is worth more, and what only follows is worth less
    for r in slices[slices.by == ""].itertuples():
        off = max(np.nan_to_num(r.miss), 0)
        both = [(r.next / before - 1, words, asks) for before, words, asks in ((r.last, f"the last {weeks}", "next to last"), (r.year_ago, "the same weeks a year ago", "next to a year ago")) if before > 0]
        clear = [abs(size) for size, *_ in both if abs(size) > max(off, .03)]
        if not clear or run.number(r.number).things == () and not leads.get(r.number, 0):
            continue
        say = [change(size, off) for size, *_ in both]
        than = lambda s: "as" if s == "about the same" else "than"
        text = f"{named(r.number)} should be {say[0]} in the next {weeks} {than(say[0])} in {both[0][1]}" + (f", and {say[1]} {than(say[1])} in {both[1][1]}" if len(both) > 1 else "") + "."
        said, weight = [(asks, r.number, "", "", s, "") for s, (_, _, asks) in zip(say, both)], max(clear) * (1 + leads.get(r.number, 0)) * (.3 if r.number in follow else 1)
        top = slices[(slices.number == r.number) & (slices.tells == "yes")]
        if len(top) and (t := top.iloc[0])["last"] > 0 and abs(t.next / t["last"] - r.next / max(r.last, 1e-9)) > max(.06, np.nan_to_num(t.miss)):
            size = change(t.next / t["last"] - 1)
            yield "change", weight, (r.number, t.by, t.group), f"{text} What stands out is {place(t.by, t.group)}: {size} {than(size)} in {both[0][1]}.", [*said, ("next to last", r.number, t.by, t.group, size, "")], text
        else:
            yield "change", weight, r.number, text, said


def expected(run):
    before = run.before()
    for r in run.read("changes").query("what == 'expected'").itertuples():
        size = change(r.size)
        yield "expected", abs(r.size), r.number, f"The forecast for {named(r.number)} is {size} than on {date(before.today)}, for the same dates.", [("forecast then", r.number, "", "", size, str(before.folder))]


def took_over(run):
    """Which new thing goes on where an old one ended."""
    for r in run.read("successors").query("sure >= .5").itertuples():
        yield "new", r.since.toordinal(), (r.number, r.column, r.new), f"{start(place(r.column, r.new))} seems to have taken over from {place(r.column, r.old)}, around {date(r.since)}, so its forecast goes on from there.", \
            [("took over", r.number, r.column, r.new, date(r.since), r.old)]


def news(run):
    """What the swarm has just stopped counting on, or counts on again."""
    old = {(b.kind, b.about, b.says): b for b in run.read("beliefs").itertuples()}
    for b in run.read("memory").itertuples():
        was = old.get((b.kind, b.about, b.says))
        if was is None or b.kind != "link" or b.yours or (was.score >= .5) == (b.score >= .5):
            continue
        times = len(b.tests) - len(b.tests.rstrip(b.tests[-1]))
        says = f"{'right' if b.score >= .5 else 'wrong'} {times} times in a row"
        kind, _, other = b.says.partition(": ")
        yield "news", 1, b.about, f"The swarm {'counts on this again' if b.score >= .5 else 'no longer counts on this'}: {named(b.about)} goes together with {named(other)} ({kind}). It was {says}.", \
            [("believed", b.about, "", "", says, b.says)]


def lists(run):
    """What is different in a list, such as a price, and which lines are new or gone."""
    all_ = run.read("changes")
    for r in all_[all_.what == "file"].itertuples():
        yield "list", 3, r.number, f"The file {r.number} is {r.now}.", []
    for (file, column, now), rows in all_[all_.what == "list"].assign(kind=lambda x: x.now.where(x.by == "", "")).groupby(["number", "by", "kind"]):
        if column == "":
            yield "list", 2, file, f"In {file}, {'there is a new line' if now == 'new line' else 'a line is gone'} for {a_list(rows.group)}.", []
        elif len(rows) == 1:
            r = rows.iloc[0]
            yield "list", 1, file, f"In {file}, {column} of {r.group} changed from {r.was or 'nothing'} to {r.now or 'nothing'}.", []
        else:
            yield "list", 1, file, f"In {file}, {column} changed for {a_list(rows.group)}.", []


def groups(run):
    """Where the group can be forecast well, and the single things in it cannot. The clearest one for each number."""
    s = run.read("slices")
    facts = {number: set(run.number(number).things) for number in set(s.number)}
    s, seen = s[(s.by != "") & ~s.by.str.contains("|", regex=False) & (s.one_by_one > .2) & (s.miss < s.one_by_one / 2) & (s["last"] > 0)], set()
    for r in s.sort_values("share", ascending=False).itertuples():
        if r.by not in facts[r.number] and r.number not in seen:
            seen.add(r.number)
            one, all_ = f"about {percent(r.one_by_one)}", f"about {percent(r.miss)}"
            yield "group", r.one_by_one * r.share, (r.number, r.by, r.group), f"Plan {named(r.number)} of {place(r.by, r.group)} as a group. One by one the forecast is off by {one}, and together by {all_}.", \
                [("off one by one", r.number, r.by, r.group, one, ""), ("off together", r.number, r.by, r.group, all_, "")]


def files(run):
    """What is worth a look in the files themselves."""
    guarded = run.read("guarded")
    for r in guarded[guarded.what != ""].itertuples():
        yield "file", 9, r.file, f"{start(r.what if r.what.endswith('.') else f'In {r.file}, {r.what}.')}" + ("" if "last time" in r.what else f" {start(r.then)}."), []
    for r in run.read("opened").itertuples():
        for what in [w for w in r.did.split("; ") if "twice" in w]:
            yield "file", 8, r.file, f"In {r.file}, {what}.", []
    for r in run.read("unmatched").itertuples():
        if r.missing:
            yield "file", 5 * r.share, r.file, f"In {r.file}, {r.missing:,.0f} of the {r.of:,.0f} rows have something in “{r.column}” that is not in {r.other}, such as {r.examples}.", []
    m = run.read("mistakes")
    many = m.groupby(["file", "column", "why"]).thing.transform("size") > 3 if len(m) else m.index != m.index
    for (file, column, why), rows in m[many & (m.value == "")].groupby(["file", "column", "why"]):
        yield "file", 2, file, f"In {file}, “{column}” is empty for {len(rows):,} lines, such as {a_list(rows.thing[:2])}. {start(why)}.", []
    for r in m[~(many & (m.value == ""))].itertuples():
        yield "file", np.nan_to_num(r.sure), r.file, f"In {r.file}, “{r.column}” of {r.thing} is {f'“{r.value}”' if r.value else 'empty'}" + (f", and “{r.probably}” would fit better" if r.probably else "") + f". {start(r.why)}" + "." * (not r.why.endswith(".")), []


# Numbers for the table "how many and how much". These lines have up to three claims: now, a year ago, and five years ago

def counts(run):
    c = run.read("counts")
    for r in c[c.by == ""].itertuples():
        t = run.table(r.file)
        level, things = t.kind.get(r.column) == "level", t.columns("thing")
        what = {"sum": named(f"{r.file}.{r.column}") + ("" if level and not things else ", in all" if level else f", {period(t.step or 7)}"), "different": f"Different {r.column.replace('_', ' ')} in {r.file}"}.get(r.what)
        if what is None:
            state, _, until = r.what.partition(": not ")
            what = f"{start(r.file)} without a date in “{until}”" + (", and past the promised date" if state == "late" else "") + ("" if r.column == "rows" else f": {r.column.replace('_', ' ')}")
        values = [(years, v) for years, v in ((0, r.now), (1, r.year_ago), (5, r.five_years_ago)) if not np.isnan(v)]
        yield "count", {"sum": 3, "different": 2}.get(r.what, 1), f"{r.file}.{r.column}", what, [(f"count {r.what.split(':')[0]}", f"{r.file}.{r.column}", "", "", amount(v), f"{years}|{r.what.partition(': not ')[2]}") for years, v in values]


def measures(run):
    for r in run.read("measures").itertuples():
        yield "count", 2.5, r.number, f"{named(r.number)}, in {r.what}" + ("" if run.is_level(run.number(r.number)) else f" {period(run.step(run.number(r.number)))}"), \
            [(f"measure {r.what}", r.number, "", "", amount(v), f"{years}|{r.note}") for years, v in ((0, r.now), (1, r.year_ago), ("next", r.next)) if not np.isnan(v)]
