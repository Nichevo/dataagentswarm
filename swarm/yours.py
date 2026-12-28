"""The files that a person can open and change: settings.csv, directions.csv, memory.csv, removed.csv and questions.csv.

None of them ever stops a run. While a file is open in Excel, Windows does not let anybody replace it, and sometimes not even read it. Then the swarm goes on with what it saw
last, and puts the new version next to the old one, such as memory-new.csv. The next run puts the two together. Whatever a person typed, added or took out wins, also if
that was during a run. The folder last-seen has a copy of each file as the swarm last saw it, because that is the only way to know what a person changed.
"""
import csv
import io
import os
import shutil
import time

WAIT = 3                                        # seconds to wait for a file that somebody has open
COLUMNS = {"memory.csv": ["kind", "about", "says", "expects", "score", "tests", "since", "checked", "yours"], "removed.csv": ["kind", "about", "says"], "questions.csv": ["about", "question", "answer"]}
TYPED = {"memory.csv": "yours", "questions.csv": "answer"}
ASKED = ["do", "number", "who", "value", "from", "until"]                               # what a person types in directions.csv. Behind it the swarm writes what it understood
OURS = "<meta name=generator content=dataagentswarm>"                                   # so that the swarm takes away no page but its own
EXAMPLE = "example: "
EXAMPLES = [("focus on", "", "North", "", "", ""), ("leave out", "", "store 7", "", "", ""), ("stay quiet about", "deliveries", "", "", "", ""), ("expect a change", "sales", "snacks", "+10%", "1 Dec 2026", "31 Dec 2026"),
            ("keep a total", "sales", "North", "12000", "Jan 2027", "Mar 2027"), ("sells like", "sales", "item 2001", "item 1001, 80%", "1 Feb 2027", ""), ("replaces", "sales", "item 2002", "item 1002", "1 Feb 2027", ""),
            ("stops", "sales", "item 1003", "", "31 Jan 2027", ""), ("tell me when", "stock", "each item", "below 20", "", "")]


def patiently(do, *give):
    """Tries it again for a few seconds, because most programs only hold a file for a moment."""
    until = time.monotonic() + WAIT
    while True:
        try:
            return do(*give)
        except OSError:
            if time.monotonic() > until:
                raise
            time.sleep(.2)


def cells(file):
    raw = patiently(file.read_bytes) if file.exists() else b""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:                  # saved by a program that still uses the old Windows letters
        text = raw.decode("cp1252", "replace")
    top = text.partition("\n")[0]
    return [row for row in csv.reader(io.StringIO(text.replace("\0", ""), newline=""), delimiter=";" if ";" in top and "," not in top else ",") if any(row)]          # Excel uses semicolons in some countries


def rows(file):
    head, *body = cells(file) or [["about"]]
    if "about" not in head:
        raise OSError("this is another kind of file now")
    return [{**dict.fromkeys(head, ""), **dict(zip(head, row))} for row in body]


def write(file, lines):
    """All at once, so that nobody ever sees half a file. The mark at the start tells Excel which letters these are."""
    file.parent.mkdir(exist_ok=True)
    part = file.with_name(file.name + ".part")
    with open(part, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(lines)
    patiently(os.replace, part, file)


def copy(file, to):
    part = to.with_name(to.name + ".part")
    shutil.copyfile(file, part)
    patiently(os.replace, part, to)


def show(folder, keep):
    """Puts the newest pages where a person opens them, and takes away those of the last run that are not there any more. Returns the names of those that could not be replaced."""
    new, old, left = folder / "pages", keep / "pages", []
    start = folder / "start.html"
    apart = start.exists()                      # the last one that is made, so then the others are there too
    if apart:
        old.mkdir(exist_ok=True)
        for file in new.glob("*.html"):
            try:
                copy(file, old / file.name)
            except OSError:
                left.append(file.name)
    for file in old.glob("*.html"):
        if not (apart and (new / file.name).exists()) and OURS in file.read_text(encoding="utf-8", errors="replace")[:300]:
            try:
                file.unlink()
            except OSError:
                left.append(file.name)
    for name in ("page.html", "page-new.html"):
        try:
            copy(start if apart else folder / "page.html", keep / name)
            if name == "page.html":
                (keep / "page-new.html").unlink(missing_ok=True)
            break
        except OSError:
            left.append(name)
    shutil.rmtree(new, ignore_errors=True)      # an older run keeps everything in one file
    start.unlink(missing_ok=True)
    return left


def save(file, name, lines):
    write(file, [COLUMNS[name], *([row.get(c, "") for c in COLUMNS[name]] for row in lines)])


def note(file, name, lines):
    """For the swarm itself. If even that does not work, it only knows a little less about what a person changed."""
    try:
        save(file, name, lines)
    except OSError:
        pass


def places(keep, name):
    """The file itself, the new version next to it, and what the swarm keeps for itself: the file as it last saw it, as it was before that, and a new version that still waits."""
    new = name.replace(".csv", "-new.csv")
    return keep / name, keep / new, *(keep / "last-seen" / n for n in (name, name.replace(".csv", "-before.csv"), new))


def by_key(name, lines):
    """A link is its own line. For everything else in the memory there is only one line, and the swarm may change its mind about what that says."""
    return {(r.get("kind", ""), r.get("about", ""), r.get("question", ""), r.get("says", "") if name == "removed.csv" or r.get("kind") == "link" else ""): r for r in lines}


def together(name, seen, now, new):
    """The new version, with everything that a person changed since the swarm saw the file."""
    seen, now, new, typed = by_key(name, seen), by_key(name, now), by_key(name, new), TYPED.get(name)
    for key, row in now.items():
        if key not in seen or typed and row.get(typed, "") != seen[key].get(typed, ""):
            new[key] = {**new.get(key, row), **({typed: row.get(typed, "")} if typed else {})}
    return [row for key, row in new.items() if key in now or key not in seen]


def begun_with(keep, name, now):
    """What the person began with: what the swarm saw last, or the version before that, if a program had it open while the swarm replaced it and then saved the old one."""
    _, _, *kept = places(keep, name)
    seen, before = map(rows, kept[:2])
    mine = by_key(name, now)

    def alike(other):
        other = by_key(name, other)
        return sum(v == other[k].get(c) for k in mine.keys() & other.keys() for c, v in mine[k].items() if c != TYPED.get(name))
    return before if alike(before) > alike(seen) else seen


def take(keep, name, said):
    """The lines to begin a run with."""
    file, spare, seen, _, waits = places(keep, name)
    new = rows(waits) if waits.exists() else rows(seen)
    try:                                        # maybe somebody already typed in the new version, but one that was open too can be an old one
        same = lambda lines: [(r["about"], r.get("says"), r.get("tests"), r.get("question")) for r in lines]
        new = together(name, new, rows(spare), new) if waits.exists() and same(rows(spare)) == same(new) else new
    except OSError:
        pass
    if not file.exists():                       # somebody took it away, and that is a fresh start
        return new if waits.exists() else []
    try:
        now = rows(file)
    except OSError:
        said.append(f"{name} could not be read. Is it open in another program? This run went on with what was in it before, and the next one will use what you changed.")
        return new
    began = begun_with(keep, name, now)
    out = together(name, began, now, new)
    if waits.exists() or began != rows(seen):
        put(keep, name, out, now, said)
    else:
        note(seen, name, now)
    return out


def give(keep, name, new, said):
    """Puts the new version in its place, at the end of a run."""
    file, *_ = places(keep, name)
    try:
        now = rows(file) if file.exists() else None
    except OSError:
        now = None
    put(keep, name, new if now is None else together(name, begun_with(keep, name, now), now, new), now, said)


def put(keep, name, new, now, said):
    file, spare, seen, before, waits = places(keep, name)
    try:
        if now is None and file.exists():
            raise OSError("nobody knows what a person changed in it")
        save(file, name, new)
    except OSError:
        file.with_name(file.name + ".part").unlink(missing_ok=True)
        if now is not None:
            note(seen, name, now)               # what a person changed until now is in the new version
        note(waits, name, new)
        try:
            save(spare, name, new)
        except OSError:                         # that one is open too
            pass
        said.append(f"{name} was open in another program, so the new version is in {spare.name}. Nothing that you typed is lost. Once {name} is closed, the next run puts the two together.")
        return
    note(before, name, now or [])
    note(seen, name, new)
    waits.unlink(missing_ok=True)
    try:
        spare.unlink(missing_ok=True)
    except OSError:                             # it is open, and does not count any more
        pass


def directions(keep, said):
    """The lines of directions.csv, each with its number in the file. The file is made the first time, with an example of each kind. Those are skipped."""
    file, _, seen, *_ = places(keep, "directions.csv")
    head = [*ASKED, "understood"]
    try:
        if not file.exists():
            write(file, [head, *((EXAMPLE + do, *more, "Take away the word “example:” to use a line like this.") for do, *more in EXAMPLES)])
        lines = cells(file)
        if lines and "do" not in [c.strip().lower() for c in lines[0]]:
            raise OSError("this is another kind of file now")
        write(seen, lines or [head])
    except OSError:
        said.append("directions.csv could not be read. Is it open in another program? This run followed the lines that were in it before.")
        lines = cells(seen)
    names = [c.strip().lower() for c in lines[0]] if lines else head
    found = [(k, {**dict.fromkeys(head, ""), **{c: v.strip() for c, v in zip(names, row)}}) for k, row in enumerate(lines[1:], 2)]
    return [(k, row) for k, row in found if row["do"] and not row["do"].lower().startswith(EXAMPLE.strip())]


def heard(keep, asked, answers, said):
    """Writes behind each line how it was understood and what came of it. Lines that a person typed during the run stay as they are."""
    file, _, seen, *_ = places(keep, "directions.csv")
    typed = lambda row: tuple(row.get(c, "").strip() for c in ASKED)
    known = {typed(row): answers.get(k, "") for k, row in asked}
    try:
        lines = cells(file) if known and file.exists() else []
        names = [c.strip().lower() for c in lines[0]] if lines else []
        if "do" not in names:
            return
        names += [] if "understood" in names else ["understood"]
        out = [names]
        for line in lines[1:]:
            row = dict(zip(names, line))
            out.append([row.get(c, "") if c != "understood" else known.get(typed(row), row.get(c, "")) for c in names])
        if out != lines:
            write(file, out)
            write(seen, out)
    except OSError:
        file.with_name(file.name + ".part").unlink(missing_ok=True)
        said.append("directions.csv was open in another program, so what the swarm understood is only on this page.")


def settings(keep, usual, said):
    """What a person can change about a run. The file is made the first time, and after that it is only read."""
    file, _, seen, *_ = places(keep, "settings.csv")
    try:
        if not file.exists():
            write(file, [("name", "value"), *usual.items()])
        lines = cells(file)
        if lines and not any(row[0].strip().lower() in usual for row in lines):
            raise OSError("this is another kind of file now")
        write(seen, lines)
        mine = True
    except OSError:
        said.append("settings.csv could not be read. Is it open in another program? This run used the settings of the one before.")
        lines, mine = cells(seen), False
    found = {row[0].strip().lower(): ",".join(row[1:]).strip() for row in lines}
    new = [(name, value) for name, value in usual.items() if name not in found]
    if new and lines and mine:                  # a newer version of the swarm knows more settings. They are added, so that a person can find them
        try:
            write(file, [*lines, *new])
            write(seen, [*lines, *new])
        except OSError:                         # it is open in another program, so the next run tries again
            file.with_name(file.name + ".part").unlink(missing_ok=True)
    return {name: found.get(name, value) for name, value in usual.items()}
