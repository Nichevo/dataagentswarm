"""The pages: a small page to begin with, and next to it the dashboard, a page for each family or whatever other names the numbers have, and a page about how sure all of it is.

Like the page itself it is not an agent. It puts the same things in more than one place, and says nothing that is not in `page.html` of the run, which holds everything in one
file. If this goes wrong, that one takes its place. No page needs another one to work, and the page of a family holds nothing about the others, so each can be given to somebody.
"""
import re
from html import escape

from . import supply
from .page import Page, fold, table
from .tools.packed import opened, part
from .tools.words import amount, one_of, period, plural, start

MOST, MANY = 100, 40                            # names that can get a page each if a person asks for it, and if the swarm chooses
WEEKS = 4                                       # for the table on the first page
FIRST, READ, SURE = "dashboard.html", "how-read.html", "how-sure.html"
SUPPLY = {"network": "network.html", "tobuy": "to-buy.html", "theirs": "your-own-plan.html"}
WHAT = {"network": "Who makes what, who sends what to whom, how long that takes, and what happens if it changes.", "tobuy": "How much of each thing for the next weeks, how sure that is, and by when to decide.",
        "theirs": "Only the lines of your own plan that would be different, with the reason, and how your planning system works."}


def work(run):
    wish = run.about("pages", "separate").strip().lower().replace("_", " ")
    pages = Pages(run)
    boards = pages.part(pages.boards)
    if not boards or wish == "one file":
        return
    folder = run.folder / "pages"
    folder.mkdir(exist_ok=True)
    top, rest, old = pages.sort()
    pages.supply = pages.supplies()
    way, sorry = pages.way(boards, wish)
    groups = pages.part(pages.groups, boards, way, folder) if way else ""
    (folder / FIRST).write_text(pages.all(boards, top, rest, old), encoding="utf-8")
    for one in pages.supply:
        (folder / SUPPLY[one[0]]).write_text(pages.around(one[1], f"<h1>{escape(one[1])}</h1>{one[3]}", supplies=[one]), encoding="utf-8")
    (folder / SURE).write_text(pages.sure(boards), encoding="utf-8")
    pages.read = pages.how_read()
    (folder / READ).write_text(pages.around("How your files were read", f"<h1>How your files were read</h1><p class=quiet>{escape(pages.read[0])}</p>{pages.read[2]}"), encoding="utf-8")
    (run.folder / "start.html").write_text(pages.begin(boards, top, len(rest) + len(old), groups, sorry), encoding="utf-8")            # the last one, so that it is only there if the others are


def called(way):
    return way["name"].lower()


class Pages(Page):
    """The same parts as in the one file, put together in another way."""

    def way(self, boards, wish):
        """The names that get a page each: what a person asked for, or else the names that most numbers have. Those out of a list come first, such as the family of an item, and the item itself comes last."""
        ways, sorry = {}, ""
        for board in boards:
            for place, way in enumerate(board["ways"]):
                ways.setdefault(way["key"], []).append((place, way))
        size = lambda key: len({n for _, w in ways[key] for n in w["names"]})
        if wish not in ("separate", ""):
            asked = [key for key, some in ways.items() if any(wish in (called(w), plural(called(w))) for _, w in some)]
            if asked and 1 < size(asked[0]) <= MOST:
                return (asked[0], ways[asked[0]][0][1]), ""
            sorry = f"There is no page for each “{wish}”, because " + (f"there are {size(asked[0])} of them. It can be 2 to {MOST}." if asked else "no number on the dashboard can be split by a column with that name.")
        fine = [key for key in ways if 1 < size(key) <= MANY]
        best = min(fine, key=lambda key: (-len(ways[key]), ways[key][0][1]["own"], ways[key][0][0]), default=None)
        return (best, ways[best][0][1]) if best else None, sorry

    def around(self, title, body, boards=(), focus=(), supplies=()):
        """A page in the folder, with the way back."""
        there = [("../page.html", "Start"), (FIRST, "Dashboard"), *((SUPPLY[id_], name) for id_, name, *_ in self.supply), (READ, "How your files were read"), (SURE, "How sure is it?")]
        out = self.document(title, "<nav>" + "".join(f"<a href='{to}'>{name}</a>" for to, name in there if name != title) + "</nav>" + body, boards, focus, supplies)
        self.charts = []                        # the next page has its own
        return out

    def all(self, boards, top, rest, old):
        lines = self.unsure(self.lines(top)) + self.folded(rest, old)
        return self.around("Dashboard", self.dashboard("Dashboard", lines, self.part(self.how_many, self.told) + self.part(self.plans)), boards, self.part(self.focus, boards) or [])

    def sure(self, boards):
        return self.around("How sure is it?", f"<h1>How sure is it?</h1><p class=quiet>{self.upto()}</p>" + "".join(f"<h2>{escape(name)}</h2>{inside}" for name, inside in self.trust(boards) if inside))

    def groups(self, boards, way, folder):
        """A page for each name, and the table that leads to them, the largest first."""
        (key, first), rows, taken = way, [], {FIRST, READ, SURE, *SUPPLY.values()}
        focus = [f for f in self.part(self.focus, boards) or [] if f[0] != key]
        names = sorted({n for b in boards for w in b["ways"] if w["key"] == key for n in w["names"]})
        lead = min((b for b in boards if any(w["key"] == key for w in b["ways"])), key=lambda b: (b["level"], -b["things"]))            # what is known in most detail, such as the sales
        for name in names:
            title = start(one_of(first["column"], name))
            mine = [x for b in boards if (x := part(b, key, name))]
            lines = [r for r in self.told.itertuples() if r.kind not in ("count", "yours", "asked") and self.about(boards, r, key, name)]
            file = base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "page"
            again = 1
            while (file := f"{base}{f'-{again}' if again > 1 else ''}.html") in taken:
                again += 1
            taken.add(file)
            without = [b["name"] for b in boards if not any(w["key"] == key for w in b["ways"])]
            above = f"<p class=quiet>{escape('These cannot be split by ' + called(first) + ', so they are only on the dashboard: ' + ', '.join(without) + '.')}</p>" if without else ""
            body = self.dashboard(title, self.lines(lines) or f"<p>Nothing stands out for {escape(title[0].lower() + title[1:])} by itself.</p>", above=above)
            (folder / file).write_text(self.around(title, body, mine, focus), encoding="utf-8")
            own = next((b for b in mine if b["number"] == lead["number"]), None)
            rows.append((file, title, len(lines), *(figures(own) if own else (None,) * 3)))
        rows.sort(key=lambda r: -(r[3] or 0))
        weeks = period(lead["step"]).removeprefix("in ")                                       # 4 weeks, or a month
        head = [start(called(first)), f"{start(lead['name'])} {'now' if lead['level'] else f'in {weeks}'}", "A year ago", f"In {weeks}" if lead["level"] else f"Next {weeks.removeprefix('a ')}", "Lines about it"]
        said = table(head, [[f"\0{k}", *("" if v is None else amount(v) for v in r[3:]), r[2] or ""] for k, r in enumerate(rows)])
        for k, (file, title, *_) in enumerate(rows):
            said = said.replace(f"<td>\0{k}</td>", f"<td><a href='pages/{file}'>{escape(title)}</a></td>")
        return f"<h2>A page for each {escape(called(first))}</h2>{said}<p class=quiet>A page holds nothing about the others, so you can give it to whoever needs it.</p>"

    def about(self, boards, line, key, name):
        """Is this line about this group, and about nothing else?"""
        n = next((b for b in boards if b["number"] == line.number), None)
        columns = [w["column"] for w in n["ways"] if w["key"] == key] if n and line.by else []
        if not columns:
            return False
        number = self.run.number(line.number)
        things = self.run.history(number).columns
        inside = sum(self.run.belongs(number, c, name, things) for c in columns) > 0
        its = self.run.belongs(number, line.by, line.group, things)
        return bool(its.any() and not (its & ~inside).any())

    def begin(self, boards, top, more, groups, sorry):
        """The page to begin with: what to look at first, what is asked, and where the rest is."""
        first = self.lines(top)
        asked, problems = self.part(self.questions) + self.part(self.directions, self.told), self.problems()
        ways = list(dict.fromkeys(called(w) for b in boards for w in b["ways"]))
        numbers = f"{len(boards)} numbers" if len(boards) > 1 else "One number"
        cards = [(FIRST, "Dashboard", f"{numbers}{' that you can filter by ' + ' and '.join(filter(None, [', '.join(ways[:-1]), ways[-1]])) if ways else ''}" + (f", and {more} more {'line' if more == 1 else 'lines'} about them." if more else ".")),
                 *((SUPPLY[id_], name, WHAT[id_]) for id_, name, *_ in self.supply),
                 (READ, "How your files were read", f"{self.read[0]} What every column was taken for, and what was left out."),
                 (SURE, "How sure is it?", "How far off the forecasts usually are, what the swarm believes about your files, and how all of it was checked.")]
        do, stands = self.part(supply.first, self.run, fold), self.unsure(first)
        look = f"<p>{escape(self.read[0])} <a href='pages/{READ}'>See how your files were read</a>.</p>" if self.read[1] else ""
        title = "What to do first" if do else "What stands out"
        body = f"<h1>{title}</h1><p class=quiet>{self.upto()}{' Tap a line to see what is behind it.' if first or do else ''}</p>{look}{f'{do}<h2>What stands out</h2>' if do else ''}{stands}{asked}<h2>A closer look</h2><div class=cards>" + \
            "".join(f"<a class=card href='pages/{to}'><b>{escape(name)}</b><span>{escape(what)}</span></a>" for to, name, what in cards) + "</div>" + groups + \
            (f"<p class=quiet>{escape(sorry)}</p>" if sorry else "") + \
            f"<p class=quiet>To mail everything at once, use <a href='runs/{escape(self.run.folder.name)}/page.html'>all of it in one file</a>.</p>" + \
            fold(f"What went wrong in this run ({len(problems)})", "".join(f"<p>{escape(p)}</p>" for p in problems))
        out = self.document(title, body)
        self.charts = []
        return out


def figures(board):
    """The same numbers as on the card of the dashboard: the last weeks (or how it is now), the same ones a year ago, and the next."""
    x, n, step = opened(board)[0].sum(axis=0, dtype=float), len(board["real"]), board["step"]
    k, year = max(1, round(7 * WEEKS / max(step, 7))), round((364 if step <= 7 else 365.25) / max(step, 7))
    at = lambda end: None if end < (1 if board["level"] else k) or end > len(x) else x[end - 1] if board["level"] else x[end - k:end].sum()
    return at(n), at(n - year), at(n + k)
