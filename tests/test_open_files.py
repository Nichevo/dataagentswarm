"""What if somebody has the memory, the questions or the settings open while the swarm runs, and types in them?

    python tests/test_open_files.py --seed 410 --rounds 300

First a person who is hard to keep up with: in each round a few runs, with files that are open for some of them, and lines that are changed, added or taken out before, during and
after a run. At the end everything that the person did has to be there, and everything that the swarm learned too. Then the same with the whole swarm on a made-up business.
"""
import argparse
import csv
import io
import sys
import tempfile
from pathlib import Path

from made_up import as_known, business, put, whole
import numpy as np

from swarm import runner, yours

HELD = {"write": set(), "read": set()}          # what Windows would not let anybody do now
NAME = "memory.csv"
replace, read_bytes = yours.os.replace, Path.read_bytes


def held_replace(part, file):
    if Path(file).name in HELD["write"] and Path(file).parent.name != "last-seen":
        raise PermissionError(13, "it is open in another program", str(file))
    replace(part, file)


def held_read(file):
    if file.name in HELD["read"] and file.parent.name != "last-seen":
        raise PermissionError(13, "it is open in another program", str(file))
    return read_bytes(file)


def hold(write=(), read=()):
    HELD["write"], HELD["read"] = set(write), set(read)


def look(file):
    return list(csv.DictReader(io.StringIO(read_bytes(file).decode("utf-8-sig"), newline="")))


def type_in(file, change, dates=False, lines=None):
    """A person saves the file. Excel writes dates in its own way."""
    lines = change([dict(r) for r in (lines or look(file))])
    columns = yours.COLUMNS[NAME]
    with open(file, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([columns, *([("/".join(reversed(r[c].split("-"))) if dates and c in ("since", "checked") else r[c]) for c in columns] for r in lines)])


def one_round(folder, rng):
    """A few runs without the agents: what they do with the memory is one more test for each line, and one more line. Returns what went wrong."""
    keep, typed, gone, learned = folder, {}, set(), set()
    key = lambda r: (r["about"], r["says"])
    line = lambda k: dict(kind="link", about=f"a.{k}", says=f"in: {k}", expects="", score="0.5", tests="yy", since="2026-01-01", checked="2026-01-01", yours="")

    def person(lines=None, name=NAME):
        """Changes, adds or takes out a line, or nothing. With `lines` it is a program that still shows an older version."""
        if not (keep / name).exists() or rng.random() < .4:
            return

        def change(lines):
            for r in lines:
                if rng.random() < .15 and (name == NAME or key(r) not in typed and key(r) not in gone):       # two different things in two files is asking for trouble
                    was, r["yours"] = r["yours"], rng.choice(["no", "in: something else", ""])
                    if r["yours"] != was:       # a cell that stays as it was is not typed in, and says nothing about what is in the other file
                        typed[key(r)] = r["yours"]
            if name == NAME and len(lines) > 1 and rng.random() < .2:
                out = lines.pop(rng.integers(len(lines)))
                gone.add(key(out)), typed.pop(key(out), None), learned.discard(key(out))
            if name == NAME and rng.random() < .2:
                r = line(f"mine{rng.integers(1e9)}") | dict(yours="yes")
                lines.append(r), typed.update({key(r): "yes"})
            return lines
        type_in(keep / name, change, lines is None and rng.random() < .5, lines)
    for k in range(rng.integers(2, 7)):
        open_now = rng.random() < .4
        hold([NAME, *(["memory-new.csv"] if rng.random() < .2 else [])] if open_now else [], [NAME] if open_now and rng.random() < .3 else [])
        said = []
        had = yours.take(keep, NAME, said)
        taken = {key(r) for r in had}
        new = [r | dict(tests=r["tests"] + "y", checked=f"2026-02-{k + 1:02d}") for r in had] + [line(f"{k}-{i}") for i in range(2)]
        learned |= {key(r) for r in new} - taken
        person()
        old = look(keep / NAME) if (keep / NAME).exists() else None
        yours.give(keep, NAME, new, said)
        if open_now != any("open in another program" in s for s in said):
            return "nothing was said about it"
        if open_now and "memory-new.csv" not in HELD["write"] and rng.random() < .3:
            person(name="memory-new.csv")       # in the new version, next to the one that was open
        else:
            person(old if old and not open_now and rng.random() < .3 else None)
    hold()
    final = yours.take(keep, NAME, [])
    yours.give(keep, NAME, final, [])
    now = {key(r): r for r in look(keep / NAME)}
    wrong = [f"{k} was {v!r} and is {now[k]['yours'] if k in now else 'gone'!r}" for k, v in typed.items() if k not in now or now[k]["yours"] != v]
    wrong += [f"{k} came back" for k in gone & now.keys()] + [f"{k} was learned, and is gone" for k in learned - now.keys() - gone]
    wrong += [f"{k} has another date now: {r['checked']}" for k, r in now.items() if "/" in r["checked"] and k in learned]
    return "; ".join(wrong) or ("the new version is still there" if (keep / "memory-new.csv").exists() else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=410)
    parser.add_argument("--rounds", type=int, default=300)
    args = parser.parse_args()
    yours.os.replace, Path.read_bytes, yours.WAIT, results = held_replace, held_read, -1, []

    def check(what, fine, more=""):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    bad = []
    for k in range(args.rounds):
        with tempfile.TemporaryDirectory() as folder:
            bad += [f"round {k}: {wrong}" for wrong in [one_round(Path(folder), np.random.default_rng([args.seed, k]))] if wrong]
    check("a person who types before, during and after runs", not bad, f"{args.rounds - len(bad)} of {args.rounds} rounds" + "".join(f"\n     {b}" for b in bad[:5]))

    # The same with the whole swarm. The person has everything open during the second run, and types in it when the Memory is at work
    with tempfile.TemporaryDirectory() as folder:
        files, keep = put(as_known(business("clinic", args.seed)[0]), Path(folder) / "files"), Path(folder) / "keep"
        whole(files, keep)
        link, taken, other = [r for r in look(keep / NAME) if r["kind"] == "link"][:1], None, None
        method = [r for r in look(keep / NAME) if r["kind"] == "method"]
        check("the first run has something to remember", link and len(method) > 1, f"{len(look(keep / NAME))} lines")

        def say(agent):
            if "Memory" in agent:
                type_in(keep / NAME, lambda lines: [r | (dict(yours="no") if r["about"] == method[0]["about"] and r["kind"] == "method" else {}) for r in lines if r["kind"] != "link" or (r["about"], r["says"]) != (link[0]["about"], link[0]["says"])], dates=True)
        hold([NAME, "questions.csv", "page.html"], ["settings.csv"])
        run = runner.run(files, keep, tell=say)
        problems = (run / "problems.csv").read_text(encoding="utf-8")
        check("everything is open, and the run still ends with a page", (run / "page.html").exists() and (keep / "page-new.html").exists())
        check("and says so", all(name in problems for name in (NAME, "questions.csv", "settings.csv")) and "memory-new.csv" in (run / "page.html").read_text(encoding="utf-8"))
        find = lambda file, r: [x for x in look(file) if (x["kind"], x["about"]) == (r["kind"], r["about"]) and (r["kind"] != "link" or x["says"] == r["says"])]
        check("what was typed during the run is still in the file", find(keep / NAME, method[0])[0]["yours"] == "no")
        check("and in the new version too", find(keep / "memory-new.csv", method[0])[0]["yours"] == "no" and not find(keep / "memory-new.csv", link[0]))
        hold()
        runner.run(files, keep, tell=lambda _: None)
        check("the next run puts them together", not (keep / "memory-new.csv").exists() and find(keep / NAME, method[0])[0]["yours"] == "no")
        check("and what was taken out stays away", not find(keep / NAME, link[0]))
        check("the dates are as they were", not any("/" in r["checked"] for r in look(keep / NAME)))
        (keep / "settings.csv").write_bytes(b"PK\3\4" + bytes(range(256)) * 9)          # an Excel file with the wrong name
        said = []
        check("settings that nobody can read are those of the last time", yours.settings(keep, runner.SETTINGS, said) == runner.SETTINGS and said)
        (keep / "settings.csv").write_text("name;value\ndays ahead;28\nswitched off;Examiner", encoding="utf-8")
        check("semicolons between the columns are fine", yours.settings(keep, runner.SETTINGS, []) == {**runner.SETTINGS, "days ahead": "28", "switched off": "Examiner"})
    print(f"\n{sum(results)} of {len(results)} are fine")
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
