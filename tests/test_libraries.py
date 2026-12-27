"""What if a library is missing, damaged, or goes wrong while it is used?

    python tests/test_libraries.py

Something with the same name is put in the way of the real one. With numpy and pandas there has to be a page. Without one of those two there has to be one plain sentence. One of the
files is an Excel file, and the page has to say so if nobody can open it.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from made_up import HERE, as_known, business, put
from test_layouts import lay

MISSING, DAMAGED = "raise ModuleNotFoundError('No module named here')", "raise OSError('cannot load library')"
FAILS = "def __getattr__(name):\n    if name.startswith('__'):\n        raise AttributeError(name)\n    raise RuntimeError('it does not work')"
WAYS = {"lightgbm is missing": dict(lightgbm=MISSING), "lightgbm is damaged": dict(lightgbm=DAMAGED), "lightgbm fails when it is used": dict(lightgbm=FAILS),
        "onnxruntime is missing": dict(onnxruntime=MISSING), "onnxruntime is damaged": dict(onnxruntime=DAMAGED), "onnxruntime fails when it is used": dict(onnxruntime=FAILS),
        "lightgbm and scikit-learn are missing": dict(lightgbm=MISSING, sklearn=MISSING), "psutil is missing": dict(psutil=MISSING), "psutil is damaged": dict(psutil=DAMAGED),
        "psutil fails when it is used": dict(psutil=FAILS), "all of them are missing": dict(lightgbm=MISSING, sklearn=MISSING, psutil=MISSING, scipy=MISSING, onnxruntime=MISSING, python_calamine=MISSING),
        "python-calamine is missing": dict(python_calamine=MISSING), "python-calamine is damaged": dict(python_calamine=DAMAGED), "python-calamine fails when it is used": dict(python_calamine=FAILS),
        "numpy is missing": dict(numpy=MISSING), "pandas is damaged": dict(pandas=DAMAGED)}

EXCEL = "deliveries.xlsx"


def one(job):
    what, files = job
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "in the way").mkdir()
        for name, text in WAYS[what].items():
            (folder / "in the way" / f"{name}.py").write_text(text + "\n")
        done = subprocess.run([sys.executable, "-W", "ignore", "-m", "swarm", str(files), str(folder / "keep")], cwd=HERE, capture_output=True, text=True, env=os.environ | {"PYTHONPATH": str(folder / "in the way")})
        page = folder / "keep" / "page.html"
        text = page.read_text(encoding="utf-8") if page.exists() else ""
        needed = {"numpy", "pandas"} & set(WAYS[what])
        asks = f"{EXCEL} is an Excel file" in text
        fine = done.returncode and "cannot be used here" in done.stderr and "Traceback" not in done.stderr if needed else text and "plainest form" not in text and done.returncode == 0 and asks == ("python_calamine" in WAYS[what])
        return fine, what, done.stderr.strip().split("\n")[-1][:150] if needed or not fine else f"a page{', which says what went wrong' if 'went wrong' in text else ''}{', and asks about the Excel file' if asks else ''}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=346)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        shown = as_known(business("shops", args.seed)[0])
        excel = shown.pop(EXCEL.removesuffix(".xlsx"))
        files = put(shown, Path(folder) / "files")
        lay({EXCEL: excel}, files)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(one, [(what, files) for what in WAYS]))
    for fine, what, more in results:
        print(f"{'fine' if fine else 'BAD ':5}{what:42}{more}")
    print(f"\n{sum(bool(r[0]) for r in results)} of {len(results)}")
    return all(r[0] for r in results)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
