"""Downloads the files of the competitions into the folder `files`. They are not in this repository, because they are not ours to share.

    python download.py vn1 vn2 m5 stores series

VN1 and VN2 were organised by Nicolas Vandeput (SupChains). Please cite him if you use them:
  Vandeput, N. (2024). VN1 Forecasting - Accuracy Challenge. https://supchains.com/vn1-forecasting-competition/
  Vandeput, N. (2025). VN2 Inventory Planning Challenge. https://supchains.com/vn2-inventory-competition/
M5 was organised by the Makridakis Open Forecasting Center, with sales of Walmart. The rules of its files are on
https://www.kaggle.com/competitions/m5-forecasting-accuracy
The series of the M3 and M4 (`series`) come from https://huggingface.co/datasets/autogluon/chronos_datasets
The files of `stores` are part of fev-bench, a public test by Shchur et al. (2025), https://arxiv.org/abs/2509.26468, with the results of 30 methods. Where each
file came from first, and its rules, is on https://huggingface.co/datasets/autogluon/fev_datasets
"""
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

FILES = Path(__file__).parent / "files"
SUPCHAINS = "https://supchains.com/downloads/"
HUGGING_FACE = "https://huggingface.co/"
ARCHIVES = {"vn1": "vn1-forecasting-competition", "vn2": "vn2-inventory-competition"}
M5 = {**{name: f"datasets/kashif/M5/resolve/main/{name}" for name in ("calendar.csv", "sell_prices.csv", "sales_train_evaluation.csv")},
      "all_days.parquet": "datasets/autogluon/chronos_datasets/resolve/main/m5/train-00000-of-00001.parquet"}          # this one also has the last 28 days

SHOPS = ("favorita_stores/1D", "rossmann/1D", "rohlik_sales/1D", "walmart", "restaurant", "hierarchical_sales/1D", "rohlik_orders/1D", "hermes")
UNSEEN = ("favorita_transactions/1D", "hospital_admissions/1D", "hospital_admissions/1W", "hospital", "LOOP_SEATTLE/1D", "M_DENSE/1D", "solar/1D", "ercot/1D", "ercot/1W", "us_consumption/1M", "australian_tourism")
STORES = {**{where.replace("/", "_") + ".parquet": f"datasets/autogluon/fev_datasets/resolve/main/{where}/train-00000-of-00001.parquet" for where in SHOPS + UNSEEN},
          "published.csv": "spaces/autogluon/fev-bench/resolve/7f74891c813e/tables/summaries.csv"}              # how far off 30 well-known methods were, October 2026

SERIES = {f"{name}_{each}.parquet": f"datasets/autogluon/chronos_datasets/resolve/main/{name}_{each}/train-00000-of-00001.parquet" for name in ("monash_m3", "m4") for each in ("yearly", "quarterly", "monthly")}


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
    if name in ("m5", "stores", "series"):
        for file, where in dict(m5=M5, stores=STORES, series=SERIES)[name].items():
            fetch(HUGGING_FACE + where, FILES / name / file)
        return
    archive = FILES / f"{name}.zip"
    fetch(f"{SUPCHAINS}{ARCHIVES[name]}.zip", archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(FILES / name)                             # zipfile leaves out paths that would end up outside this folder


if __name__ == "__main__":
    for name in sys.argv[1:] or ["vn1", "vn2"]:
        get(name)
