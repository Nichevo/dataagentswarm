"""The Runner: starts the agents in a fixed order, with a time limit, and always ends with a page.

It is not an agent, and it knows nothing about your files. If an agent fails or is switched off, the ones after it work with what there is.
"""
import csv
import json
import time
from datetime import datetime
from pathlib import Path

from . import last_resort, safety, yours
from . import desks
from .desks import Job, Team

BEFORE = [["Opener"], ["Date reader"], ["Arranger"], ["Linker"], ["Reader"], ["Guard"], ["Listener"], ["List checker"], ["Join checker"], ["Mapper", "Rule learner"],
          ["Connector", "Timer", "Successor", "Map checker", "Shipper", "Rehearser"], ["Counter", "Examiner"]]
AFTER = [["Slicer", "Tracker", "Prober", "Measurer", "Planner"], ["Splitter", "Memory", "Stock watcher", "Excess finder", "Comparer"], ["Adviser", "Storyteller", "Dashboard maker", "Scorekeeper"], ["Story checker", "Dashboard checker"]]
AGENTS = [a for some in BEFORE for a in some] + ["Judge", "Forecaster", "Adjuster"] + [a for some in AFTER for a in some]
EACH_STEP = "every single number"               # as in tools/folder.py. The Runner uses none of the shared tools
TURNS = 40                                      # of the Judge for one number, at most
SIMPLEST = "recent average"                     # the method for when nothing else works
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
SETTINGS = {"days ahead": "84", "time limit in minutes": "60", "agents at once": "", "copy to": "", "switched off": "", "not allowed": "", "what counts": "the total of four weeks",
            "dates": "day first", "pages": "separate", "year begins": ""}


def number(text, otherwise):
    try:
        return float(text)
    except ValueError:
        return otherwise


def run(files, keep, now=None, tell=print, at_once=None):
    """One run. Returns the folder with everything that the agents wrote, and the page."""
    files, keep, now = Path(files).resolve(), Path(keep).resolve(), now or datetime.now()
    safety.apart(files, keep)
    keep.mkdir(parents=True, exist_ok=True)
    began, said = time.perf_counter(), []       # what is said about the files that a person had open
    set_ = checked(yours.settings(keep, SETTINGS, said), said)
    folder, asked = begin(files, keep, now, set_, said)
    off, limit = {a.strip().lower() for a in set_["switched off"].split(",")}, 60 * number(set_["time limit in minutes"], 60)
    spare, warning = safety.good_tools(keep)
    warnings = lambda: [w for w in (warning, safety.not_copied(folder, keep, set_["copy to"]), *said) if w]
    team = Team(folder, at_once or int(number(set_["agents at once"], 0)) or None, spare)
    left = lambda: max(limit - (time.perf_counter() - began), 5)

    def step(agents):
        jobs = [Job(a, limit=min(left(), limit / 6)) for a in agents if a.lower() not in off]           # one that hangs leaves time for the others
        tell(" and ".join(j.agent for j in jobs))
        team.do(jobs)
    try:
        for agents in BEFORE:
            step(agents)
        tell("Judge and Forecaster")
        forecasts(team, folder, off, left, limit)
        for agents in AFTER:
            step(agents)
        remember(folder, keep, said)
        yours.heard(keep, asked, heard(folder), said)
        report(folder, team, off, warnings())   # so that the page can say what went wrong
        team.do([Job("page", limit=300)])
        if (folder / "page.html").exists():
            team.do([Job("pages", limit=300)])
            if team.record[-1].how != "done":
                tell("The separate pages could not be made, so page.html holds everything.")
    finally:
        team.close()
    if not (folder / "page.html").exists():
        last_resort.page(folder, files, report(folder, team, off, warnings()))
    for name in yours.show(folder, keep):
        tell(f"{name} is open in another program, so it was not replaced.")
    safety.tidy(keep)
    try:
        safety.copy(keep, set_["copy to"], now)
    except OSError as error:                    # the next page says so too
        tell(f"Not everything could be copied to {set_['copy to']}: {type(error).__name__}.")
    return folder


def checked(set_, said):
    """A setting that cannot be right is not used, and the page says so."""
    fine = {"days ahead": lambda v: number(v, 0) >= 1, "time limit in minutes": lambda v: number(v, 0) > 0, "agents at once": lambda v: not v or number(v, -1) >= 0,
            "what counts": lambda v: v.lower() in (SETTINGS["what counts"], EACH_STEP), "dates": lambda v: v.lower() in ("day first", "month first"), "year begins": lambda v: not v.strip() or any(month in v.lower() for month in MONTHS)}
    for name, ok in fine.items():
        if not ok(set_[name]):
            said.append(f"In settings.csv, “{name}” says something that cannot be used, so this run took the usual one{f': {SETTINGS[name]}' if SETTINGS[name] else ''}.")
            set_[name] = SETTINGS[name]
    if any(a.strip() and a.strip().lower() not in map(str.lower, AGENTS) for a in set_["switched off"].split(",")):
        said.append("In settings.csv, “switched off” names an agent that the swarm does not have. The names are in the README, under “How it is put together”.")
    return set_


def begin(files, keep, now, set_, said):
    """The folder of this run, with what a person wants and changed. Returns it with the lines of directions.csv."""
    folder = keep / "runs" / f"{now:%Y-%m-%d}"
    for again in range(2, 1000):                # a second run on the same day gets a folder of its own
        if not folder.exists():
            break
        folder = keep / "runs" / f"{now:%Y-%m-%d}-{again}"
    folder.mkdir(parents=True)
    write(folder / "about.csv", [("name", "value"), ("files", files), ("keep", keep), ("clock", f"{now:%Y-%m-%d %H:%M}"), ("days ahead", int(number(set_["days ahead"], 84))),
                                 *((name, set_[name]) for name in ("not allowed", "what counts", "copy to", "pages", "dates", "year begins"))])
    for mine, theirs in (("memory.csv", "beliefs.csv"), ("removed.csv", "removed.csv"), ("questions.csv", "answers.csv")):         # with whatever a person changed in them
        if lines := yours.take(keep, mine, said):
            yours.save(folder / theirs, mine, lines)
    asked = yours.directions(keep, said)
    write(folder / "asked.csv", [("line", *yours.ASKED[:-2], "first", "until"), *((k, *(row[c] for c in yours.ASKED)) for k, row in asked)])
    return folder, asked


def forecasts(team, folder, off, left, limit):
    """The Judge writes down what it wants to see tried, the Forecasters try it, and the Judge marks it. That goes on until every number has a method.

    Each number goes its own way, so a slow one holds nobody up. Only a number that leans on others, such as stock on sales, waits until those are done.
    """
    if {"judge", "forecaster"} & off:
        return
    team.do([Job("Judge", "begin", limit=limit / 6)])
    short = lambda: min(left(), limit / 30)     # that is two minutes out of an hour, for work that mostly takes less than a second
    numbers = {row["number"]: (f"{k:03d}", set(filter(None, row["leans_on"].split("|")))) for k, row in enumerate(rows(folder / "numbers.csv"), 1)}
    team.do([Job("Forecaster", "offer", (n, slot), short()) for n, (slot, _) in numbers.items()])
    started, done, turns, busy, stuck, judged = set(), set(), dict.fromkeys(numbers, 0), {}, set(), set()
    wanted = set() if "adjuster" in off else {row["number"] for row in rows(folder / "directions.csv") if not row["wrong"]}         # what a person wants something different about

    def turn(n):
        turns[n] += 1
        return Job("Judge", "judge", (n, numbers[n][0], left() < .3 * limit or turns[n] > TURNS - 5), short())          # the rest of the time is for the page

    def start():
        ready = [n for n, (_, leans) in numbers.items() if n not in started and leans <= done]
        started.update(ready)
        return [turn(n) for n in ready]

    def finish(n):
        if n in wanted:
            wanted.remove(n)
            return [Job("Adjuster", "adjust", (n, numbers[n][0]), short())]
        done.add(n)
        return start()

    def then(job):
        n = job.give[0]
        if job.agent == "Adjuster" or n in judged:
            return finish(n)
        if job.agent == "Forecaster":
            stuck.update([job.give[:2]] if job.how == "too long" else [])
            busy[n] = busy.get(n, 1) - 1
            return [] if busy[n] else [turn(n)]
        slot = numbers[n][0]
        asked = rows(folder / "tries" / f"{slot}.csv") if job.how == "done" and turns[n] <= TURNS else []
        if asked:
            busy[n] = len(asked)
            return [Job("Forecaster", "answer", (n, r["method"], r["day"], r["quick"]), short()) for r in asked]
        judged.add(n)
        return finish(n) if (folder / "chosen" / f"{slot}.csv").exists() else [simple(folder, n, slot, short())]

    def skip(job):
        """A method that hangs on one day would do so on the others, and when the time is up, the Judge takes the best of what there is."""
        return job.agent == "Forecaster" and ("the same method took too long before" if job.give[:2] in stuck else "there was no time left" if left() <= 5 and job.give[1] != SIMPLEST else "")
    team.do(start(), then, skip)


def simple(folder, number, slot, limit):
    """The Judge failed on this number, so it gets the simplest method, and the page says so."""
    (folder / "chosen").mkdir(exist_ok=True)
    today = next(row["value"] for row in rows(folder / "about.csv") if row["name"] == "today")
    write(folder / "chosen" / f"{slot}.csv", [("number", "method", "miss", "lean", "why", "days", "file"), (number, SIMPLEST, "", "", "the Judge could not decide", 0, "")])
    return Job("Forecaster", "answer", (number, SIMPLEST, today, "no"), limit)


def remember(folder, keep, said):
    """Puts what a person can change where they can find it: the memory, and the questions with the answers so far."""
    for name in ("memory.csv", "removed.csv"):
        if (folder / name).exists():            # otherwise the Memory did not finish, and the old one stays
            yours.give(keep, name, yours.rows(folder / name), said)
    asked = {row["question"]: row for row in rows(folder / "answers.csv")}
    for file in sorted((folder / "questions").glob("*.csv")) if (folder / "questions").is_dir() else []:
        for row in rows(file):
            asked.setdefault(row["question"], dict(about=row["about"], question=row["question"], answer=""))
    yours.give(keep, "questions.csv", list(asked.values()), said)


def heard(folder):
    """What the swarm says to each line of directions.csv: what is wrong with it, or what came of it."""
    out = {}
    for r in [*rows(folder / "directions.csv"), *(r for f in sorted((folder / "followed").glob("*.csv")) for r in rows(f))]:
        said, wrong = out.setdefault(int(r["line"]), ([], []))
        text, where = (f"Not followed. {r['wrong']}", wrong) if r["wrong"] else (r["said"], said)
        if text and text not in where:
            where.append(text)
    return {line: " ".join(wrong or said) for line, (said, wrong) in out.items()}


def rows(file):
    if not file.exists():
        return []
    with open(file, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write(file, lines):
    with open(file, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(lines)


def report(folder, team, off, warnings):
    """Writes down how every job went, in plain words and without any name or value out of your files. You can read it, and then decide to pass it on."""
    jobs, bad = team.record, [j for j in team.record if j.how != "done"]
    write(folder / "jobs.csv", [("agent", "job", "how", "seconds", "memory", "parts"), *((j.agent, j.do, j.how, f"{j.took:.2f}", f"{j.memory:.0f}", j.parts) for j in jobs)])
    lines = [f"The {j.agent} could not finish a job: {j.how}{f' ({j.said})' if j.said else ''}." for j in bad] + [f"The {a} was switched off." for a in AGENTS if a.lower() in off] + warnings
    lines += [row["what"] for file in sorted((folder / "notes").glob("*.csv")) for row in rows(file)] if (folder / "notes").is_dir() else []
    lines += [f"At most {desks.AT_ONCE} agents worked at the same time, because psutil cannot be used here, and nobody else can see how much memory is left. To get it, type: conda install -c conda-forge psutil"] if desks.psutil is None else []
    shapes = [f"A file with {r['rows']} rows, taken as {r['shape']}, with a step of {r['step'] or 0} days." for r in rows(folder / "tables.csv")]
    kinds = {}
    for r in rows(folder / "columns.csv"):
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    text = ["Report of one run. There are no names and no values out of your files in it.", "", *(dict.fromkeys(lines) or ["Every agent finished its work."]), "",
            *shapes, "Columns: " + ", ".join(f"{k} {n}" for k, n in kinds.items()), json.dumps(safety.versions())]
    (folder / "report.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
    write(folder / "problems.csv", [("what",), *((line,) for line in dict.fromkeys(lines))])
    return list(dict.fromkeys(lines))
