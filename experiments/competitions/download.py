"""Downloads the files of the competitions into the folder `files`. They are not in this repository, because they are not ours to share.

    python download.py vn1 vn2 m5

VN1 and VN2 were organised by Nicolas Vandeput (SupChains). Please cite him if you use them:
  Vandeput, N. (2024). VN1 Forecasting - Accuracy Challenge. https://supchains.com/vn1-forecasting-competition/
  Vandeput, N. (2025). VN2 Inventory Planning Challenge. https://supchains.com/vn2-inventory-competition/
M5 was organised by the Makridakis Open Forecasting Center, with sales of Walmart. The rules of its files are on
https://www.kaggle.com/competitions/m5-forecasting-accuracy
"""
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

FILES = Path(__file__).parent / "files"
SUPCHAINS = "https://supchains.com/downloads/"
HUGGING_FACE = "https://huggingface.co/datasets/"
ARCHIVES = {"vn1": "vn1-forecasting-competition", "vn2": "vn2-inventory-competition"}
M5 = {**{name: f"kashif/M5/resolve/main/{name}" for name in ("calendar.csv", "sell_prices.csv", "sales_train_evaluation.csv")},
      "all_days.parquet": "autogluon/chronos_datasets/resolve/main/m5/train-00000-of-00001.parquet"}          # this one also has the last 28 days


def fetch(url, to):
    if to.exists():
        return
    to.parent.mkdir(parents=True, exist_ok=True)
    print("downloading", url)
    half = to.with_suffix(".part")
    with urllib.request.urlopen(url) as page, open(half, "wb") as file:
        shutil.copyfileobj(page, file)
    half.rename(to)


def get(name):
    if name == "m5":
        for file, where in M5.items():
            fetch(HUGGING_FACE + where, FILES / "m5" / file)
        return
    archive = FILES / f"{name}.zip"
    fetch(f"{SUPCHAINS}{ARCHIVES[name]}.zip", archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(FILES / name)                             # zipfile leaves out paths that would end up outside this folder


if __name__ == "__main__":
    for name in sys.argv[1:] or ["vn1", "vn2"]:
        get(name)
