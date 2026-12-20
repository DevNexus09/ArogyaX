import hashlib
import json
from pathlib import Path

import pytest

from arogya_ml.datasets.checksums import ManifestError, sha256_file, verify_manifest


def _write(root: Path, rel: str, data: bytes) -> str:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _manifest(root: Path, entries: dict[str, str]) -> Path:
    m = root / "MANIFEST.json"
    m.write_text(json.dumps(entries))
    return m


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    data = b"x" * 3_000_000  # bigger than one read chunk
    expected = _write(tmp_path, "big.bin", data)
    assert sha256_file(tmp_path / "big.bin") == expected


def test_all_files_ok(tmp_path: Path) -> None:
    good = _write(tmp_path, "raw/a.csv", b"a,b\n1,2\n")
    result = verify_manifest(_manifest(tmp_path, {"raw/a.csv": good}))
    assert result.ok == ["raw/a.csv"]
    assert result.passed


def test_reports_mismatch_and_missing(tmp_path: Path) -> None:
    _write(tmp_path, "raw/changed.csv", b"new content")
    result = verify_manifest(
        _manifest(tmp_path, {"raw/changed.csv": "0" * 64, "raw/gone.csv": "1" * 64})
    )
    assert result.mismatched == ["raw/changed.csv"]
    assert result.missing == ["raw/gone.csv"]
    assert not result.passed


def test_empty_manifest_passes(tmp_path: Path) -> None:
    assert verify_manifest(_manifest(tmp_path, {})).passed


def test_paths_must_stay_inside_data_dir(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="outside"):
        verify_manifest(_manifest(tmp_path, {"../secret.txt": "0" * 64}))


def test_rejects_malformed_hash(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="sha256"):
        verify_manifest(_manifest(tmp_path, {"raw/a.csv": "not-a-hash"}))


def test_missing_manifest_file(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="not found"):
        verify_manifest(tmp_path / "MANIFEST.json")
