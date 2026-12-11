import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docintel.config import Settings  # noqa: E402


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    sample_dir = tmp_path / "samples"
    sample_dir.mkdir()
    return Settings(
        db_path=tmp_path / "out" / "test.db",
        sample_dir=sample_dir,
        out_dir=tmp_path / "out",
        chunk_size=200,
        chunk_overlap=40,
    )


@pytest.fixture()
def sample_dir(settings: Settings) -> Path:
    return settings.sample_dir
