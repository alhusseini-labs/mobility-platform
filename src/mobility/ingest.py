"""Data ingestion utilities for the mobility platform."""


import csv
import logging
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# 1. Configure structured logging instead of using print()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)

# 2. Define configuration constants at the top
DEFAULT_GTFS_URL = "https://cdn.mbta.com/MBTA_GTFS.zip"
RAW_DATA_DIR = Path("data/raw")
REQUIRED_FILES = ("agency.txt", "routes.txt", "stops.txt", "trips.txt")


def download_feed(url: str, output_path: Path, timeout: int = 30) -> Path:
    """Download a GTFS zip archive from a URL to a local path."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Starting download from %s", url)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "urban-mobility-platform/0.1"},
    )
    temp_path: Path | None = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"Failed to download feed. HTTP status: {response.status}")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=output_path.parent,
                prefix=f".{output_path.name}.",
                suffix=".part",
                delete=False,
            ) as temporary_file:
                temp_path = Path(temporary_file.name)
                shutil.copyfileobj(response, temporary_file)

        temp_path.replace(output_path)
    except Exception:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise

    logger.info("Saved archive to %s (%d bytes)", output_path, output_path.stat().st_size)
    return output_path


def extract_archive(zip_path: Path, extract_dir: Path) -> Path:
    """Extract a GTFS zip archive into the target directory."""
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    extract_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Extracting %s into %s", zip_path, extract_dir)

    with zipfile.ZipFile(zip_path, "r") as archive:
        archive.extractall(extract_dir)

    return extract_dir


def validate_required_files(extract_dir: Path, required_files: tuple[str, ...]) -> None:
    """Verify that all expected GTFS files exist; fail loudly if any are missing."""
    missing = [name for name in required_files if not (extract_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"GTFS validation failed. Missing required files: {', '.join(missing)}"
        )
    logger.info("Validation passed: all %d required files found", len(required_files))


def compute_summary_stats(extract_dir: Path, filenames: tuple[str, ...]) -> dict[str, int]:
    """Count data rows (excluding headers) in each GTFS CSV file."""
    stats: dict[str, int] = {}
    for filename in filenames:
        file_path = extract_dir / filename
        with file_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)  # Skip header row
            stats[filename] = sum(1 for _ in reader)
    return stats


def run_ingestion(url: str = DEFAULT_GTFS_URL, raw_dir: Path = RAW_DATA_DIR) -> dict[str, int]:
    """Orchestrate the Version 0.1 static GTFS ingestion workflow."""
    zip_path = raw_dir / "gtfs_static.zip"
    extract_dir = raw_dir / "extracted"

    download_feed(url, zip_path)
    extract_archive(zip_path, extract_dir)
    validate_required_files(extract_dir, REQUIRED_FILES)
    stats = compute_summary_stats(extract_dir, REQUIRED_FILES)

    for filename, row_count in stats.items():
        logger.info("Summary | %s: %d rows", filename, row_count)
    return stats


if __name__ == "__main__":
    run_ingestion()
