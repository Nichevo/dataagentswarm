"""How your files were read: a part of the page for each file, with its first lines next to what they were taken for. It is not an agent, and only shows what the agents wrote down.

It is there for one reason: whoever looks at it should see in half a minute if a file was read in the wrong way.
"""
from html import escape

import pandas as pd

from .tools.words import a_list, date, start

FACTS, NAMES, WIDE = 400, 3, 150                # files at most, names of files in one line, and letters of a line
KINDS = {"when": "the date", "thing": "who, what or where", "amount": "an amount: it adds up over time", "level": "a level: how much there is at one moment", "ahead": "known in advance, such as a plan",
         "state": "how far it is, such as “delivered”", "named": "the name of a day", "fixed": "a number that belongs to the line"}
WORDS = {"amount": "an amount", "level": "a level", "ahead": "known in advance"}


def used(run):
    """The files that something came out of."""
    out = {*run.read("numbers").file, *run.read("reading").file, *run.read("rules").plan, *run.read("rules")["list"].dropna()}
    links = run.read("connections")
    ways = [str(x).split("|")[0] for x in links.how]
    for name in run.names():
        t = run.table(name)
        if any(x.startswith(name + ".") for x in (*links.number, *links.other)) or name in ways or (t.shape == "facts" or only_today(t)) and linked(run, t):
            out.add(name)
    return out


def only_today(t):
    """Does it say how things are today, and nothing about earlier days?"""
    return t.shape == "series" and t.rows[t.columns("when")[0]].nunique() < 2


def linked(run, t):
    """Is this a list of things that another file knows too?"""
    mine = {run.family(t.name, c) for c in t.columns("thing")}
    return any(run.family(o, c) in mine for o in run.names() if o != t.name for c in run.table(o).columns("thing"))


def says(t):
    """What a file is, in a sentence: one line a week for each store and item, with units (an amount)."""
    numbers = [f"{c.replace('_', ' ')} ({WORDS[t.kind[c]]})" if t.kind[c] in WORDS else c.replace("_", " ") for c in t.columns("amount", "level", "ahead", "fixed") if t.shape != "facts" or t.kind[c] != "fixed"]
    return shape(t) + (f", with {a_list(numbers, 4)}" if numbers and t.shape != "events" else "")


def shape(t):
    """What one line of a file is about."""
    things = [c.replace("_", " ") for c in t.columns("thing")]
    each = f" for each {a_list(things, 5)}" if things else ""
    if t.shape == "series":
        if only_today(t):
            return f"How it is today{each}"
        every = "day" if t.step < 2 else "week" if 6 <= t.step <= 8 else "month" if 27 <= t.step <= 32 else "quarter" if 88 <= t.step <= 93 else "year" if t.step >= 360 else f"{t.step:.0f} days"
        return f"One line a {every}{each}" if not every[0].isdigit() else f"One line every {every}{each}"
    if t.shape == "events":
        return f"One line for each time that something happened{f' to {a_list(things, 5)}' if things else ''}, with the {'dates' if len(t.columns('when', 'ahead')) > 1 else 'date'} {a_list(t.stages(), 4)}"
    return f"A list of {a_list(things, 5)}" if things else "A list"


def asked(run, names):
    """The questions about these files that nobody has answered."""
    q, said = run.questions(), set(run.read("answers").query("answer != ''").question)
    return [r.question for r in q.itertuples() if r.question not in said and (r.about in names or r.about.split(".")[0] in names)]


def files(run):
    """What there is to say about each file, the ones that need a look first: {name, from, use, says, did, first, columns, out, questions}."""
    opened, arranged = run.read("opened").set_index("file"), run.read("arranged").set_index("file")
    names = list(arranged.index) if len(arranged) else list(opened.index)
    known, use, left, columns, guarded = set(run.names()), used(run), run.read("left_out"), run.read("columns"), run.read("guarded")
    first, dated, out = run.read("first"), run.read("dates"), []
    for name in names[:FACTS]:
        parts = [p for p in (arranged.parts[name] if len(arranged) else name).split("|") if p in opened.index]
        about = arranged.loc[name] if len(arranged) else opened.loc[name]
        mine = [n for n in known if n == name or n == f"{name} today" or n.startswith(f"{name}: ")]                     # some files become more than one table
        rows = [(c.column if n == name else f"{c.column} ({n})", KINDS.get(c.kind, c.kind), example(run, n, c.column), c.sure) for n in sorted(mine) for c in columns[columns.file == n].itertuples()]
        t = run.table(sorted(mine)[0]) if mine else None
        dates = [d for n in mine for d in ([run.table(n).rows[c].min() for c in run.table(n).columns("when")] + [run.table(n).rows[c].max() for c in run.table(n).columns("when")]) if pd.notna(d)]
        out.append(dict(name=name, of=[opened.place[p] or p for p in parts], lines=int(about.rows), use=bool(use & set(mine)), says=says(t) if t is not None else "Nobody could make anything of it",
                        dates=(min(dates), max(dates)) if dates else None, did=[d for d in about.did.split("; ") if d] + list(dated.said[dated.file.isin(parts)]), first=list(first.text[first.file == parts[0]]) if parts else [], columns=rows,
                        out=[(r.column, r.why) for r in left[left.file.isin([name, *mine])].itertuples()], questions=asked(run, {name, *parts, *mine}),
                        guard=[f"{r.what}. {start(r.then)}" for r in guarded[(guarded.file == name) & (guarded.what != "")].itertuples()]))
    return sorted(out, key=lambda f: (f["use"], not f["questions"], f["name"]))


def example(run, name, column):
    """The last thing that is written in a column, to see if it was read right."""
    x = run.table(name).rows[column].dropna()
    if not len(x):
        return ""
    x = x.iloc[-1]
    return date(x) if isinstance(x, pd.Timestamp) else f"{x:,.6g}" if isinstance(x, float) else str(x)


def unread(run, all_):
    """Files that could not even be opened, or that hold no table: the questions that name no file that was read."""
    seen = {q for f in all_ for q in f["questions"]}
    q = run.questions()
    return [r.question for r in q[q.agent.isin(["Opener", "Arranger"])].itertuples() if r.question not in seen]


def short(run):
    """One line for the first page: is there anything wrong with how the files were read?"""
    all_ = files(run)
    none, not_used, sorry = unread(run, all_), [f["name"] for f in all_ if not f["use"]], ""
    many = f"{len(all_)} files were read" if len(all_) != 1 else "One file was read"
    if none:
        sorry = f", and {len(none)} could not be"
    wait = sum("last good one" in g for f in all_ for g in f["guard"])
    held = f" For {wait} of them the one of last time is used, until you answer a question." if wait else ""
    return f"{many}{sorry}. " + (f"Nothing came out of {a_list(not_used)}." if not_used else "All of them are used.") + held, bool(none or not_used or wait)


def page(run, table):
    """All files, each with its first lines and what they were taken for."""
    all_ = files(run)
    out = [f"<p>{escape(q)}</p>" for q in unread(run, all_)]
    for f in all_:
        of = [x for x in f["of"] if x.rsplit(".", 1)[0] != f["name"] or len(f["of"]) > 1]
        about = [f"{f['lines']:,} {'line' if f['lines'] == 1 else 'lines'}" + (f" out of {a_list(of, NAMES)}" if of else ""), f"{date(f['dates'][0])} to {date(f['dates'][1])}" if f["dates"] else ""]
        body = [f"<p>{escape(q)}</p>" for q in f["questions"] + f["guard"]]
        body.append(f"<p>{escape(f['says'])}. {escape(', '.join(filter(None, about)))}.</p>")
        if f["did"]:
            body.append(f"<p>What was done to it: {escape('; '.join(f['did']))}.</p>")
        if f["first"]:
            lines = "\n".join(x[:WIDE] + ("…" if len(x) > WIDE else "") for x in f["first"])
            body.append(f"<p class=quiet>How it begins:</p><div class=scroll><pre>{escape(lines)}</pre></div>")
        if f["columns"]:
            body.append(table(["Column", "Taken for", "The last one"], [[c, what + ("" if sure == "yes" else ". Not sure"), last] for c, what, last, sure in f["columns"]], (0, 1, 2)))
        if f["out"]:
            body.append(f"<p class=quiet>Not looked at: {escape('; '.join(f'{c} ({why})' for c, why in f['out']))}.</p>")
        flag = " <b class=flag>Please look</b>" if f["questions"] or not f["use"] or any("last good one" in g for g in f["guard"]) else ""
        out.append(f"<details{' open' if flag else ''}><summary>{escape(f['name'])}{flag}<br><span class=quiet>{escape(f['says'])}</span></summary><div class=more>{''.join(body)}</div></details>")
    if all_:
        out.append("<p class=quiet>If a column was taken for something else than it is, add a line to memory.csv: the kind is “column”, about is the file and the column, as in “sales.units”, and yours is one of these words: "
                   f"{', '.join(k for k in KINDS if k not in ('when', 'named'))}. If a file was not read right, its layout may be new to the swarm.</p>")
    return "".join(out)
