"""Resolve immutable package identities under the private server's original-ZIP cache."""
from pathlib import Path

from coordination_v2 import ROOT
from quark_package_export import PACKAGE_ID_RE

CACHE_ROOT = ROOT / "resources/small-packages"
SMALL_LIMIT = 10_000_000


def cache_archive(package, root=None):
    pid, name = package["package_id"], package["archive_name"]
    if not isinstance(pid, str) or not PACKAGE_ID_RE.fullmatch(pid):
        raise ValueError("invalid cache package ID")
    if not isinstance(name, str) or not name or name in (".", "..") or any(c in name for c in ("/", "\\", "\0")):
        raise ValueError("invalid cache archive name")
    root = Path(root or CACHE_ROOT).resolve(strict=True)
    archive = root / pid / "archive" / name
    if archive.resolve(strict=True) != archive or not archive.is_file():
        raise ValueError("unsafe cache archive")
    return archive
