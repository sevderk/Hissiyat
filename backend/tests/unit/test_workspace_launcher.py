import sys

import pytest

from app import local_workspace
from app.core.migrations import MigrationSafetyError


def test_unverified_database_configuration_keeps_local_workspace_available(monkeypatch, capsys):
    def unavailable(_target):
        raise MigrationSafetyError("fixture-private-config-detail")

    received = {}
    monkeypatch.setattr(sys, "argv", ["local_workspace", "--port", "8066", "--without-model", "--persistent-history"])
    monkeypatch.setattr(local_workspace, "migration_settings", unavailable)
    monkeypatch.setattr(local_workspace, "create_app", lambda settings: settings)
    monkeypatch.setattr(local_workspace.uvicorn, "run", lambda app, **kwargs: received.update(settings=app, **kwargs))

    local_workspace.main()

    settings = received["settings"]
    assert settings.workspace_persistence
    assert not settings.database_is_configured
    assert settings.local_interpretation_model_disabled
    assert settings.google_trends_api_key is None
    assert received["host"] == "127.0.0.1"
    assert received["port"] == 8066
    warning = capsys.readouterr().err
    assert "Saved history is unavailable" in warning
    assert "fixture-private-config-detail" not in warning


def test_launcher_ownership_marker_requires_the_running_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["local_workspace", "--port", "8066", "--workspace-root", str(tmp_path)])
    monkeypatch.setattr(local_workspace.uvicorn, "run", lambda *_args, **_kwargs: pytest.fail("unexpected listener"))

    with pytest.raises(SystemExit) as error:
        local_workspace.main()

    assert error.value.code == 2
