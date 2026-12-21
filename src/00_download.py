"""Step 1.1: Download and unzip the Zippto Night Owl dataset into data/raw/."""

import shutil
import sys
import zipfile
from pathlib import Path

import requests

from config import DATASET_URL, RAW, ROOT
from utils import write_blocker

REQUIRED_FILES = [
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_sheet.json",
    "cost_rider_by_hour.csv",
]


def print_file_list() -> None:
    files = sorted([p for p in RAW.iterdir() if p.is_file()])
    print(f"Files in {RAW} ({len(files)} files):")
    for p in files:
        print(f"  {p.name:30s} {p.stat().st_size:>12,} bytes")


def assert_required_files() -> None:
    missing = [name for name in REQUIRED_FILES if not (RAW / name).is_file()]
    if missing:
        msg = f"Missing required files in {RAW}: {missing}"
        write_blocker("Missing raw dataset files", "src/00_download.py", msg)
        sys.exit(1)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)

    # Idempotent: if all required files are already present in data/raw/, skip download.
    if all((RAW / name).is_file() for name in REQUIRED_FILES):
        print(f"All {len(REQUIRED_FILES)} required files already present in {RAW}; skipping download.")
        print_file_list()
        return

    zip_path = ROOT / "data" / "zippto_night_owl_v1.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {DATASET_URL} -> {zip_path} ...")
    try:
        with requests.get(DATASET_URL, stream=True, timeout=60) as r:
            r.raise_for_status()
            with zip_path.open("wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
    except Exception as exc:
        msg = (
            f"Download failed from {DATASET_URL}: {exc}\n"
            f"Please place the unzipped files manually in {RAW}."
        )
        write_blocker("Dataset download failed", "src/00_download.py", msg)
        print(msg)
        sys.exit(1)

    print(f"Downloaded {zip_path.stat().st_size:,} bytes. Extracting to {RAW} ...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(RAW)

    # If files landed inside a subfolder, move them up so data/raw/orders.csv exists.
    if not (RAW / "orders.csv").is_file():
        matches = list(RAW.rglob("orders.csv"))
        if matches:
            sub_dir = matches[0].parent
            print(f"Moving extracted files from {sub_dir} -> {RAW} ...")
            for item in list(sub_dir.iterdir()):
                dest = RAW / item.name
                if dest.exists():
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                shutil.move(str(item), str(dest))
            # Remove empty nested directories
            for d in sorted(RAW.rglob("*"), reverse=True):
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()

    assert_required_files()
    print_file_list()


if __name__ == "__main__":
    main()
