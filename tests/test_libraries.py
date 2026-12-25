"""What if a library is missing, damaged, or goes wrong while it is used?

    python tests/test_libraries.py

Something with the same name is put in the way of the real one. With numpy and pandas there has to be a page. Without one of those two there has to be one plain sentence.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from made_up import HERE, as_known, business, put

MISSING, DAMAGED = "raise ModuleNotFoundError('No module named here')", "raise OSError('cannot load library')"
FAILS = "def __getattr__(name):\n    if name.startswith('__'):\n        raise AttributeError(name)\n    raise RuntimeError('it does not work')"
WAYS = {"lightgbm is missing": dict(lightgbm=MISSING), "lightgbm is damaged": dict(lightgbm=DAMAGED), "lightgbm fails when it is used": dict(lightgbm=FAILS),
        "onnxruntime is missing": dict(onnxruntime=MISSING), "onnxruntime is damaged": dict(onnxruntime=DAMAGED), "onnxruntime fails when it is used": dict(onnxruntime=FAILS),
        "lightgbm and scikit-learn are missing": dict(lightgbm=MISSING, sklearn=MISSING), "psutil is missing": dict(psutil=MISSING), "psutil is damaged": dict(psutil=DAMAGED),
        "psutil fails when it is used": dict(psutil=FAILS), "all of them are missing": dict(lightgbm=MISSING, sklearn=MISSING, psutil=MISSING, scipy=MISSING, onnxruntime=MISSING),
        "numpy is missing": dict(numpy=MISSING), "pandas is damaged": dict(pandas=DAMAGED)}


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
        fine = done.returncode and "cannot be used here" in done.stderr and "Traceback" not in done.stderr if needed else text and "plainest form" not in text and done.returncode == 0
        return fine, what, done.stderr.strip().split("\n")[-1][:150] if needed or not fine else f"a page{', which says what went wrong' if 'went wrong' in text else ''}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=346)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        files = put(as_known(business("shops", args.seed)[0]), Path(folder) / "files")
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(one, [(what, files) for what in WAYS]))
    for fine, what, more in results:
        print(f"{'fine' if fine else 'BAD ':5}{what:42}{more}")
    print(f"\n{sum(bool(r[0]) for r in results)} of {len(results)}")


if __name__ == "__main__":
    main()
