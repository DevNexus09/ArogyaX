"""Verify downloaded datasets against data/MANIFEST.json ({relative file: sha256}).

Raw files are git-ignored; the manifest is committed, so anyone can prove they trained on the
same bytes (design §6.3: datasets are "downloaded with checksum").
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CHUNK = 1 << 20


class ManifestError(Exception):
    """The manifest itself is unusable (missing, malformed, or points outside the data dir)."""


@dataclass
class VerifyResult:
    ok: list[str] = field(default_factory=list)
    mismatched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.mismatched and not self.missing


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _load(manifest: Path) -> dict[str, str]:
    if not manifest.is_file():
        raise ManifestError(f"manifest not found: {manifest}")
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest is not valid JSON: {exc}") from exc
    if not isinstance(entries, dict):
        raise ManifestError("manifest must be a JSON object of {file: sha256}")
    for rel, digest in entries.items():
        if not isinstance(digest, str) or not _SHA256.match(digest):
            raise ManifestError(f"{rel}: expected a lowercase hex sha256, got {digest!r}")
    return entries


def verify_manifest(manifest: Path) -> VerifyResult:
    entries = _load(manifest)
    root = manifest.parent.resolve()
    result = VerifyResult()
    for rel, expected in sorted(entries.items()):
        path = (root / rel).resolve()
        if not path.is_relative_to(root):
            raise ManifestError(f"{rel}: path points outside {root}")
        if not path.is_file():
            result.missing.append(rel)
        elif sha256_file(path) != expected:
            result.mismatched.append(rel)
        else:
            result.ok.append(rel)
    return result
