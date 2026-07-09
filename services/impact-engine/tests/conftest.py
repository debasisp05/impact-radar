import pytest

from impact_engine.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings()
