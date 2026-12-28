"""Large jobs are cut in parts, so that agents with nothing to do can help. Does everything come out exactly the same, and what if a helper fails?

    python tests/test_helpers.py                three companies, each without helpers, with helpers, and with helpers that all fail
    python tests/test_helpers.py --seeds 51

A helper can stop with an error or crash. Then the agent that asked for help does that part itself. If a helper hangs, its agent is given up, as if it had hung itself.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from made_up import HERE, as_known, business, put

sys.path[:0] = [str(HERE), *(str(HERE / "experiments" / name) for name in ("network", "forecast-to-materials", "drp"))]
from factory import Factory                             # noqa: E402
from world import World, files as of_network, until_today  # noqa: E402

FAULTS = {"stop with an error": "raise ValueError('broken')", "crash": "import os; os._exit(3)", "hang": "while str(job.mine[0]) == 'lines': pass"}         # only those of the Story checker hang
WORTH, ALWAYS = r"\nWORTH, PART = \S+ \S+", "\nWORTH, PART = 0., 1e-6"        # in tools/folder.py. These companies are so small that hardly any job is worth it to call for help, but here it is done all the same
HELPS = "        if helps:\n"                           # in tools/folder.py, where a helper begins with its part
OTHERWISE = {"jobs.csv", "about.csv", "report.txt", "problems.csv"}                   # how long it took, and where the folders are
COMPANIES = {"shops": lambda seed: as_known(business("shops", seed)[0]), "network": lambda seed: of_network(World(seed), until_today(World(seed)))[0],
             "company": lambda seed: Factory("cases", seed, items=12, stores=4, mixes=3, raws=8).files(hide=False)}


def run(code, files, keep, at_once, minutes=30):
    keep.mkdir(parents=True)
    (keep / "settings.csv").write_text(f"name,value\nagents at once,{at_once}\ntime limit in minutes,{minutes}\n")
    done = subprocess.run([sys.executable, "-W", "ignore", "-m", "swarm", str(files), str(keep)], cwd=code, capture_output=True, text=True, timeout=900)
    folder = next((keep / "runs").iterdir())
    return folder, (keep / "page.html").exists() and done.returncode == 0, pd.read_csv(folder / "jobs.csv", keep_default_na=False)


def differ(a, b):
    """The files in two runs that do not hold exactly the same."""
    def same(name):
        if not (a / name).exists() or not (b / name).exists():
            return False
        return (a / name).read_bytes() == (b / name).read_bytes() or name.endswith(".quick") and pd.read_pickle(a / name).equals(pd.read_pickle(b / name))
    names = {f.relative_to(top).as_posix() for top in (a, b) for f in top.rglob("*") if f.is_file()} - OTHERWISE
    return sorted(n for n in names if not n.endswith(".html") and not same(n))


def one(company, seed, folder):
    files, out = put(COMPANIES[company](seed), folder / "files"), []
    alone, fine, _ = run(HERE, files, folder / "alone", 1)
    out.append((f"{company} {seed}, nobody helps", fine, ""))
    text = (HERE / "swarm" / "tools" / "folder.py").read_text(encoding="utf-8")
    assert text.count(HELPS) == len(re.findall(WORTH, text)) == 1

    def changed(name, line=""):
        shutil.copytree(HERE / "swarm", folder / name / "swarm", ignore=shutil.ignore_patterns("__pycache__"))
        (folder / name / "swarm" / "tools" / "folder.py").write_text(re.sub(WORTH, ALWAYS, text).replace(HELPS, HELPS + line), encoding="utf-8")
        return folder / name
    helped, fine, jobs = run(changed("eager"), files, folder / "helped", 3)
    other = differ(alone, helped)
    out.append((f"{company} {seed}, with {jobs.parts.sum():.0f} parts done by helpers", fine and not other and jobs.parts.sum() > 20 and (jobs.how == "done").all(), f"{len(other)} files are different {other[:3]}" if other else ""))
    for fault, line in FAULTS.items():
        got, fine, jobs = run(changed(fault, f"            {line}\n"), files, folder / f"keep {fault}", 3, 6 if fault == "hang" else 30)
        other, bad = differ(alone, got), jobs[jobs.how != "done"]
        right = set(bad.agent) == {"Story checker"} if fault == "hang" else not other and not len(bad)
        out.append((f"{company} {seed}, helpers {fault}", fine and right, f"not done: {sorted(set(bad.agent + ' ' + bad.how))}" + (f", {len(other)} files are different {other[:3]}" if fault != "hang" and other else "")))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, nargs="+", default=[51])
    parser.add_argument("--companies", nargs="+", default=list(COMPANIES))
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(args.jobs) as pool:
        work = [(company, seed, Path(folder) / f"{company} {seed}") for company in args.companies for seed in args.seeds]
        results = [r for some in pool.map(lambda w: one(*w), work) for r in some]
    for what, fine, why in results:
        print(f"{'fine' if fine else 'BAD ':5}{what:60}{why}")
    print(f"\n{sum(fine for _, fine, _ in results)} of {len(results)} as they should be")
    sys.exit(not all(fine for _, fine, _ in results))


if __name__ == "__main__":
    main()
