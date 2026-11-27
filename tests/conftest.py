import pytest

@pytest.fixture(autouse=True)
def ai_allow_file(tmp_path, monkeypatch):
    allow_file = tmp_path / "ai.enabled"
    allow_file.touch()
    monkeypatch.setenv("AI_ALLOW_FILE", str(allow_file))
    return allow_file
