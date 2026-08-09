"""Collect installed dependency license files for a Windows release."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from importlib.metadata import distribution
from pathlib import Path


PACKAGES = (
    "PyQt6",
    "numpy",
    "sounddevice",
    "soxr",
    "psutil",
    "python-docx",
    "lxml",
    "google-genai",
    "pyinstaller",
)


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._") or "package"


def _license_candidates(dist) -> list[str]:
    declared = list(dist.metadata.get_all("License-File") or [])
    candidates = list(declared)
    if not declared:
        candidates = [
            str(path)
            for path in (dist.files or [])
            if any(marker in str(path).lower() for marker in ("license", "copying", "notice"))
        ]
    resolved: list[str] = []
    seen: set[str] = set()
    for relative in candidates:
        source = Path(dist.locate_file(relative))
        if source.is_file():
            options = [relative]
        else:
            name = Path(relative).name.casefold()
            options = [
                str(path)
                for path in (dist.files or [])
                if Path(path).name.casefold() == name
                and any(marker in str(path).lower() for marker in ("license", "copying", "notice"))
            ]
        for option in options:
            if option not in seen:
                seen.add(option)
                resolved.append(option)
    return resolved


def collect(output: Path) -> dict[str, object]:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, object]] = []
    for package in PACKAGES:
        dist = distribution(package)
        metadata = dist.metadata
        package_dir = output / _safe(metadata["Name"] or package)
        package_dir.mkdir(exist_ok=True)
        copied: list[str] = []
        for index, relative in enumerate(_license_candidates(dist), start=1):
            source = Path(dist.locate_file(relative))
            if not source.is_file():
                continue
            target = package_dir / f"{index:02d}-{_safe(Path(relative).name)}"
            shutil.copyfile(source, target)
            copied.append(str(target.relative_to(output)))
        manifest.append(
            {
                "name": metadata["Name"] or package,
                "version": metadata["Version"],
                "license": metadata.get("License-Expression") or metadata.get("License") or "unspecified",
                "source": (metadata.get_all("Home-page") or metadata.get_all("Project-URL") or [""])[0],
                "files": copied,
            }
        )
    result = {"format": "lwa-third-party-licenses-v1", "packages": manifest}
    (output / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    collect(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
