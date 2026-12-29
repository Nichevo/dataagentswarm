"""The shared folder of a run: plain tables that any agent can write, and any other can read. `HOLDS` says what is in each.

    run.write("counts", rows)
    run.read("counts")                      an empty table with the right columns if nobody wrote it
    run.ask("Reader", "sales", "Is ...?")   a question for a person
"""
import os
import re
import time
import zlib
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

EACH_STEP = "every single number"               # the other thing that can count, in place of the total of four weeks
YES, NO = {"yes", "y", "yep", "yeah", "ok", "okay", "fine", "right", "correct"}, {"no", "n", "nope", "wrong"}
WORTH, PART = 1.5, .5                           # seconds. Less work than this is not worth it to call for help, and each part should have at least this much
LARGE = 200_000                                 # rows. A larger table of yours is only kept in the quick format, which other programs cannot open
# What each table in the folder holds. @ is a date and # a number. The first word of each group is the agent that writes it.
HOLDS = {
    # Opener
    "opened": "file rows# columns# did place",
    "first": "file line# text",
    # Date reader. What it did with the dates in a column
    "dates": "file column said",
    # Arranger. `parts` are the names of the opened files that it is made of
    "arranged": "file rows# columns# did parts",
    # Runner, and the Reader for the day
    "about": "name value",
    # A person. Questions of earlier runs, with the answers, from questions.csv in the private folder
    "answers": "about question answer",
    # The same person. The lines of directions.csv
    "asked": "line# do number who value first until",
    # Reader. The rows of your files are in the folder `rows`
    "tables": "file shape step# rows# first@ last@",
    "columns": "file column kind sure",
    "left_out": "file column why",
    # Guard
    "guarded": "file what then",
    # Listener, and the Adjuster for what came of it. The adjusted forecasts are in the folder `tried` too
    "directions": "line# do number by group value amount# first@ until@ said wrong",
    "directed": "number file",
    "followed": "line# do number by group said instead asks words more wrong",
    # List checker
    "mistakes": "file thing thing_column column value probably sure# why used",
    # Linker, Join checker
    "things": "file column family",
    "rewritten": "file column says",
    "unmatched": "file column other missing# of# share# examples",
    # Successor
    "successors": "family number column new old since@ sure# how",
    # Measurer
    "sizes": "thing m3# kilos# source",
    "measures": "number what now# year_ago# next# guessed# note",
    # Counter
    "counts": "what file column by group now# year_ago# five_years_ago#",
    # Connector
    "connections": "kind number other things size# strength# how",
    # Judge. The first one says what is worth a forecast. The others are written for each number apart
    "numbers": "number file column when things events kind step# many# leans_on",
    "tries": "number method day@ quick",
    "marks": "number method day@ quick miss# lean# typical# totals# steps# file",
    "chosen": "number method miss# lean# why days# file",
    # Forecaster. The forecasts are in the folder `tried`
    "offers": "number method kind",
    "notes": "what",                            # what the person should know about the run itself
    # Timer
    "waits": "file from to method typical# late# off# open#",
    "expected": "file to row things started@ promised@ expected@",
    "given_up": "file to row# column word",
    "waits_by_group": "file to column group typical# before# many#",
    # Mapper. The first one says which file and column is what, and the others are the map
    "reading": "what file column",
    "places": "place role items# about",
    "links": "item from to share# by",
    "ways": "from to by share# many# low# days# high# freight#",
    "recipes": "into part much#",
    # Map checker, Shipper, Rehearser, Planner
    "gaps": "item place week@ pieces# share#",
    "map_checked": "place adds_up# weeks#",
    "arrivals": "item from to by pieces# ordered@ low@ middle@ high@",
    "rehearsed": "day@ weeks# off# repeat_off# holds# links#",
    "plan": "what item from to by low# middle# high# before# soon_low# soon# soon_high# fast#",
    "plan_weeks": "what item from to week@ low# middle# high# ago#",
    "short": "item place chance# soon# week@ pieces# stock# coming#",
    # Stock watcher
    "runs_out": "number thing item place chance# day@ stock# coming# pieces# why",
    # Excess finder. `sells` is what should be sold in the weeks that the forecast covers, `high` what it is at most, and `left` how many pieces are still there after those weeks even then
    "too_much": "number thing by item place kind taken stock# coming# sells# high# weeks# left# chance# last@ why",
    # Splitter
    "splits": "how cost# saves# missed_in_a_day# missed_slowly#",
    "split_links": "how item from to share# by pieces#",
    "stops": "how plant store missed# after# pieces#",
    # Rule learner: how the planning system behind your own plan works, how much of the plan those rules write again, and where the plan does something else than a list says
    "rules": "plan who says right# list",
    # Comparer: what goes into your plan that the files do not bear out, with the lines that it changes, or that have to start earlier. Then the lines that would come out different, with how much more
    # they have than their own rules would give, and also step by step
    "causes": "cause# kind by group from@ until@ theirs# ours# low# high# lean# lines#",
    "differs": "line# plan what item place size# from@ until@ theirs# ours# cause# hand#",
    "differs_steps": "line# from@ theirs# ours#",
    # Adviser
    "advice": "kind weight# text why item place",
    # Memory, Examiner. The first one is how it was at the start of this run, with whatever a person changed, and `memory` how it is at the end
    "beliefs": "kind about says expects# score# tests since@ checked@ yours",
    "examined": "kind about says held note",
    "removed": "kind about says",
    "memory": "kind about says expects# score# tests since@ checked@ yours",
    # Tracker, Slicer
    "changes": "what number by group was now size# since@ why",
    "slices": "number by group last# next# year_ago# share# miss# one_by_one# lean# below# above# low# high# tells",
    # Scorekeeper. What this run says about every date to come is in the folder `told`. `came_true` holds what earlier runs said next to what came, over the days that are known by now:
    # a forecast as a total, with how far off it was thing by thing and how far the simplest rule was, and the things on a list that it was right about, out of how many
    "told": "number file",
    "came_true": "kind day@ number days# whole said# real# low# high# off# simple# right# of# all#",
    # Prober
    "could": "number other none# planned# most# since@",
    # Dashboard maker, Dashboard checker. The numbers themselves are in the folder `board`
    "boards": "number file",
    "boards_checked": "number fine why",
    # Runner
    "problems": "what",
    # Storyteller, Story checker. A line makes one or more claims, and `words` are the words in the line that hold the answer
    "story": "line kind rank# number by group text instead told",
    "claims": "line asks number by group words more",
    "checked": "line fine why",
}


class Cut(BaseException):
    """Stops a job, because others should do a part of it first, or because a helper has done its part. It is no error, so nobody may catch it with those."""


def alone(what, things, work, heavy=False):
    """The same as `Folder.share`, for when there is nobody to help."""
    return [work(x) for x in things]


class Folder:
    whole = job = None                          # `job` says how a desk wants the job done: how many could help, and which part is for this one, see `share`

    def __init__(self, folder):
        self.folder, self.kept = Path(folder), {}

    def share(self, what, things, work, heavy=False):
        """[work(x) for x in things]. If this turns out to take long and there are cores with nothing to do, others help: each of them does this same job until it gets here, and then only its part of
        the things that are left. So everything until here has to go the same way each time, and `work` may only return something. A part that a helper could not finish is done here after all.
        Work that is `heavy` is shared right away, even if there is enough to do for everybody, because otherwise they all wait for it at the end."""
        job, things = (self.whole or self).job, list(things)
        if job is None or job.inside or len(things) < 2:
            return alone(what, things, work)
        many, helps = job.cut.get(what, 0), job.mine is not None and job.mine[0] == what
        file = lambda part: job.folder / f"{slug(what)}-{part}.quick"
        job.inside = True                       # what is shared inside of this is not shared any further
        done, began = pd.read_pickle(file("begun")) if many and file("begun").exists() else [], time.perf_counter()
        if not many:
            may = job.mine is None and job.hands > 1 and (heavy or job.idle)
            for k, x in enumerate(things):
                left = (time.perf_counter() - began) / max(k, 1) * (len(things) - k)
                if may and len(things) - k > 1 and (heavy or left > WORTH):
                    if done:
                        self.leave(done, file("begun"))
                    raise Cut(what, min(len(things) - k, job.hands, len(things) if heavy else max(int(left / PART), 2)))
                done.append(work(x))
        rest = things[len(done):]
        part = lambda k: alone(what, rest[k::many], work)
        if helps:
            self.leave(part(job.mine[1]), file(job.mine[1]))
            raise Cut
        parts = [pd.read_pickle(file(k)) if file(k).exists() else part(k) for k in range(many)]
        job.inside = False
        return done + [parts[k % many][k // many] for k in range(len(rest))]

    def leave(self, said, file):
        file.parent.mkdir(parents=True, exist_ok=True)
        with at_once(file) as out:
            pd.to_pickle(said, out)

    def helps(self):
        """Does this agent only do a part of a job of somebody else? Then it leaves nothing in the folder but that part."""
        job = (self.whole or self).job
        return job is not None and job.mine is not None

    # Plain tables

    def files(self):
        """The names of the tables in the folder `text`, as the Arranger left them, or else as the Opener did."""
        return list((self.read("arranged") if len(self.read("arranged")) else self.read("opened")).file)

    def read(self, name, part=""):
        """A table that some agent wrote. If it was written in parts, all of them together, or only one."""
        file, parts = self.folder / name / f"{part}.csv" if part else self.folder / f"{name}.csv", sorted((self.folder / name).glob("*.csv"))
        if not part and parts:
            return pd.concat([self.read(name, f.stem) for f in parts], ignore_index=True)
        try:
            when = file.stat()
        except FileNotFoundError:
            when = None
        stamp = when and (when.st_mtime_ns, when.st_size)
        if self.kept.get(("table", file), (0,))[0] != stamp:    # it is only opened again if it has changed
            self.kept["table", file] = stamp, self.open(file, HOLDS[name].split(), when is not None)
        return self.kept["table", file][1].copy(deep=False)

    def open(self, file, columns, there):
        plain, dates = [c.strip("#@") for c in columns], [c[:-1] for c in columns if c[-1] == "@"]
        rows = pd.read_csv(file, dtype={c: str for c in plain if c + "#" not in columns}, keep_default_na=False, na_values={c[:-1]: [""] for c in columns if c[-1] == "#"}) if there else ()
        if not len(rows):
            return pd.DataFrame({c.strip("#@"): pd.Series(dtype=float if c[-1] == "#" else "datetime64[ns]" if c[-1] == "@" else object) for c in columns})
        for c in dates:
            rows[c] = pd.to_datetime(rows[c], errors="coerce")
        return rows.reindex(columns=plain)

    def write(self, name, rows, part=""):
        """Leaves a table for the others. Agents that work side by side each write a part of their own."""
        if self.helps():
            return
        plain = [c.strip("#@") for c in HOLDS[name].split()]
        rows = pd.DataFrame(rows, columns=None if isinstance(rows, pd.DataFrame) else plain).reindex(columns=plain)
        file = self.folder / name / f"{part}.csv" if part else self.folder / f"{name}.csv"
        file.parent.mkdir(exist_ok=True)
        with at_once(file) as part:
            rows.to_csv(part, index=False, float_format="%.8g", date_format="%Y-%m-%d")

    def ask(self, agent, about, question):
        """A question for a person. Each agent has a file of its own, so that two of them never write in the same one."""
        if self.helps():
            return
        file = self.folder / "questions" / f"{agent}.csv"
        file.parent.mkdir(exist_ok=True)
        old = pd.read_csv(file, dtype=str, keep_default_na=False) if file.exists() else pd.DataFrame(columns=["about", "question"])
        if question not in set(old.question):
            pd.concat([old, pd.DataFrame([dict(about=about, question=question)])]).to_csv(file, index=False)

    def answer(self, question):
        """What a person said about this question, in small letters, or nothing. “Yes, that is right.” is yes, and “No!” is no."""
        said = self.read("answers")
        text = next((a.strip().lower() for a in said.answer[said.question == question] if a.strip()), "")
        word = re.match(r"[a-z]*", text).group()
        rest = text[len(word):]
        plain = word in YES | NO and (not rest or rest[0] in ",.!;:" or rest[0] == " " and word in ("yes", "no"))
        return ("yes" if word in YES else "no") if plain else text

    def questions(self):
        files = sorted((self.folder / "questions").glob("*.csv"))
        return pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False).assign(agent=f.stem) for f in files] or [pd.DataFrame(columns=["about", "question", "agent"])], ignore_index=True)

    def about(self, name, otherwise=""):
        return dict(self.read("about").to_numpy()).get(name, otherwise)

    def earlier_runs(self):
        """The runs before this one, the newest first."""
        order = lambda f: (f.name[:10], len(f.name), f.name)            # 2026-06-29, then 2026-06-29-2, and 2026-06-29-10 after 2026-06-29-9
        here = [f for f in self.folder.parent.iterdir() if (f / "about.csv").exists() and order(f) < order(self.folder)] if self.about("keep") else []
        return [type(self)(f) for f in sorted(here, key=order, reverse=True)]

    def taken_out(self):
        """The lines that a person took out of the memory: they were there at the end of the last run, and are not in the file any more."""
        kept, here = ({(r.kind, r.about, r.says) for r in self.read(name).itertuples()} for name in ("removed", "beliefs"))
        if not here:                                            # a memory that is gone altogether is a fresh start
            return kept
        last = next((r for r in self.earlier_runs() if len(r.read("memory"))), None)
        return kept - here | ({(b.kind, b.about, b.says) for b in last.read("memory").itertuples() if b.kind == "link"} - here if last is not None else set())

    @property
    def ahead(self):
        """How many days to look ahead."""
        return int(self.about("days ahead", 84))

    @property
    def each_step(self):
        """What counts. Normally that four weeks together are right and that a forecast does not lean to one side, because stock needs that. A person can choose that every single number counts, as in most competitions."""
        return self.about("what counts").strip().lower() == EACH_STEP

    def note(self, name, value):
        """Something about the whole run, such as the last day that the files know about."""
        self.write("about", list(({**dict(self.read("about").to_numpy()), name: str(value)}).items()))


@contextmanager
def at_once(file):
    """Nobody ever opens half a file: it is written next to its place, and only put there when it is complete."""
    part = file.with_name(f"{file.name}.{os.getpid()}.part")            # two agents can be busy with the same file
    yield part
    for _ in range(100):
        try:
            return part.replace(file)
        except PermissionError:                 # on Windows, for as long as somebody else reads the old one
            time.sleep(.05)
    part.replace(file)


def save(folder, name, rows):
    """One table in two copies: a plain one, unless it is very large, and one that opens quickly."""
    folder.mkdir(exist_ok=True)
    with at_once(folder / f"{slug(name)}.quick") as part:
        rows.to_pickle(part)
    if len(rows) <= LARGE:
        with at_once(folder / f"{slug(name)}.csv") as part:
            rows.to_csv(part, index=False, float_format="%.10g", date_format="%Y-%m-%d")


def load(folder, name):
    """The table, and whether that is the quick copy. The plain one has nothing but text in it."""
    try:
        return pd.read_pickle(folder / f"{slug(name)}.quick"), True
    except Exception:
        return pd.read_csv(folder / f"{slug(name)}.csv", dtype=str, keep_default_na=False), False


def slug(name):
    """A name that any computer accepts for a file."""
    clean = re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-")[:60]
    return clean if clean == str(name) else f"{clean}-{zlib.crc32(str(name).encode()):08x}"
