"""The last resort: a page for when the page itself went wrong. It uses nothing but Python, so there is nothing in it that could be missing."""
import csv
from html import escape


def rows(file):
    try:
        with open(file, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def page(folder, files, problems):
    """Whatever the agents did write down, in the plainest form."""
    story, checked = rows(folder / "story.csv"), {r["line"]: r["fine"] for r in rows(folder / "checked.csv")}
    lines = [r["text"] for r in sorted(story, key=lambda r: float(r["rank"] or 99)) if r["kind"] != "count" and checked.get(r["line"], "yes") in ("yes", "nothing to work out")]
    questions = [r["question"] for file in sorted((folder / "questions").glob("*.csv")) for r in rows(file)] if (folder / "questions").is_dir() else []
    if not lines and not questions and not problems:
        questions = [f"There was nothing to work with in {files}. Are there CSV files in it?"]
    part = lambda title, some: f"<h2>{title}</h2>" + "".join(f"<p>{escape(x)}</p>" for x in some) if some else ""
    (folder / "page.html").write_text(
        "<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>What stands out</title>"
        "<style>body{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:24px auto;padding:0 16px}</style><h1>What stands out</h1>"
        f"<p>Something went wrong while this page was made, so this is only the plainest form of it.</p>{part('What was found', lines) or '<p>Nothing was found in this run.</p>'}"
        f"{part('Questions for you', questions)}{part('What went wrong', problems)}</html>", encoding="utf-8")
