"""The `poli-page` SDK this repository installs, and what its pages say about it."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = ("pyproject.toml", "example-app/pyproject.toml")


def _manifest(name: str) -> dict[str, Any]:
    return tomllib.loads((ROOT / name).read_text(encoding="utf-8"))


def test_sdk_pin_is_the_rev_of_both_manifests() -> None:
    # sdk.pin exists exactly while the manifests install poli-page from git.
    pin_file = ROOT / "sdk.pin"
    pin = pin_file.read_text(encoding="utf-8").splitlines()[0] if pin_file.is_file() else None
    for name in MANIFESTS:
        source = _manifest(name).get("tool", {}).get("uv", {}).get("sources", {})
        assert source.get("poli-page", {}).get("rev") == pin, name


def test_the_readme_and_the_docs_name_the_required_sdk() -> None:
    dependencies: list[str] = _manifest("pyproject.toml")["project"]["dependencies"]
    pages = [ROOT / "README.md", *(ROOT / "docs/src/content/docs").rglob("*.mdx")]
    named = {
        requirement: page.name
        for page in pages
        for requirement in re.findall(r"poli-page>=[\d.,<]+", page.read_text(encoding="utf-8"))
    }

    assert named
    assert set(named) <= set(dependencies), named
