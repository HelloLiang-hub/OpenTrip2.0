import json
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import config
from app.services.attraction_research import choose_research_source


def test_tavily_runtime_key_full_mask_and_immediate_effect_without_changing_cookie():
    fixture_key = "fixture-only-secret"
    with TemporaryDirectory() as work:
        target = Path(work) / "data" / "runtime_settings.json"
        fake_settings = config.Settings(xhs_cookie="", tavily_api_key="env-fixture")
        with patch.object(config, "_RUNTIME_SETTINGS_FILE", target), \
                patch.object(config, "_LEGACY_RUNTIME_SETTINGS_FILE", Path(work) / "runtime_settings.json"), \
                patch.object(config, "_runtime_overrides", {}), patch.object(config, "settings", fake_settings), \
                patch.object(config, "_sync_env_from_settings"):
            assert config.get_runtime_settings()["tavily_api_key"] == "••••••••"
            first = config.update_runtime_settings({"tavily_api_key": fixture_key})
            assert first["tavily_api_key"] == "••••••••"
            assert first["travel_research_source"] == "tavily"
            assert fixture_key not in json.dumps(first)
            assert config.get_settings().tavily_api_key == fixture_key
            assert choose_research_source(config.get_settings().xhs_cookie) == "tavily"
            assert json.loads(target.read_text())["tavily_api_key"] == fixture_key
            assert stat.S_IMODE(target.stat().st_mode) == 0o600
            second = config.update_runtime_settings({"tavily_api_key": first["tavily_api_key"], "openai_model": "synthetic"})
            assert second["tavily_api_key"] == first["tavily_api_key"]
            assert config.get_settings().tavily_api_key == fixture_key
            assert config._load_runtime_overrides() == {"tavily_api_key": fixture_key, "openai_model": "synthetic"}


def test_saved_existing_overrides_survive_migration_with_tavily_research():
    with TemporaryDirectory() as work:
        root = Path(work)
        old = root / "runtime_settings.json"
        old.write_text(json.dumps({"xhs_cookie": "synthetic-cookie", "openai_model": "test-model"}))
        target = root / "data" / "runtime_settings.json"
        with patch.object(config, "_RUNTIME_SETTINGS_FILE", target), \
                patch.object(config, "_LEGACY_RUNTIME_SETTINGS_FILE", old), \
                patch.object(config, "settings", config.Settings()), patch.object(config, "_sync_env_from_settings"):
            original = config._load_runtime_overrides()
            with patch.object(config, "_runtime_overrides", original):
                updated = config.update_runtime_settings({"tavily_api_key": "fixture"})
                assert updated["travel_research_source"] == "tavily"
                assert config.get_settings().xhs_cookie == "synthetic-cookie"
                assert config._load_runtime_overrides() == {**original, "tavily_api_key": "fixture"}
                assert json.loads(old.read_text()) == original


def test_failed_persistence_does_not_change_the_effective_key():
    with patch.object(config, "_runtime_overrides", {"tavily_api_key": "prior"}), \
            patch.object(config, "settings", config.Settings(tavily_api_key="prior")), \
            patch.object(config, "_persist_runtime_overrides", side_effect=PermissionError("fixture")):
        try:
            config.update_runtime_settings({"tavily_api_key": "new"})
        except PermissionError:
            assert config.get_settings().tavily_api_key == "prior"
            assert config._runtime_overrides["tavily_api_key"] == "prior"
        else:
            raise AssertionError("配置保存错误不能被标记为成功")


def test_runtime_api_can_save_tavily_only_without_echoing_the_key_or_resetting_agents():
    from fastapi.testclient import TestClient
    from app.api.main import app
    from app.api.routes import settings as settings_route

    with TemporaryDirectory() as work:
        root = Path(work)
        with patch.object(config, "_RUNTIME_SETTINGS_FILE", root / "data" / "runtime_settings.json"), \
                patch.object(config, "_LEGACY_RUNTIME_SETTINGS_FILE", root / "runtime_settings.json"), \
                patch.object(config, "_runtime_overrides", {}), patch.object(config, "settings", config.Settings(xhs_cookie="")), \
                patch.object(config, "_sync_env_from_settings"), patch.object(settings_route, "reset_trip_planner_agent") as reset, \
                TestClient(app) as client:
            key = "local-test-key-no-provider-requests"
            response = client.put("/api/settings", json={"tavily_api_key": key})
            assert response.status_code == 200
            for r in (response, client.get("/api/settings")):
                assert key not in r.text and r.json()["data"]["tavily_api_key"] == "••••••••"
                assert r.json()["data"]["travel_research_source"] == "tavily"
            assert config.get_settings().tavily_api_key == key
            reset.assert_not_called()
