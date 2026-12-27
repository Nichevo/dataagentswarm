"""Do the separate pages do what the settings say, and is nothing of a person thrown away?

    python tests/test_pages.py --seed 444

If the numbers on them are right is looked at in test_dashboard.py.
"""
import argparse
import re
import tempfile
from pathlib import Path

from made_up import as_known, business, put, whole

from swarm.yours import OURS

OTHERS = {"dashboard", "how-read", "how-sure", "network", "to-buy"}          # the shops make things themselves, so there is a network


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=444)
    args, results = parser.parse_args(), []

    def check(what, fine, more=""):
        results.append(bool(fine))
        print(f"{'fine' if fine else 'BAD ':5}{what}{f' ({more})' if more != '' else ''}")
    with tempfile.TemporaryDirectory() as folder:
        files, keep = put(as_known(business("shops", args.seed)[0]), Path(folder) / "files"), Path(folder) / "keep"
        there = lambda: {f.stem for f in (keep / "pages").glob("*.html")}
        links = lambda file: {(file.parent / to).resolve() for to in re.findall(r"href='([^'#]*)'", file.read_text(encoding="utf-8"))}
        run = whole(files, keep)
        families = {x for x in there() if x.startswith("family")}
        check("without a setting there is a page for each family", len(families) > 1 and there() == families | OTHERS, len(there()))
        check("every link leads to a page", all(to.exists() for f in [keep / "page.html", *(keep / "pages").glob("*.html")] for to in links(f)))
        check("the first page leads to all of them", {f.resolve() for f in (keep / "pages").glob("*.html")} <= links(keep / "page.html"))
        check("the first page is a small one", (keep / "page.html").stat().st_size < .3 * (run.folder / "page.html").stat().st_size)
        check("the run itself keeps everything in one file", not (run.folder / "pages").exists() and not (run.folder / "start.html").exists() and "id=boards" in (run.folder / "page.html").read_text(encoding="utf-8"))

        (keep / "pages" / "mine.html").write_text("<p>Something that a person put here", encoding="utf-8")
        (keep / "pages" / "family-of-last-year.html").write_text(f"<!DOCTYPE html><html><head><meta charset=utf-8>{OURS}", encoding="utf-8")
        whole(files, keep, [("pages", "Stores")])
        check("a person can choose the names that get a page", len([x for x in there() if x.startswith("store")]) > 1 and not [x for x in there() if x.startswith("family")], ", ".join(sorted(there())))
        check("a page of a person stays, and an old one of the swarm goes", "mine" in there() and "family-of-last-year" not in there())
        whole(files, keep, [("pages", "planet")])
        check("a column that is not there is said, and then the swarm chooses", "“planet”" in (keep / "page.html").read_text(encoding="utf-8") and there() == families | OTHERS | {"mine"})
        whole(files, keep, [("pages", "one file")])
        check("one file is one file", there() == {"mine"} and "id=boards" in (keep / "page.html").read_text(encoding="utf-8") and "pages/" not in (keep / "page.html").read_text(encoding="utf-8"))
    print(f"\n{sum(results)} of {len(results)} are fine")


if __name__ == "__main__":
    main()
