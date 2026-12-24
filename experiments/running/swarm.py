"""One run of both swarms, cut into small jobs that many brains can do side by side.

The brains are the ones of ../any-data. Nothing is added to what they can do. Here it only says which job needs which other one:

    Reader          reads the files                                     Story checker   reads them again, with nothing from the others
    Connector       one look at a time for how files hang together
    Memory          tests what it knew, takes in what is new
    Maker           tries one method for one number, on earlier days
    Challenger      tries to beat the best of those with one more thing
    Reviewer        works out what was chosen, and how far off it is for everything, each group and each thing
    Storyteller     writes the lines for the page                       Story checker   works out every claim in them again

Choosing between the tries is so little work that the runner does it itself. The answers are the same, to the last digit, as when one
brain does everything one after the other: see test_running.py.
"""
import pickle
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

CORE = Path(__file__).resolve().parent.parent / "any-data"
sys.path[:0] = [str(p) for p in (CORE, Path(__file__).resolve().parent) if str(p) not in sys.path]
from answering import EVERY_YEAR, IN_ADVANCE, VOTE, Forecaster, decide, fair, label, skills               # noqa: E402
from checking import Checker                                                                             # noqa: E402
from connecting import LOOKS, Data, connect, looks                                                       # noqa: E402
from page import Page                                                                                    # noqa: E402
from reading import read, stages                                                                         # noqa: E402
from remembering import GROWN, IS, Memory, named                                                         # noqa: E402
from running import Job, Plan, Start                                                                     # noqa: E402
from telling import Storyteller                                                                          # noqa: E402
from writing import about_number, write                                                                  # noqa: E402

TRY = ("Maker", "Challenger")
BRAINS = {"Reader": "reads your files, and works out what each column is",
          "Connector": "looks for how the files hang together",
          "Memory": "keeps what was learned, and its score",
          "Maker": "makes a first answer for one number, with one method",
          "Challenger": "tries to beat the best answer so far, by taking one more thing into account",
          "Reviewer": "works out how far off the chosen answer is, for everything, each group and each thing",
          "Storyteller": "picks what a person should see first, and writes it down",
          "Story checker": "works every claim in the story out again from your files"}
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
           VOTE: (TRY, "four ways to go on, each with a say as large as its record"),
           IN_ADVANCE: (TRY, "promotions, holidays and other things that are known before they happen"),
           "how long it takes": (TRY, "for deliveries, repairs and other things that start and end"),
           "check every claim": (["Story checker"], "always")}
FEW = 12                                        # lines of the story to check in one job
NOT_DONE = "not done"


# At a desk. Everything a job needs is loaded once, and stays on the desk for the next job

ON_DESK = {}


def keep(out, name, what):
    file = Path(out) / "desk" / f"{name}.pickle"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.with_suffix(".new").write_bytes(pickle.dumps(what, protocol=5))
    file.with_suffix(".new").replace(file)


def take(out, name):
    if (out, name) not in ON_DESK:
        if name == "ready":                     # what was only needed to look for connections can go
            ON_DESK.pop((out, "read"), None)
        ON_DESK[out, name] = pickle.loads((Path(out) / "desk" / f"{name}.pickle").read_bytes())
    return ON_DESK[out, name]


def open_files(folder):
    return {f.stem: pd.read_csv(f, dtype=str, keep_default_na=False) for f in sorted(Path(folder).glob("*.csv"))}


def read_files(folder, out, first=False):
    """Reads the files and what is remembered. Returns what is worth a look, with how many rows each look goes through."""
    tables, today = read(open_files(folder))
    data, memory = Data(tables, today), Memory.load(out)
    memory.recall_kinds(data)
    began = min(t.rows[c].min() for t in tables for c in t.columns("when"))
    new = [name for name, n in named(data).items() if data.tables[n.table].kind[n.column] != "ahead" and not memory.about(name, IS)]
    look = first or bool(new) or memory.looked is None or today - began > GROWN * (memory.looked - began)
    keep(out, "read", (data, memory, look))
    rows = {t.name: len(t.rows) for t in data.tables.values()}
    return [(what, where, rows[where if isinstance(where, str) else where.table]) for what, where in looks(data)] if look else [], sum(rows.values())


def read_again(folder, out):
    keep(out, "again", read(open_files(folder)))


def look_for(out, what, where):
    return LOOKS[what](take(out, "read")[0], where)


def take_in(out, answers, rules):
    """Tests everything that was remembered on the new rows, adds what is new, and makes everything ready for the forecasts."""
    data, memory, look = take(out, "read")
    if answers is not None:
        memory.learn(data, connect(data, answers))
        memory.recall_kinds(data)
    if memory.last is not None and data.today > memory.last:
        memory.test(data)
        memory.recall_kinds(data)
    found, hints = memory.found(data), memory.hints(data)
    keep(out, "ready", (data, memory, found, hints, look, rules))
    ask = Forecaster(data, found, hints, look)
    numbers = [(n, len(data.tables[n.table].rows), *ask.leans_on(n)) for n in data.numbers("amount", "level")]
    return numbers, [(t.name, len(t.rows)) for t in data.tables.values() if t.shape == "events" and len(stages(t)) > 1]


def at_desk(out, decided=(), waits=()):
    """The forecaster of this run, with everything that has been decided about the numbers it leans on."""
    data, memory, found, hints, look, rules = take(out, "ready")
    if (out, "forecaster") not in ON_DESK:
        ON_DESK[out, "forecaster"] = Forecaster(data, found, hints, look, allowed=rules.allowed)
    ask = ON_DESK[out, "forecaster"]
    ask.picks, ask.known, ask.promised, ask.marks = {}, {}, {}, {}
    for n, decision in dict(decided).items():
        ask.settle(n, decision)
    ask.memory = {**hints, **{table: dict(method=tool) for table, tool in dict(waits).items()}}
    return SimpleNamespace(data=data, memory=memory, found=found, ask=ask)


def before(out, n):
    return at_desk(out).ask.before(n)


def try_out(out, n, tool, known, decided, waits):
    ask = at_desk(out, decided, waits).ask
    ask.look = False                                            # everything it leans on is known already
    ask.picks.setdefault(n, "recent average")
    return ask.try_out(n, tool, known) if tool in ask.tools(ask.data, n, ask.dates(ask.data, n), known) else []


def how_long(out, table):
    """Which way to tell how long things take fits this file best, and how many days off it is."""
    desk = at_desk(out)
    tool, *_, off = desk.ask.wait(table)
    return tool, off


def review(out, n, decided, waits):
    """Works out everything that there is to say about one number, and leaves it on paper."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    part = about_number(desk.data, desk.found, desk.ask, n)
    keep(out, f"part-{n}", part)
    return part["numbers"].iloc[0].to_dict()


def remember(out, decided, waits):
    desk = at_desk(out, decided, {table: tool for table, (tool, _) in waits.items()})
    desk.ask.look = False
    for table, (tool, off) in waits.items():
        desk.ask.picks[table] = (*desk.ask.wait(table)[:3], off)
    desk.memory.remember(desk.data, desk.ask)
    desk.memory.save(out)


def write_down(out, numbers, decided, waits):
    """Puts the parts of all numbers together, in the files that the storyteller starts from."""
    desk = at_desk(out, decided, waits)
    desk.ask.look = False
    write(out, desk.data, desk.found, desk.ask, [pickle.loads((Path(out) / "desk" / f"part-{n}.pickle").read_bytes()) for n in numbers])


def think_of_lines(out):
    lines = Storyteller(out).lines()
    keep(out, "lines", lines)
    return len(lines)


def check_lines(out, first):
    """Checks a few of the lines, and the simpler line that would take the place of one that is wrong."""
    if (out, "checker") not in ON_DESK:
        ON_DESK[out, "checker"] = Checker(*take(out, "again"), out)
    checker, wrong = ON_DESK[out, "checker"], {}
    for line in take(out, "lines")[first:first + FEW]:
        while line and line.text not in wrong:
            wrong[line.text] = checker.check(line)
            line = line.instead if wrong[line.text] else None
    return wrong


def tell(out, title, wrong):
    """Makes the page. Every line has been checked by then."""
    checker = Checker(*take(out, "again"), out)
    again = checker.check
    checker.check = lambda line: wrong[line.text] if line.text in wrong else again(line)
    (Path(out) / "page.html").write_text(Page(Storyteller(out), checker).make(title), encoding="utf-8")


# In the runner. These are the plans: what has to be done, and what comes after what

def job(brain, do, give, about, method="", **more):
    return Job(brain, f"swarm:{do}", give, str(about), method, **more)


def one_run(folder, out, rules, title="What stands out", first=False):
    """Everything from a folder with files to a page. With `first`, everything is looked at again, whatever is remembered."""
    out = str(out)
    again = Plan(one_job(job("Story checker", "read_again", (str(folder), out), "all files", "check every claim", needed=True)), "reading again")
    _, (looks_, rows) = yield [Start(again), job("Reader", "read_files", (str(folder), out, first), "all files", needed=True)]
    answers = yield [job("Connector", "look_for", (out, what, where), where, what, rows=many, otherwise=NOT_DONE) for what, where, many in looks_]
    answers = {(what, where): answer for (what, where, _), answer in zip(looks_, answers) if answer != NOT_DONE}
    (numbers, tables), = yield [job("Memory", "take_in", (out, answers if looks_ else None, rules), "everything it knows", needed=True, rows=rows)]

    waits = {table: Plan(one_wait(out, table, many), table) for table, many in tables}
    chosen, known = {}, {n for n, *_ in numbers}
    for n, many, leans, needs in numbers:                       # one that leans on another waits for it, unless that one leans on this one too
        chosen[n] = Plan(one_number(out, n, many, [m for m in leans if m in known], needs, chosen, waits, circle(n, numbers)), str(n))
    yield [again, *chosen.values(), *waits.values()]
    decided, long = {n: p.answer[0] for n, p in chosen.items() if p.answer}, {table: p.answer for table, p in waits.items()}
    tools = {table: tool for table, (tool, _) in long.items()}
    yield [job("Reviewer", "write_down", (out, list(decided), decided, tools), "all numbers", needed=True, rows=rows),
           job("Memory", "remember", (out, decided, long), "all numbers", needed=True, rows=rows)]
    many, = yield [job("Storyteller", "think_of_lines", (out,), "all lines", needed=True)]
    wrong = yield [job("Story checker", "check_lines", (out, k), f"lines {k + 1} to {min(k + FEW, many)}", "check every claim", rows=rows, otherwise={}) for k in range(0, many, FEW)]
    yield [job("Storyteller", "tell", (out, title, {text: problems for part in wrong for text, problems in part.items()}), "the page", needed=True)]
    return {str(n): p.answer[1] for n, p in chosen.items() if p.answer}


def one_job(job):
    answer, = yield [job]
    return answer


def circle(n, numbers):
    """The numbers that lean on this one, straight or through others. If this one leans on them as well, somebody has to go first."""
    leans, found, todo = {m: set(on) for m, _, on, _ in numbers}, set(), [n]
    while todo:
        new = {m for m, on in leans.items() if todo[-1] in on} - found
        todo.pop()
        found |= new
        todo += new
    return found


def one_wait(out, table, rows):
    answer, = yield [job("Maker", "how_long", (out, table), table, "how long it takes", rows=rows, otherwise=("usual time", 0.))]
    return answer


def one_number(out, n, rows, leans, needs, chosen, waits, circle):
    """Chooses the method for one number, and has it worked out and reviewed. Returns the decision, and what the reviewer says."""
    first = [m for m in leans if m not in circle or str(m) < str(n)]                     # in a circle, the first by name goes first
    done = yield [chosen[m] for m in first] + [waits[t] for t in needs]
    decided, long = {}, {t: tool for t, (tool, _) in zip(needs, done[len(first):])}
    for m, answer in zip(first, done):
        if answer:
            decided |= {**answer[2], m: answer[0]}
            long |= answer[3]
    decided |= {m: ("recent average", (), None) for m in leans if m not in decided}
    now, = yield [job("Maker", "before", (out, n), n, rows=rows, needed=True)]
    steps, marks, brain = decide(now), None, "Maker"
    while True:
        try:
            asks = steps.send(marks)
        except StopIteration as end:
            decision = end.value
            break
        tries = [(k, tool) for k, (known, only) in enumerate(asks) for tool in ([", with ".join([only, *map(label, known)])] if only else now["simple"])]
        answers = yield [job(brain, "try_out", (out, n, tool, asks[k][0], decided, long), n, skills(tool)[-1], uses=tuple(skills(tool)), rows=rows, otherwise=[]) for k, tool in tries]
        marks = [fair({tool: m for (j, tool), m in zip(tries, answers) if j == k}) for k in range(len(asks))]
        brain = "Challenger"
    if decision[0] is None:                                     # no method may be used for it, so there is nothing to forecast
        return None
    said, = yield [job("Reviewer", "review", (out, n, {**decided, n: decision}, long), n, rows=rows, needed=True)]
    return decision, said, decided, long
