import pytest
from app.config.settings import get_settings


@pytest.fixture(autouse=True)
def _default_disable_dev_access(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DEV_ACCESS_ENABLED", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
