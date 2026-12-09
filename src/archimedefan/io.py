"""Strict research data, source provenance and artifact hashes."""
from __future__ import annotations
from dataclasses import asdict, fields, is_dataclass
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import subprocess
from typing import Any, TypeVar

T = TypeVar("T")


def native(value: Any) -> Any:
    """Convert NumPy/dataclass values; never silently replace nonfinite results."""
    if is_dataclass(value) and not isinstance(value, type):
        return native(asdict(value))
    if isinstance(value, dict):
        return {str(k): native(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [native(v) for v in value]
    if hasattr(value, "tolist"):
        return native(value.tolist())
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Nonfinite result: use explicit null and a validity status")
    return value


def dumps(value: Any, *, indent: int | None = 2) -> str:
    return json.dumps(native(value), indent=indent, allow_nan=False, ensure_ascii=False) + "\n"


def _bad_constant(value: str):
    raise ValueError("Nonfinite JSON constant: " + value)


def loads(text: str | bytes) -> Any:
    value = json.loads(text, parse_constant=_bad_constant)
    native(value)  # also rejects exponent overflow, e.g. 1e999
    return value


def read_json(path: str | Path) -> Any:
    return loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, value: Any) -> Path:
    path = Path(path)
    content = dumps(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)
    return path


def configure(cls: type[T], mapping: dict[str, Any] | None = None) -> T:
    mapping = {} if mapping is None else mapping
    if not isinstance(mapping, dict):
        raise ValueError("Configuration must be a JSON object")
    unknown = set(mapping) - {f.name for f in fields(cls) if f.init}
    if unknown:
        raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
    native(mapping)
    return cls(**mapping)


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_root() -> Path:
    return Path(__file__).resolve().parents[2]


def provenance(root: str | Path | None = None) -> dict[str, Any]:
    root = Path(root) if root else source_root()
    result: dict[str, Any] = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {}, "git_commit": None, "git_tree": None,
        "git_dirty": None, "source_sha256": {},
    }
    for package in ("archimedefan", "numpy", "scipy", "matplotlib", "cadquery"):
        try:
            result["packages"][package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            result["packages"][package] = None
    # An extracted package or wheel can sit inside an unrelated ancestor Git
    # checkout. Attribute a revision only when the package's source root is the
    # actual Git work-tree root, not merely somewhere below one.
    try:
        git_root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root,
                                  capture_output=True, text=True, check=True, timeout=5).stdout.strip()
        exact_checkout = Path(git_root).resolve() == root.resolve()
    except (OSError, subprocess.SubprocessError):
        exact_checkout = False
    if exact_checkout:
        for key, arguments in (("git_commit", ["rev-parse", "HEAD"]),
                               ("git_tree", ["rev-parse", "HEAD^{tree}"]),
                               ("git_dirty", ["status", "--porcelain", "--untracked-files=normal"])):
            try:
                output = subprocess.run(["git", *arguments], cwd=root, capture_output=True,
                                        text=True, check=True, timeout=5).stdout.strip()
                result[key] = bool(output) if key == "git_dirty" else output
            except (OSError, subprocess.SubprocessError):
                pass
    # Package hashes remain available after wheel installation or ZIP extraction.
    package_dir = Path(__file__).resolve().parent
    for path in sorted(package_dir.rglob("*")):
        if path.is_file() and path.suffix in (".py", ".js", ".css", ".html"):
            result["source_sha256"]["archimedefan/" + path.relative_to(package_dir).as_posix()] = sha256_file(path)
    extra_patterns = ("configs/*.json", "configs/*.csv", "scripts/*.py", "requirements*.txt",
                      "pyproject.toml", "*.bat", ".github/workflows/*.yml", ".github/workflows/*.yaml")
    for pattern in extra_patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                result["source_sha256"][path.relative_to(root).as_posix()] = sha256_file(path)
    return result


def manifest(directory: str | Path, *, exclude: tuple[str, ...] = ("manifest.json",)) -> dict:
    directory = Path(directory)
    return {path.relative_to(directory).as_posix(): {
        "bytes": path.stat().st_size, "sha256": sha256_file(path)
    } for path in sorted(directory.rglob("*"))
        if path.is_file() and path.relative_to(directory).as_posix() not in exclude and not path.name.endswith(".tmp")}
