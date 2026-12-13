"""Finds the files in `product/`, which the wheel ships inside the package."""

from pathlib import Path

PACKAGED = Path(__file__).resolve().parent / "product"
IN_REPOSITORY = Path(__file__).resolve().parents[2] / "product"


def product_file(name: str) -> Path:
    return (PACKAGED if PACKAGED.is_dir() else IN_REPOSITORY) / name
