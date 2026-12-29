"""Keeps your files apart from the code, the shared tools from taking everything down, and a copy of what was learned in a second place."""
import csv
import filecmp
import hashlib
import importlib.metadata
import platform
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

CODE = Path(__file__).resolve().parent
ONLY_NOW = ("text", "rows", "tried", "board", "unpacked")        # what is only needed during a run. The last run keeps it, so that you can look
LOOK_BACK = 35                                      # days. What a run said is kept this long after the last date in it, so that a later run can put it next to what came


class NotApart(Exception):
    pass


def apart(files, keep):
    """The code is public, and your files are not. So neither may be inside the other."""
    code = CODE.parent
    for what, folder in (("Your files are", files), ("What the swarm keeps is", keep)):
        if folder == code or code in folder.parents or folder in code.parents and (folder / ".git").exists():
            raise NotApart(f"{what} in the folder of the code, {code}. That folder is public. Please choose a folder outside it.")
    if not files.is_dir():
        raise NotApart(f"There is no folder {files}.")
    if files == keep:
        raise NotApart(f"The folder with your files and the private folder are the same one, {files}. Then the swarm would read its own notes as if they were your files. "
                       f"Please give it a folder of its own, such as {files / 'swarm'}.")


def mark_of(folder):
    """One short mark for all code in a folder. It changes when anything in it does."""
    return hashlib.sha256(b"".join(f.name.encode() + f.read_bytes() for f in sorted(folder.glob("*.py")))).hexdigest()


def good_tools(keep):
    """After a change, the shared tools first have to get a small made-up business right. If they don't, the last version that did is used.

    Returns the folder of that last version, or None if the newest ones are fine, and a warning.
    """
    good, tools = keep / "good-tools", CODE / "tools"
    if (good / "mark.txt").exists() and (good / "mark.txt").read_text() == mark_of(tools):
        return None, ""
    tried = subprocess.run([sys.executable, "-m", "swarm.try_tools"], cwd=CODE.parent, capture_output=True, timeout=120)
    if tried.returncode == 0:
        shutil.rmtree(good, ignore_errors=True)
        shutil.copytree(tools, good / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        (good / "mark.txt").write_text(mark_of(tools))
        return None, ""
    if (good / "tools").exists():
        return str(good), "The newest shared tools did not get a small made-up business right, so the last version that did was used."
    return None, "The shared tools did not get a small made-up business right, and there is no earlier version. Do not trust this page."


def tidy(keep):
    """Older runs only keep what was found, and not the tables that it was worked out from. The newest run keeps all of it, and so does the last one with older files, to compare with.
    What a run said about the dates to come stays until those dates have passed."""
    runs = newest(keep)
    last = [noted(f, "today") for f in runs]
    stay = runs[:1] + [f for f, day in zip(runs, last) if day and day < last[0]][:1]
    for folder, day in zip(runs, last):
        for name in ONLY_NOW:
            if folder not in stay:
                shutil.rmtree(folder / name, ignore_errors=True)
        if not day or not last[0] or days_between(day, last[0]) > float(noted(folder, "days ahead") or 84) + LOOK_BACK:
            shutil.rmtree(folder / "told", ignore_errors=True)


def days_between(a, b):
    return (datetime.strptime(b[:10], "%Y-%m-%d") - datetime.strptime(a[:10], "%Y-%m-%d")).days


def newest(keep):
    """All runs, the newest first."""
    return sorted((f for f in (keep / "runs").iterdir() if f.is_dir()), key=lambda f: (f.name[:10], len(f.name), f.name), reverse=True)


def noted(folder, what):
    """Something that was written down about a run, such as the last day in its files, or nothing if it never got that far."""
    try:
        with open(folder / "about.csv", newline="", encoding="utf-8") as f:
            return dict(row[:2] for row in csv.reader(f)).get(what, "")
    except OSError:
        return ""


def not_copied(folder, keep, to):
    """What to say if the last run is not in the second place. Otherwise nobody would find out before the copy is needed."""
    last = next((f for f in newest(keep) if f != folder and (f / "page.html").exists()), None)
    missing = to and last and noted(last, "copy to") == to and not (Path(to) / keep.name / "runs" / last.name / "page.html").exists()
    return "The last run is not in the second place that was asked for with “copy to” in settings.csv. Is that disk still there?" if missing else ""


def copy(keep, to, now):
    """Copies everything that is kept to a second place, and once a month looks if every file there can really be read back."""
    if not to:
        return
    there = Path(to) / keep.name
    if there == keep or keep in there.parents:
        raise NotApart("The copy would end up inside the folder that it is a copy of. Please choose another place in settings.csv.")
    shutil.copytree(keep, there, dirs_exist_ok=True, ignore=shutil.ignore_patterns("good-tools", *ONLY_NOW))
    checked = there / "checked.txt"
    if not checked.exists() or checked.read_text()[:7] != f"{now:%Y-%m}":
        files = [f.relative_to(there) for f in there.rglob("*") if f.is_file() and f.name != "checked.txt" and (keep / f.relative_to(there)).exists()]
        bad = filecmp.cmpfiles(keep, there, map(str, files), shallow=False)
        checked.write_text(f"{now:%Y-%m-%d}: {len(bad[0])} files are the same, {len(bad[1]) + len(bad[2])} are not\n")


def versions():
    out = {"python": platform.python_version(), "system": platform.system()}
    for name in ("numpy", "pandas", "lightgbm", "scikit-learn", "onnxruntime", "psutil"):
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out[name] = "missing"
    return out
