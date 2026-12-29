"""Whatever goes wrong, does a run still end with a page that says what went wrong?

    python tests/test_faults.py                 every agent stops with an error, crashes, hangs, or is switched off
    python tests/test_faults.py --tools         every shared function is broken, with and without an earlier version that did well
    python tests/test_faults.py --agents Counter Judge

The code is copied to another folder and broken there. Each run is on the files of a made-up clinic, whatever is about a supply chain is broken on those of a made-up network, and what
is about the plan of another system on those of a company that has one.
"""
import argparse
import ast
import csv
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from made_up import HERE, as_known, business, put

sys.path[:0] = [str(HERE), *(str(HERE / "experiments" / name) for name in ("network", "forecast-to-materials", "drp"))]
from factory import Factory                             # noqa: E402
from world import World, files as of_network, until_today  # noqa: E402

from swarm.runner import AGENTS                         # noqa: E402

FAULTS = {"an error": "raise ValueError('broken')", "a crash": "import os; os._exit(3)", "hangs": "while True: pass"}
SHARED = [*sorted((HERE / "swarm" / "tools").glob("*.py")), *sorted((HERE / "swarm" / "methods").glob("*.py"))]
CHAIN = {"mapper", "map_checker", "shipper", "rehearser", "planner", "splitter", "stock_watcher", "adviser", "network", "playing", "trips", "costs", "supply"}                 # these have nothing to do in a clinic
THEIRS = {"rule_learner", "comparer", "theirs", "plans", "balance", "rules", "lines", "limits", "parts", "understand", "chain", "rules_in_words", "causes"}                             # and these need the plan of a planning system
MINUTES = 1.                                            # for one run
DIRECTED = "admissions"                                 # a person expects more of this number, so there is something to do for the Listener and the Adjuster


def break_it(file, name, fault):
    """Puts a fault at the start of a function."""
    text = file.read_text(encoding="utf-8")
    node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = text.split("\n")
    first = node.body[0].lineno - 1
    if node.lineno == node.body[0].lineno:              # all of it on one line
        return False
    lines.insert(first, " " * (len(lines[first]) - len(lines[first].lstrip())) + fault)
    file.write_text("\n".join(lines), encoding="utf-8")
    return True


def run(code, files, keep, settings=()):
    keep.mkdir(parents=True, exist_ok=True)
    with open(keep / "settings.csv", "w", newline="") as f:
        csv.writer(f).writerows([("name", "value"), ("time limit in minutes", MINUTES), ("agents at once", 1), *settings])
    with open(keep / "directions.csv", "w", newline="") as f:
        csv.writer(f).writerows([("do", "number", "who", "value", "from", "until"), ("expect a change", DIRECTED, "", "+10%", "", "")])
    done = subprocess.run([sys.executable, "-W", "ignore", "-m", "swarm", str(files), str(keep)], cwd=code, capture_output=True, text=True, timeout=600)
    page = keep / "page.html"
    text = page.read_text(encoding="utf-8") if page.exists() else ""
    folder = max((keep / "runs").iterdir(), key=lambda f: (f.name[:10], len(f.name), f.name))
    lines = folder / "checked.csv"
    told = sum(r["fine"] == "yes" for r in csv.DictReader(open(lines, encoding="utf-8"))) if lines.exists() else 0
    plain = "only the plainest form" in text
    return dict(code=done.returncode, page="none" if not text else "plain" if plain else "whole", says="went wrong" in text, problems=[re.sub("<.*?>", "", p) for p in re.findall(r"<p>(The .*?(?:job|switched off|right).*?)</p>", text)], told=told,
                error=done.stderr[-300:])


def one(job, files, good):
    what, where, name = job
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        shutil.copytree(HERE / "swarm", folder / "code" / "swarm", ignore=shutil.ignore_patterns("__pycache__"))
        settings = []
        if what == "switched off":
            settings = [("switched off", name)]
        elif not break_it(folder / "code" / where, name, FAULTS.get(what, FAULTS["an error"])):
            return job, None
        if what == "broken, with an earlier version":
            shutil.copytree(good, folder / "keep" / "good-tools")
        return job, run(folder / "code", files, folder / "keep", settings)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agents", nargs="+", default=AGENTS)
    parser.add_argument("--faults", nargs="+", default=[*FAULTS, "switched off"])
    parser.add_argument("--tools", nargs="*", help="only these functions, or all of them")
    parser.add_argument("--files", nargs="+", help="with --tools: only the functions in these files, such as playing")
    parser.add_argument("--seed", type=int, default=341)
    args = parser.parse_args()
    begin = dict(Judge="begin", Forecaster="answer", Adjuster="adjust")
    if args.tools is None:
        jobs = [(fault, f"swarm/agents/{a.lower().replace(' ', '_')}.py", a if fault == "switched off" else begin.get(a, "work")) for a in args.agents for fault in args.faults]
        jobs += [("an error", "swarm/page.py", "work"), ("an error", "swarm/pages.py", "work"), *(("an error", "swarm/supply.py", name) for name in ("first", "network", "network_body", "to_buy", "buy_body", "trust")), *(("an error", "swarm/reading.py", name) for name in ("files", "short", "page")), *(("an error", "swarm/looking_back.py", name) for name in ("short", "page")), *(("an error", "swarm/theirs.py", name) for name in ("found", "data", "body", "short")), ("an error", "swarm/agents/judge.py", "judge"), ("an error", "swarm/agents/forecaster.py", "offer")] if args.agents == AGENTS else []
    else:
        jobs = [(what, str(f.relative_to(HERE)), n.name) for f in SHARED for n in ast.parse(f.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and (not args.tools or n.name in args.tools) and (not args.files or f.stem in args.files)
                for what in ("broken, with an earlier version", "broken, and there is none")]
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        kind = lambda job: next((name for name, some in (("network", CHAIN), ("company", THEIRS)) if Path(job[1]).stem in some), "clinic")
        files, usual = {}, {}
        for name in sorted({kind(job) for job in jobs}):
            table = dict(clinic=lambda: as_known(business("clinic", args.seed)[0]), network=lambda: of_network(World(args.seed), until_today(World(args.seed)))[0],
                         company=lambda: Factory("cases", args.seed, items=12, stores=4, mixes=3, raws=8).files(hide=False))[name]()
            files[name] = put(table, folder / f"files-{name}")
            usual[name] = run(HERE, files[name], folder / f"keep-{name}")
            print(f"Nothing broken in the {name}: a {usual[name]['page']} page with {usual[name]['told']} lines that were checked\n")
        with ThreadPoolExecutor(4) as pool:
            results = [r for r in pool.map(lambda job: one(job, files[kind(job)], folder / f"keep-{kind(job)}" / "good-tools"), jobs) if r[1]]
    bad = 0
    for (what, where, name), r in results:
        fine = r["code"] == 0 and r["page"] != "none" and (r["says"] or (what.startswith("broken") or where.endswith("pages.py")) and r["told"] >= .9 * usual[kind((what, where, name))]["told"])          # without the separate pages everything is in one file
        bad += not fine
        print(f"{'fine' if fine else 'BAD ':5}{Path(where).stem + '.' + name:32}{what:32}{r['page']:7}{r['told']:4} lines   {'; '.join(r['problems'])[:150]}{r['error'] if not fine else ''}")
    print(f"\n{len(results) - bad} of {len(results)} runs ended with a page that says what went wrong, or that was as good as without the fault")


if __name__ == "__main__":
    main()
