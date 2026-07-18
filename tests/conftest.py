import shutil
from pathlib import Path

import pytest

FIXTURE_REPO = Path(__file__).parent / "fixtures" / "repo"


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Path:
    """A throwaway copy of tests/fixtures/repo so tests can build books,
    write outputs, etc. without ever touching the checked-in fixtures or
    the real knowledge/network content."""
    dest = tmp_path / "repo"
    shutil.copytree(FIXTURE_REPO, dest)
    return dest


@pytest.fixture
def mini_project_dir(fixture_repo: Path) -> Path:
    return fixture_repo / "projects" / "mini-network"
