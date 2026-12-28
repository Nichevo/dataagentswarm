"""Runs the swarm on a folder with your CSV files.

    python -m swarm FILES KEEP

FILES is the folder with your files. They are only read, and never changed. KEEP is a private folder for everything that the swarm makes and remembers. It is made if it is not
there. Neither may be inside the folder of this code. At the end, open KEEP/page.html.
"""
import argparse
import sys
from importlib import import_module


def main():
    say = argparse.ArgumentParser(prog="python -m swarm", description="Reads a folder with CSV files, and makes a page with what stands out and what comes next. Nothing leaves this PC.")
    say.add_argument("files", help="the folder with your CSV files. They are only read, and never changed")
    say.add_argument("keep", help="a private folder for everything that the swarm makes and remembers, outside the folder of this code")
    asked = say.parse_args()
    missing = []
    for name in ("numpy", "pandas"):
        try:
            import_module(name)
        except Exception:
            missing.append(name)
    if missing:
        sys.exit(f"The swarm cannot start, because {' and '.join(missing)} cannot be used here. Type: conda install -c conda-forge {' '.join(missing)}")
    from .runner import run
    from .safety import NotApart
    try:
        folder = run(asked.files, asked.keep)
    except NotApart as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit("Stopped. The page of the last run that ended is still there.")
    print(f"Done. Open {folder.parent.parent / 'page.html'}")


if __name__ == "__main__":                      # each desk is a program of its own that starts here too
    main()
