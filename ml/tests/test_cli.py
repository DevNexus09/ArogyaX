import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from arogya_ml.cli import app

runner = CliRunner()


def test_help_lists_data_group() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "data" in result.output


def test_data_verify_passes(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_bytes(b"hello")
    m = tmp_path / "MANIFEST.json"
    m.write_text(json.dumps({"f.txt": hashlib.sha256(b"hello").hexdigest()}))
    result = runner.invoke(app, ["data", "verify", "--manifest", str(m)])
    assert result.exit_code == 0, result.output
    assert "1 ok" in result.output


def test_data_verify_fails_on_mismatch(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_bytes(b"changed")
    m = tmp_path / "MANIFEST.json"
    m.write_text(json.dumps({"f.txt": "0" * 64}))
    result = runner.invoke(app, ["data", "verify", "--manifest", str(m)])
    assert result.exit_code == 1
    assert "f.txt" in result.output


def test_data_verify_bad_manifest_exits_2(tmp_path: Path) -> None:
    result = runner.invoke(app, ["data", "verify", "--manifest", str(tmp_path / "nope.json")])
    assert result.exit_code == 2
