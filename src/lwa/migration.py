"""Fail-closed migration of legacy per-user data to the LWA identity."""

from dataclasses import dataclass
import argparse
import hashlib
import json
import pathlib
import sys


MODEL_EXTENSIONS = frozenset({".gguf", ".bin", ".onnx", ".pt", ".safetensors"})
TRANSIENT_EXTENSIONS = frozenset({".log", ".pid"})


class MigrationConflictError(RuntimeError):
    """Raised before mutation when a legacy and canonical path both exist."""


@dataclass(frozen=True)
class MigrationReport:
    executed: bool
    moves: tuple[tuple[pathlib.Path, pathlib.Path], ...]
    model_hashes: tuple[tuple[str, str], ...]
    removed_transient_files: tuple[pathlib.Path, ...]


def _sha256(path: pathlib.Path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _model_hashes(data_dir: pathlib.Path):
    models = data_dir / "models"
    if not models.exists():
        return ()
    return tuple(
        (str(path.relative_to(data_dir)), _sha256(path))
        for path in sorted(models.rglob("*"))
        if path.is_file() and path.suffix.casefold() in MODEL_EXTENSIONS
    )


def migrate_legacy_data(local_app_data, roaming_app_data, *, execute=False):
    """Plan or execute an atomic same-volume migration from legacy paths.

    Existing canonical destinations fail closed before any move. Raw config,
    history, prompt, or transcript content is never read by this function.
    """
    local_root = pathlib.Path(local_app_data)
    roaming_root = pathlib.Path(roaming_app_data)
    candidates = (
        (local_root / "dikte", local_root / "LWA"),
        (roaming_root / "dikte", roaming_root / "LWA"),
    )
    moves = tuple((source, target) for source, target in candidates if source.exists())
    conflicts = tuple(target for source, target in moves if target.exists())
    if conflicts:
        joined = ", ".join(str(path) for path in conflicts)
        raise MigrationConflictError(f"Canonical LWA destination already exists: {joined}")

    legacy_data = local_root / "dikte"
    hashes_before = _model_hashes(legacy_data) if legacy_data.exists() else ()
    if not execute:
        return MigrationReport(False, moves, hashes_before, ())

    completed = []
    try:
        for source, target in moves:
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)
            completed.append((source, target))
        canonical_data = local_root / "LWA"
        hashes_after = _model_hashes(canonical_data) if canonical_data.exists() else ()
        if hashes_after != hashes_before:
            raise RuntimeError("Model hash verification failed after migration")
    except Exception:
        for source, target in reversed(completed):
            if target.exists() and not source.exists():
                target.rename(source)
        raise

    removed = []
    canonical_data = local_root / "LWA"
    if canonical_data.exists():
        for path in sorted(canonical_data.rglob("*")):
            if path.is_file() and path.suffix.casefold() in TRANSIENT_EXTENSIONS:
                path.unlink()
                removed.append(path)
    return MigrationReport(True, moves, hashes_before, tuple(removed))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Plan or execute the legacy-to-LWA data migration.")
    parser.add_argument("--local-app-data", required=True)
    parser.add_argument("--roaming-app-data", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = migrate_legacy_data(
            args.local_app_data,
            args.roaming_app_data,
            execute=args.execute,
        )
    except (MigrationConflictError, OSError, RuntimeError) as exc:
        print(f"LWA migration failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "executed": report.executed,
        "move_count": len(report.moves),
        "model_count": len(report.model_hashes),
        "removed_transient_count": len(report.removed_transient_files),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
