"""Tests for the maintenance scripts that ship with the repository."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "scripts" / "generate_seed_sql.py"
COMMITTED_SEED = ROOT / "sql" / "seed.sql"


def run_generator(output: Path) -> subprocess.CompletedProcess:
    """Run the seed generator and write the SQL file to ``output``."""
    return subprocess.run(
        [sys.executable, str(GENERATOR), "--output", str(output)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


def test_the_generator_script_exists():
    assert GENERATOR.is_file(), "scripts/generate_seed_sql.py is missing"


def test_the_generator_writes_the_schema_and_the_mi_vida_map(tmp_path):
    output = tmp_path / "seed.sql"

    result = run_generator(output)

    assert result.returncode == 0, result.stderr
    content = output.read_text(encoding="utf-8")

    # The encoding is declared first.
    assert content.startswith("SET NAMES utf8mb4;")
    # The three tables of the schema.
    assert "CREATE TABLE IF NOT EXISTS mind_maps" in content
    assert "CREATE TABLE IF NOT EXISTS nodes" in content
    assert "CREATE TABLE IF NOT EXISTS map_comments" in content
    # The data: the bundled map and its nodes.
    assert "INSERT IGNORE INTO mind_maps" in content
    assert "INSERT IGNORE INTO nodes" in content
    assert "Mi vida" in content
    assert "Inversiones" in content
    # A re-run must not fail on the explicit ids.
    assert "INSERT IGNORE INTO" in content


def test_the_generator_reports_what_it_wrote(tmp_path):
    output = tmp_path / "seed.sql"

    result = run_generator(output)

    assert result.returncode == 0, result.stderr
    assert "Mi vida" in result.stdout
    assert "nodes" in result.stdout
    assert str(output) in result.stdout


def test_the_generator_is_stable(tmp_path):
    first = tmp_path / "first.sql"
    second = tmp_path / "second.sql"

    assert run_generator(first).returncode == 0
    assert run_generator(second).returncode == 0

    assert first.read_text(encoding="utf-8") == second.read_text(encoding="utf-8")


def test_the_committed_seed_matches_the_generator(tmp_path):
    """The committed SQL file never drifts away from the application."""
    output = tmp_path / "seed.sql"

    assert run_generator(output).returncode == 0
    assert COMMITTED_SEED.is_file(), "sql/seed.sql is missing"
    assert COMMITTED_SEED.read_text(encoding="utf-8") == output.read_text(encoding="utf-8")
