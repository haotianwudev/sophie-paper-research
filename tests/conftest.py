import os

import pytest


@pytest.fixture(autouse=True)
def isolated_environ(monkeypatch):
    """SOPHIE's settings read os.environ (and the CLI loads a .env into it): never leak between tests,
    and never read the machine's real skill folders or wiki."""
    saved = dict(os.environ)
    monkeypatch.setenv("SOPHIE_SKILL_DIRS", "")
    monkeypatch.delenv("SOPHIE_WIKI_DIR", raising=False)
    yield
    os.environ.clear()
    os.environ.update(saved)
