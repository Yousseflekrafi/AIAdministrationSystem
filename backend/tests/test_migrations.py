import os
import subprocess
import sys

from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL


def test_models_match_migrations() -> None:
    """Fails when a model change is missing an Alembic migration."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
