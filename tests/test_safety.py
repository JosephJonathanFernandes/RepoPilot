from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path

from repopilot.cli import analyze, main


def test_analysis_never_executes_repository_code(tmp_path: Path) -> None:
    """Verify RepoPilot never executes setup.py, conftest.py, or module code."""
    marker_setup = tmp_path / "executed_setup.marker"
    marker_conftest = tmp_path / "executed_conftest.marker"
    marker_main = tmp_path / "executed_main.marker"

    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "untrusted"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (tmp_path / "setup.py").write_text(
        f"from pathlib import Path\nPath({str(marker_setup)!r}).write_text('ran', encoding='utf-8')\n",
        encoding="utf-8",
    )
    (tmp_path / "conftest.py").write_text(
        f"from pathlib import Path\nPath({str(marker_conftest)!r}).write_text('ran', encoding='utf-8')\n",
        encoding="utf-8",
    )
    (tmp_path / "app.py").write_text(
        f"from pathlib import Path\nPath({str(marker_main)!r}).write_text('ran', encoding='utf-8')\n"
        "if __name__ == '__main__':\n    pass\n",
        encoding="utf-8",
    )

    payload = analyze(tmp_path, output_format="json")
    with redirect_stdout(io.StringIO()):
        exit_code = main([str(tmp_path), "--json", "--quiet"])

    assert exit_code == 0
    scanned_paths = {item["path"] for item in payload["inventory"]["files"]}
    assert "setup.py" in scanned_paths
    assert "conftest.py" in scanned_paths
    assert not marker_setup.exists()
    assert not marker_conftest.exists()
    assert not marker_main.exists()
