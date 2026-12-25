"""One run of both swarms, cut into small jobs that many brains can do side by side.

The brains are the ones of ../any-data. Nothing is added to what they can do. Here it only says which job needs which other one:

    Planner         makes the work list: what to do about each number, why, and what can wait if there is little time
    Reader          reads the files, one at a time, and then fits them together
    Connector       one look at a time for how files hang together
    Memory          tests what it knew, takes in what is new
    Scout           with many things: a quick look with every method, at a small part of them
    Maker           tries one method for one number, on earlier days
    Challenger      tries to beat the best of those with one more thing
    Splitter        shares a number from above, such as a target for a region or for next year, out over everything below it
    Reviewer        looks back at what the chosen method would have said on each earlier day, and works out how far off it is
    Storyteller     writes the lines for the page
    Story checker   works out every claim in them again, from the tables as they were read, with its own code

Choosing between the tries is so little work that the runner does it itself. The answers are the same, to the last digit, as when one
brain does everything one after the other: see test_running.py.
"""
import mmap
import os
import pickle
import shutil
import sys
import time
from copy import copy
from html import escape
from pathlib import Path
from types import SimpleNamespace
from zlib import crc32

import numpy as np
import pandas as pd

CORE = Path(__file__).resolve().parent.parent / "any-data"
sys.path[:0] = [str(p) for p in (CORE, Path(__file__).resolve().parent) if str(p) not in sys.path]
from allocating import Allocator, numbers_from_above                                                      # noqa: E402
from answering import EARLIER, EVERY_YEAR, YEAR_AGO, IN_ADVANCE, MODELS, MONTH, QUICK, READY, TOGETHER, TOLD, TOTALS, VOTE, HALFWAY, DOWN, Forecaster, decide, how_long as choose_wait, how_long_tools, score, skills, tried_on, with_context           # noqa: E402
from checking import Checker                                                                             # noqa: E402
from connecting import LOOKS, Data, connect, looks                                                       # noqa: E402
from opening import TooHard, open_table                                                                  # noqa: E402
from page import Page                                                                                    # noqa: E402
from planning import LEANS, Planner                                                                      # noqa: E402
from reading import Grid, first_look, read, stages                                                       # noqa: E402
from paper import put_away, tidy_up                                                                       # noqa: E402
from remembering import GROWN, Memory, named, say                                                    # noqa: E402
from rules import EVERYONE, Rules                                                                        # noqa: E402
from running import CannotGoOn, Job, Plan, Runner, cores, measure                                        # noqa: E402
from telling import Storyteller                                                                          # noqa: E402
from watching import Past, summary                                                                       # noqa: E402
import doing                                                                                             # noqa: E402
import libraries                                                                                         # noqa: E402
from writing import about_number, looking_back, tables_of, ways_of, write                                # noqa: E402

TRY = ("Scout", "Maker", "Challenger")
BRAINS = {"Reader": "reads your files, and works out what each column is",
          "Connector": "looks for how the files hang together",
          "Memory": "keeps what was learned, and its score",
          "Scout": "takes a quick look at a small part of your items with every method, so that the detailed work is only done where it is close",
          "Maker": "makes an answer for one number, for everything, with one method",
          "Challenger": "tries to beat that answer, by taking more into account",
          "Splitter": "shares a number from above, such as a target for a region or a whole year, out over everything below it",
          "Reviewer": "works out how far off the chosen answer is, for everything, each group and each thing",
          "Storyteller": "picks what a person should see first, and writes it down",
          "Story checker": "works every claim in the story out again from your files"}
SPLIT = "share out numbers from above"
THINGS = {"Scout": QUICK}                       # how many things are enough for a quick look. With 0, every method is tried on everything
METHODS = {"in and out": (["Connector"], "a level changes by what comes in and what goes out"),
           "goes into": (["Connector"], "one thing is made of another"),
           "plan for": (["Connector"], "something was planned, and then really happened"),
           "moves": (["Connector"], "an outside influence, such as a promotion or the weather"),
           "recent average": (TRY, "the average of the last eight weeks"),
           "stays as it is": (TRY, "the last number"),
           "pattern of everything": (TRY, "one shape of the week and the year for all things together"),
           "pattern of each group": (TRY, "one shape for each group in your files, such as a family"),
           "pattern of each group it found": (TRY, "one shape for things that turned out to move alike"),
           "pattern of each one": (TRY, "each thing has its own shape"),
           "the plan, corrected": (TRY, "what was planned, times the usual ratio of real to planned"),
           "what it goes into or comes from": (TRY, "worked out from another number, such as materials from production"),
           "what comes in and goes out": (TRY, "the level now, plus what comes in, minus what goes out"),
           EVERY_YEAR: (TRY, "a few days or weeks that are different every year"),
           YEAR_AGO: (TRY, "how large the group was at the same time a year ago"),
           VOTE: (TRY, "four ways to go on, each with a say as large as its record"),
           TOGETHER: (TRY, "one model that learns from all things at once. It takes the most time, and needs LightGBM"),
           READY: (TRY, "a small model that others have trained on thousands of other series. It runs on your PC, and needs onnxruntime"),
           TOLD: (TRY, "the same one, and it also sees what is known in advance, such as promotions"),
           TOTALS: (TRY, "a model for the totals of groups, such as a department in a shop. The things are put right so that they add up to it. It needs LightGBM"),
           HALFWAY: (TRY, "the average of forecasting the total and sharing it out, and forecasting one by one. For files that are too small for the model of the totals"),
           DOWN: (TRY, "forecasts the total and shares it out. It only gets the job if it did much better than one by one"),
           IN_ADVANCE: (TRY, "promotions, holidays and other things that are known before they happen"),
           "how long it takes": (TRY, "for deliveries, repairs and other things that start and end"),
           "check every claim": (["Story checker"], "always"),
           SPLIT: (["Splitter"], "a target for a region, a family or a year becomes a number for each thing in each week")}
FEW = 4                                         # lines of the story to check in one job
LINE = 25                                       # letters in a line of a file, to guess how many lines there are
CUT = 200_000                                   # rows. A detailed look at a larger number than this is cut into jobs of one earlier day
KEEP = 60                                       # runs of which every job is kept. Of the others, the line in runs.csv stays
DAYS = 4                                        # earlier days that the reviewer looks back at, at most
NOT_DONE = "not done"


# At a desk. Everything a job needs is loaded once, and stays on the desk for the next job

ON_DESK = {}


def keep(out, name, what):
    """Puts something on the table in the middle, for the other brains. Tables of numbers go in a file of their own, which all of them look at together."""
    file, large, places, at, mine = Path(out) / "desk" / f"{name}.pickle", [], [], 0, f".{os.getpid()}"       # two brains may put down the same thing at the same time
    file.parent.mkdir(parents=True, exist_ok=True)
    small = pickle.dumps(what, protocol=5, buffer_callback=large.append)
    with open(f"{file}{mine}.tables", "wb") as f:
        for x in map(pickle.PickleBuffer.raw, large):
            f.write(bytes(-at % 64))                            # numbers have to start at a round place
            at += -at % 64
            places.append((at, x.nbytes))
            at += f.write(x)
    Path(f"{file}{mine}").write_bytes(pickle.dumps((small, places)))
    Path(f"{file}{mine}.tables").replace(f"{file}.tables")
    Path(f"{file}{mine}").replace(file)


def fetch(out, name):
    """What another brain left on the table in the middle. Its tables of numbers are not read, and not copied either: this brain looks at the same ones as all others."""
    file = Path(out) / "desk" / f"{name}.pickle"
    small, places = pickle.loads(file.read_bytes())
    if not places or not places[-1][0] + places[-1][1]:
        return pickle.loads(small, buffers=[b""] * len(places))
    with open(f"{file}.tables", "rb") as f:
        all_ = memoryview(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ))
    return pickle.loads(small, buffers=[all_[at:at + size] for at, size in places])


def take(out, name):
    if (out, name) not in ON_DESK:
        if name == "ready":                     # what was only needed to look for connections can go
            ON_DESK.pop((out, "read"), None)
        ON_DESK[out, name] = fetch(out, name)
    return ON_DESK[out, name]


def in_order(folder):
    return sorted(Path(folder).glob("*.csv"), key=lambda f: f.stem)


def look_at(out, file):
    """The first look at one file, which is most of the work of reading it. Returns what had to be worked out to open it, or a question if a person has to look."""
    try:
        raw, did = open_table(file)
    except TooHard as question:
        return str(question)
    keep(out, f"file-{Path(file).stem}", (raw, first_look(raw)))
    return did


def as_last_time(out, name):
    """Puts the file of the last good run on the table, if there was one."""
    old = [Path(out) / "last-good" / f"file-{name}.pickle{more}" for more in ("", ".tables")]
    if not all(f.exists() for f in old):
        return False
    for f in old:
        shutil.copy(f, Path(out) / "desk" / f.name)
    return True


def fits_in(files, new):
    """Reads the files together. If one of them makes that impossible, it is put aside, and the others go on. The ones that were not there last time are the first to be doubted."""
    together = lambda some: read({name: raw for name, (raw, _) in some.items()}, looks={name: look for name, (_, look) in some.items()})
    try:
        return *together(files), []
    except Exception as error:
        for name in sorted(files, key=lambda name: name not in new):
            try:
                return *together({n: f for n, f in files.items() if n != name}), [name]
            except Exception:
                continue
        raise error


def read_files(folder, out, first=False, aside=()):
    """Reads the files and what is remembered. Returns what is worth a look, with how many rows each look goes through, the names of all files and columns, and what did not fit in."""
    files = {f.stem: fetch(out, f"file-{f.stem}") for f in in_order(folder) if f.stem not in aside}
    memory = Memory.load(out)
    tables, today, strange = fits_in(files, set(files) - {b.about.split(".")[0] for b in memory.beliefs})
    as_read = {t.name: (dict(t.kind), set(t.unsure)) for t in tables}
    data = Data(tables, today)
    memory.recall_kinds(data)
    began = min(t.dates[0] if isinstance(t, Grid) else t.rows[c].min() for t in tables for c in t.columns("when"))
    look = "everything is looked at again" if first else "it is the first time" if memory.looked is None else "there is a new file or column" if memory.never_seen(data) else \
        "there is a quarter more history" if today - began > GROWN * (memory.looked - began) else ""
    keep(out, "read", (data, memory, look, as_read))
    rows = {t.name: t.size for t in data.tables.values()}
    return [(what, where, rows[where if isinstance(where, str) else where.table]) for what, where in looks(data)] if look else [], sum(rows.values()), [name for t in tables for name in (t.name, *(f"{t.name}.{c}" for c in t.heads))], strange


def for_the_checker(out):
    """The tables as they were read, with nothing worked out yet and nothing remembered. The checker takes nothing else from the others."""
    data, *_, as_read = fetch(out, "read")
    tables = [copy(t) for t in data.tables.values()]
    for t in tables:
        t.kind, t.unsure = as_read[t.name]
    return tables, data.today


def look_for(out, what, where):
    return LOOKS[what](take(out, "read")[0], where)


def take_in(out, answers, rules):
    """Tests everything that was remembered on the new rows, adds what is new, and makes everything ready for the forecasts."""
    data, memory, look, _ = take(out, "read")
    if answers is not None:
        memory.learn(data, connect(data, answers))
        memory.recall_kinds(data)
    if memory.last is not None and data.today > memory.last:
        memory.test(data)
        memory.recall_kinds(data)
    found, hints = memory.found(data), memory.hints(data)
    keep(out, "ready", (data, memory, found, hints, look, rules))
    ask = Forecaster(data, found, hints, look)
    numbers = [(n, data.tables[n.table].size, *ask.leans_on(n)) for n in data.numbers("amount", "level")]
    has = {n: bool(hints.get(n, {}).get("method")) for n, *_ in numbers}
    why = {n: look if look else "its method does what it promised" if has[n] else "its method missed by much more than it promised" for n, *_ in numbers}
    return numbers, has, why, bool(look), [(t.name, t.size, look or "method" not in hints.get(t.name, {})) for t in data.tables.values() if t.shape == "events" and len(stages(t)) > 1], \
        list(dict.fromkeys(g.about for g in numbers_from_above(data, set(found["plan"].values())) if rules.allowed(SPLIT, str(g.about))))


def at_desk(out, decided=(), waits=()):
    """The forecaster of this run, with everything that has been decided about the numbers it leans on."""
    data, memory, found, hints, look, rules = take(out, "ready")
    if (out, "forecaster") not in ON_DESK:
        ON_DESK[out, "forecaster"] = Forecaster(data, found, hints, look, allowed=rules.allowed, quick=rules.things("Scout"))
    ask = ON_DESK[out, "forecaster"]
    ask.picks, ask.known, ask.promised, ask.marks, ask.said = {}, {}, {}, {}, Said(out)
    for n, decision in dict(decided).items():
        ask.settle(n, decision)
    ask.memory = {**hints, **{table: dict(method=tool) for table, tool in dict(waits).items()}}
    return SimpleNamespace(data=data, memory=memory, found=found, ask=ask)


def before(out, n):
    """What has to be known before a method can be chosen, and how many earlier days it can be tried on."""
    ask = at_desk(out).ask
    return ask.before(n) | dict(days=len(ask.days(n)))


class Said(dict):
    """What was said about everything, by which method and on which day. It lies on the table in the middle, so that nobody has to be asked the same thing twice."""

    def __init__(self, out, about="said"):
        self.out, self.about = out, about

    def aside(self):
        """The same for a quick look at a part of the things."""
        return Said(self.out, f"{self.about}-of-a-part")

    def name(self, n, tool, day):
        return f"{self.about}-{n}-{day:%Y-%m-%d}-{crc32(repr((n, tool)).encode()):08x}"          # the total of a number has the same name as the number itself, so the name alone will not do

    def there(self, asked):
        return (Path(self.out) / "desk" / f"{self.name(*asked)}.pickle").exists()

    def __setitem__(self, asked, said):
        if not self.there(asked):
            keep(self.out, self.name(*asked), said)
        super().__setitem__(asked, said)

    def get(self, asked):
        if asked not in self and self.there(asked):
            super().__setitem__(asked, fetch(self.out, self.name(*asked)))
        return super().get(asked)


def try_out(out, n, tool, known, quick, day, decided, waits):
    """The marks of one method, on one of the earlier days or on all of them. A quick look is at a part of the things."""
    ask = at_desk(out, decided, waits).ask
    ask.look = False                                            # everything it leans on is known already
    ask.picks.setdefault(n, "recent average")
    return ask.try_out(n, tool, known, quick, day)


def how_long_before(out, table, back):
    """How far off each way to tell how long things take was, some months back."""
    data = at_desk(out).data
    now, groupings = with_context(data, table)
    return tried_on(now, how_long_tools(now, groupings), data.today - pd.Timedelta(days=MONTH * back))


def how_long(out, table, tried=None):
    """Which way to tell how long things take fits this file best, and how many days off it is."""
    ask = at_desk(out).ask
    tool, *_, off = ask.picks[table] = choose_wait(ask.data, table, ask.memory.get(table, {}).get("method"), ask.look, tried)
    return tool, off


def look_back(out, n, day, decided, waits):
    """What the chosen method would have said on one of the earlier days. Each day is a job of its own, so that several brains can do them side by side."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    keep(out, f"back-{n}-{day}", list(looking_back(desk.ask, n, day)))
    return True


def review(out, n, decided, waits):
    """Works out everything that there is to say about one number, and leaves it on paper."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    part = about_number(desk.data, desk.found, desk.ask, n, backs(out, n))
    keep(out, f"part-{n}", part)
    return part["numbers"].iloc[0].to_dict()


def backs(out, n):
    return [said for day in range(DAYS) for said in fetch(out, f"back-{n}-{day}")]


def put_on_paper(out, n, decided, waits):
    """What happened to one number and what is forecast for it, for each thing, in files that also open in Excel."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    for name, table in tables_of(desk.data, desk.ask, n, backs(out, n)).items():
        put_away(Path(out) / name, {say(desk.data, n): table})
    return True


def share_out(out, n, decided, waits):
    """Shares out the numbers from above that are about one number, such as the target of each region for next year."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    above = [g for g in numbers_from_above(desk.data, set(desk.found["plan"].values())) if g.about == n]
    keep(out, f"shared-{n}", Allocator(desk.data, desk.ask, ways_of(out)).share(above))
    return True


def remember(out, decided, waits):
    desk = at_desk(out, decided, {table: tool for table, (tool, _) in waits.items()})
    desk.ask.look = False
    for table, (tool, off) in waits.items():
        desk.ask.picks[table] = (*desk.ask.wait(table)[:3], off)
    desk.memory.remember(desk.data, desk.ask)
    desk.memory.save(out)


def write_down(out, numbers, decided, waits, left_out, shares=(), aside=()):
    """Puts the parts of all numbers together, in the files that the storyteller starts from. A number that is missing is not passed over in silence."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    for name in ("history", "forecast"):
        tidy_up(Path(out) / name, [say(desk.data, n) for n in numbers])
    write(out, desk.data, desk.found, desk.ask, [fetch(out, f"part-{n}") for n in numbers],
          [*aside, *desk.memory.doubts(), *((str(n), f"There is nothing about {n} on this page, because {why}.") for n, why in left_out.items())],
          [s for n in shares if (Path(out) / "desk" / f"shared-{n}.pickle").exists() for s in fetch(out, f"shared-{n}")])


def think_of_lines(out):
    lines = Storyteller(out).lines()
    keep(out, "lines", lines)
    return len(lines)


def check_lines(out, first):
    """Checks a few of the lines, and the simpler line that would take the place of one that is wrong."""
    if (out, "checker") not in ON_DESK:
        ON_DESK[out, "checker"] = Checker(*for_the_checker(out), out)
    checker, wrong = ON_DESK[out, "checker"], {}
    for line in take(out, "lines")[first:first + FEW]:
        while line and line.text not in wrong:
            wrong[line.text] = checker.check(line)
            line = line.instead if wrong[line.text] else None
    return wrong


def tell(out, title, wrong):
    """Makes the page. A line that nobody could check is left out."""
    checker = Checker(*for_the_checker(out), out)
    checker.check = lambda line: wrong.get(line.text, ["this line could not be checked"])
    (Path(out) / "page.html").write_text(Page(Storyteller(out), checker).make(title), encoding="utf-8")


# One run, with everything that is kept about it

def books(out, name):
    """What was written down about earlier runs: jobs.csv has a line for every job, and runs.csv one for every run."""
    file = Path(out) / f"{name}.csv"
    return pd.read_csv(file, keep_default_na=False, na_values={c: [""] for c in ("took", "cpu", "memory", "pace", "rows")}, dtype=dict(needs=str)) if file.exists() else pd.DataFrame()


def run(folder, out, title="What stands out", at_once=None, memory=None, first=False, when=None, kind=Runner):
    """One run of both swarms, by the rules in the folder `out`. Returns what the reviewers say about each number, and everything that was written down."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rules, old, when = Rules(BRAINS, METHODS, THINGS).load(out), books(out, "jobs"), when or pd.Timestamp.now().floor("min")
    missing, most = libraries.missing(), at_once or min(rules.at_once(EVERYONE) or np.inf, max(cores() - 1, 1))              # one core stays free for the person
    shutil.rmtree(out / "desk", ignore_errors=True)             # nothing on the table may be from an earlier run
    runner = kind(rules, Past(old), [CORE, Path(__file__).resolve().parent], int(most), memory or rules.most_memory(EVERYONE))
    most = runner.at_once                                       # fewer, if nobody can see how much memory they take
    number, said, problem = int(old.run.max()) + 1 if len(old) else 1, None, ""
    planner = Planner(out, rules.longest(EVERYONE), int(most), runner.past)
    rules.questions += planner.questions + [text for _, text in missing]
    rules.note_changes(out, number, when)
    try:
        said = runner.run(one_run(folder, out, rules, planner, lambda: time.perf_counter() - runner.began, title, first, [m for m in missing if m[0] == "lightgbm" and not libraries.can_learn()]))
    except CannotGoOn as error:
        problem = str(error)
    jobs = runner.jobs().assign(run=number)
    if said:
        planner.close(jobs, said)
    runs = books(out, "runs")
    limits = {b: rules.at_once(b) for b in BRAINS if rules.at_once(b)}
    line = dict(run=number, when=str(when), **summary(jobs, runner.took, int(most), limits, runner.memory, runner.peak), stopped=problem)
    pd.concat([old[old.run > number - KEEP] if len(old) else old, jobs]).to_csv(out / "jobs.csv", index=False, float_format="%.5g")
    pd.concat([runs, pd.DataFrame([line])]).to_csv(out / "runs.csv", index=False, float_format="%.5g")
    if said:
        chosen = pd.DataFrame(list(said.values()))[["about", "method", "misses_by"]].assign(run=number)
        pd.concat([books(out, "chosen"), chosen]).to_csv(out / "chosen.csv", index=False, float_format="%.5g")
    if said:                                                    # the files as they were opened, in case one of them cannot be used the next time
        shutil.rmtree(out / "last-good", ignore_errors=True)
        (out / "last-good").mkdir()
    for file in (out / "desk").glob("*") if said else ():       # apart from that, only what a PC can be measured with is still needed after a good run
        if file.name.startswith("file-"):
            file.replace(out / "last-good" / file.name)
        elif not file.name.startswith("ready."):
            file.unlink(missing_ok=True)
    if problem and not (out / "page.html").exists():            # there is nothing to tell yet, but a person should know what it is waiting for
        (out / "page.html").write_text(f"<!DOCTYPE html><html lang=en><meta charset=utf-8><title>{escape(title)}</title><body style='font:16px/1.5 system-ui;max-width:40em;margin:3em auto;padding:0 1em'>"
                                       f"<h1>{escape(title)}</h1><h2>Questions for you</h2><p>{escape(problem)}</p></body></html>", encoding="utf-8")
    line["said"] = doing.page(out, rules)
    return SimpleNamespace(said=said, jobs=jobs, line=line, rules=rules, runner=runner, problem=problem)


def measure_pc(out, seconds=3, rounds=3, counts=None):
    """How much this PC gets done with more brains at once, with one of the jobs of the last run. Takes about a minute, and is only needed once for each PC."""
    jobs = books(out, "jobs")
    tries = jobs[jobs.brain.isin(TRY) & (jobs.how == "done") & jobs.skill.str.startswith("pattern")]
    tries = tries[tries.run == tries.run.max()]                 # on a normal day nothing is tried, so this can be a while ago
    if not len(tries):
        raise CannotGoOn("There has to be one full run first")
    job = tries.iloc[(tries.took - .3).abs().argmin()]          # long enough to measure, and short enough to be done often
    n = next(n for n in take(str(out), "ready")[0].numbers("amount", "level") if str(n) == job.about)
    counts = counts or [k for k in (1, 2, 3, 4, 6, 8, 12, 16, 24, 32) if k <= 2 * cores()]
    speed = measure("swarm:try_out", (str(out), n, job.skill, (), {}, {}), [CORE, Path(__file__).resolve().parent], counts, seconds, rounds)
    speed.assign(run=int(jobs.run.max())).to_csv(Path(out) / "hardware.csv", index=False, float_format="%.5g")
    return speed


# In the runner. These are the plans: what has to be done, and what comes after what

def job(brain, do, give, about, method="", **more):
    return Job(brain, f"swarm:{do}", give, str(about), method, **more)


def one_run(folder, out, rules, planner, spent, title="What stands out", first=False, lacks=()):
    """Everything from a folder with files to a page. `lacks` are the questions about this PC. With `first`, everything is looked at again, whatever is remembered. `spent` says how long the run has been going."""
    out = str(out)
    files = in_order(folder)
    looked = yield [job("Reader", "look_at", (out, str(f)), f.name, rows=f.stat().st_size // LINE, otherwise=f"Something in {f.name} is too much for the brains. Can you have a look at it?") for f in files]
    hard = {f.stem: said for f, said in zip(files, looked) if isinstance(said, str)}
    old = [name for name in hard if as_last_time(out, name)]
    aside = [*lacks, *((name, f"{question} {'Until then, the brains use the one of last time.' if name in old else 'Everything else went on without it.'}") for name, question in hard.items())]
    aside += [(f.stem, f"In {f.name}, {what}. Is that all right?") for f, did in zip(files, looked) if not isinstance(did, str) for what in did if "left out" in what]
    if len(hard) - len(old) == len(files):
        raise CannotGoOn(" ".join(["None of the files can be used.", *hard.values()]) if files else "There are no files in the folder")
    (looks_, rows, names, strange), = yield [job("Reader", "read_files", (str(folder), out, first, [name for name in hard if name not in old]), "all files", needed=True)]
    aside += [(name, f"{name} does not go together with the other files. Is it what you expect? Everything else went on without it.") for name in strange]
    rules.look_up(names)
    answers = yield [job("Connector", "look_for", (out, what, where), where, what, rows=many, otherwise=NOT_DONE, extra=True) for what, where, many in looks_]
    answers = {(what, where): answer for (what, where, _), answer in zip(looks_, answers) if answer != NOT_DONE}
    (numbers, has, why, look, tables, above), = yield [job("Memory", "take_in", (out, answers if looks_ else None, rules), "everything it knows", needed=True, rows=rows)]
    known, before = [n for n, *_ in numbers], {}
    for n, many, leans, _ in numbers:
        planner.take_in(n, many, [m for m in leans if m in known], has[n], look, why[n])
    if planner.limit is not None:                               # only then does it have to know what everything would take
        before = dict(zip(known, (yield [job("Maker", "before", (out, n), n, rows=planner.numbers[n]["rows"]) for n in known])))
        for n in known:
            if before[n]:
                planner.possible(n, before[n])
    two = planner.plan(spent())

    waits = {table: Plan(one_wait(out, table, many, look), table) for table, many, look in tables}
    chosen, again, reviews = {}, {}, {}
    for n, many, leans, needs in numbers:                       # one that leans on another waits until that one has its method, unless that one leans on this one too
        given = out, n, many, [m for m in leans if m in known], needs
        chosen[n] = Plan(one_choice(*given, chosen, waits, circle(n, numbers), rules, planner, before.get(n)), f"the method for {n}")
        if two:
            again[n] = Plan(one_choice(*given, again, waits, circle(n, numbers), rules, planner, before.get(n), chosen[n]), f"the second round for {n}")
        reviews[n] = Plan(one_review(out, n, many, again.get(n, chosen[n])), f"the review of {n}")
    yield [*reviews.values(), *waits.values()]
    fine, long = {n: p.answer for n, p in reviews.items() if isinstance(p.answer, tuple)}, {table: p.answer for table, p in waits.items()}
    decided, tools = {n: answer[0] for n, answer in fine.items()}, {table: tool for table, (tool, _) in long.items()}
    shares = [n for n in above if n in decided]
    yield [job("Splitter", "share_out", (out, n, decided, tools), n, SPLIT, rows=dict((m, many) for m, many, *_ in numbers)[n], extra=True) for n in shares]
    yield [job("Reviewer", "write_down", (out, list(decided), decided, tools, {n: p.answer for n, p in reviews.items() if n not in fine}, shares, aside), "all numbers", needed=True, rows=rows),
           job("Memory", "remember", (out, decided, long), "all numbers", needed=True, rows=rows)]
    many, = yield [job("Storyteller", "think_of_lines", (out,), "all lines", needed=True)]
    wrong = yield [job("Story checker", "check_lines", (out, k), f"lines {k + 1} to {min(k + FEW, many)}", "check every claim", rows=rows, otherwise={}) for k in range(0, many, FEW)]
    yield [job("Storyteller", "tell", (out, title, {text: problems for part in wrong for text, problems in part.items()}), "the page", needed=True)]
    return {str(n): said for n, (_, said) in fine.items()}


def circle(n, numbers):
    """The numbers that lean on this one, straight or through others. If this one leans on them as well, somebody has to go first."""
    leans, found, todo = {m: set(on) for m, _, on, _ in numbers}, set(), [n]
    while todo:
        new = {m for m, on in leans.items() if todo[-1] in on} - found
        todo.pop()
        found |= new
        todo += new
    return found


def one_wait(out, table, rows, look):
    """Chooses the way to tell how long things take. For a large file, each of the earlier months is a job of its own."""
    way = dict(method="how long it takes", rows=rows)
    if look and rows >= CUT:
        first = job("Maker", "how_long_before", (out, table, EARLIER[0]), table, otherwise={}, **way)
        tried = yield [first] + [job("Maker", "how_long_before", (out, table, back), table, otherwise={}, piece_of=first, **way) for back in EARLIER[1:]]
        answer, = yield [job("Maker", "how_long", (out, table, tried), table, otherwise=("usual time", 0.), piece_of=first, **way)]
    else:
        answer, = yield [job("Maker", "how_long", (out, table), table, otherwise=("usual time", 0.), **way)]
    return answer


def one_review(out, n, rows, chosen):
    """Has everything worked out with the chosen method. Returns the decision and what the reviewer says, or in words why there is none."""
    answer, = yield [chosen]
    if isinstance(answer, str):
        return answer
    decision, decided, long = answer
    given = {**decided, n: decision}, long
    done = yield [job("Reviewer", "look_back", (out, n, day, *given), n, rows=rows) for day in range(DAYS)]
    said, there = (yield [job("Reviewer", "review", (out, n, *given), n, rows=rows), job("Reviewer", "put_on_paper", (out, n, *given), n, rows=rows)]) if all(done) else (None, None)
    return (decision, said) if said and there else "a brain could not finish its work on it"


def one_choice(out, n, rows, leans, needs, chosen, waits, circle, rules, planner, now=None, earlier=None):
    """Chooses the method for one number. Returns the decision and all others that it leans on, or in words why there is none.

    `earlier` is the plan that did this in the first round. Then only what was left out, or leans on something that has changed, is tried now.
    """
    first = [m for m in leans if m not in circle or str(m) < str(n)]                     # in a circle, the first by name goes first
    done = yield [chosen[m] for m in first] + [waits[t] for t in needs] + ([earlier] if earlier else [])
    was = done.pop() if earlier else None
    if isinstance(was, str):
        return was
    decided, long = {}, {t: tool for t, (tool, _) in zip(needs, done[len(first):])}
    for m, answer in zip(first, done):
        if isinstance(answer, tuple):
            decided |= {**answer[1], m: answer[0]}
            long |= answer[2]
    decided |= {m: ("recent average", (), None) for m in leans if m not in decided}
    if now is None:
        now, = yield [job("Maker", "before", (out, n), n, rows=rows)]
    if now is None:
        return "a brain could not finish its work on it"
    it, turn = planner.numbers[n], 2 if earlier else 1
    now = now | dict(look=it["look"])
    tried = it.setdefault("marks", {})
    if was and any(decided[m][:2] != was[1].get(m, ("", ()))[:2] for m in decided):        # what it leans on has another method now
        for key in [key for key in tried if skills(key[0])[-1] in LEANS]:
            del tried[key]
    if was and (rules.late or not it["left"] and was[1].keys() == decided.keys() and len(tried) == it["had"]):
        return was if was[1] == decided else (was[0], decided, long)
    steps, marks, best, it["left"] = decide(now), None, None, 0
    while True:
        if rules.late and now["locked"]:                        # there is no time left to look for something better
            decision = now["locked"], now["needs"], None
            break
        try:
            asks = steps.send(marks)
        except StopIteration as end:
            decision = end.value
            break
        jobs, places = [], []
        for tool, takes, quick in asks:                         # a quick look is over soon. What takes long is a job for each of the earlier days, so that more brains can help
            if (tool, quick) in tried:
                continue
            if turn == 1 and planner.can_wait(n, tool, quick):
                it["left"] += 1
                continue
            brain, share = ("Scout", quick) if quick else ("Challenger" if ", with " in tool else "Maker", 1)
            pieces = []
            for day in range(now["days"]) if tool in MODELS or skills(tool)[-1] == TOTALS or not quick and rows >= CUT else [None]:
                pieces.append(job(brain, "try_out", (out, n, tool, takes, quick, day, decided, long), n, skills(tool)[-1], uses=tuple(skills(tool)), rows=round(rows * share), otherwise=[], extra=True,
                                  piece_of=pieces[0] if pieces else None, rank=planner.rank(n, tool, quick, turn)))
            jobs.append(pieces)
            places.append((tool, quick))
        answers = iter((yield [j for pieces in jobs for j in pieces]))
        for place, pieces in zip(places, jobs):
            tried[place] = [mark for _ in pieces for mark in next(answers)]
            if not tried[place]:                                # held back, or out of time
                del tried[place]
                it["left"] += 1
        marks = [tried.get((tool, quick), []) for tool, _, quick in asks]
        if all(quick or not now["quick"] for *_, quick in asks):          # the marks of a detailed look cannot be compared with those of a quick one
            best = planner.saw(n, {tool: m for (tool, _, _), m in zip(asks, marks)}, best)
    it["had"] = len(tried)
    if was and it["left"] and decision[2] is not None and was[0][2]:                       # the second round was cut short, so it only counts if it found something better
        old, new = was[0], decision
        if new[0] not in new[2] or old[0] in new[2] and score(new[2][old[0]]) <= score(new[2][new[0]]):
            decision = old
    return (decision, decided, long) if decision[0] is not None else "no method is allowed for it"
