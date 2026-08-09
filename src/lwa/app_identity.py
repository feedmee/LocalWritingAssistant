"""Canonical public identity and per-user paths for LWA."""

from dataclasses import dataclass
import pathlib
import sys


@dataclass(frozen=True)
class AppIdentity:
    product_name: str
    executable_name: str
    cli_name: str
    run_value_name: str
    ipc_prefix: str


@dataclass(frozen=True)
class CanonicalPaths:
    install_dir: pathlib.Path
    data_dir: pathlib.Path
    config_dir: pathlib.Path


IDENTITY = AppIdentity(
    product_name="LWA",
    executable_name="LWA.exe",
    cli_name="lwa",
    run_value_name="LWA",
    ipc_prefix="lwa-",
)

UPSTREAM_NAME = "Dikte"
UPSTREAM_URL = "https://github.com/yusufipk/dikte"


def logo_path():
    """Return the packaged/source path for the LWA brand mark."""
    root = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).parent))
    return root / "assets" / "lwa-logo.svg"


def canonical_paths(local_app_data: pathlib.Path, roaming_app_data: pathlib.Path):
    """Return the three canonical per-user LWA roots."""
    return CanonicalPaths(
        install_dir=local_app_data / "Programs" / IDENTITY.product_name,
        data_dir=local_app_data / IDENTITY.product_name,
        config_dir=roaming_app_data / IDENTITY.product_name,
    )
