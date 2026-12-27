"""Unit tests for the settings registry and the workspace settings file (lib/lda/settings.py, #375)."""

import subprocess
import sys
from pathlib import Path

import pytest

from lda import settings

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "settings.py"

# The setting's default, whatever model it names now (#627).
GEMINI_DEFAULT = settings.find("images.gemini-model").default


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for variable in ("GEMINI_API_KEY", "OPENAI_API_KEY", "PIXABAY_API_KEY"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("LDA_HOME", str(tmp_path / "global"))
    (tmp_path / ".env").write_text(
        "LIFERAY_HOST=https://demo.test\nLIFERAY_ADMIN_EMAIL_ADDRESS=agent@demo.test\n"
        "LIFERAY_ADMIN_PASSWORD=pa$$word-secret\nGEMINI_API_KEY=gemini-secret-value\n",
        encoding="utf-8",
    )
    return tmp_path


def run(*args, environment=None):
    import os

    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env={**os.environ, **(environment or {})}
    )


def test_every_setting_has_a_known_group_and_home():
    keys = [s.key for s in settings.REGISTRY]
    assert len(keys) == len(set(keys))
    for setting in settings.REGISTRY:
        assert setting.group in settings.GROUPS
        assert setting.home in ("env", "workspace", "liferay")
        assert (setting.home == "env") == bool(setting.variable)


def test_secrets_are_never_shown(workspace):
    for key in ("liferay.password", "images.gemini-key"):
        value, home = settings.display_value(settings.find(key))
        assert value == "set (.env)"
        assert ".env" in home
    assert settings.display_value(settings.find("images.openai-key"))[0] == "not set"


def test_show_prints_no_secret(workspace):
    result = run("show", environment={"OPENAI_API_KEY": "openai-from-system"})
    assert result.returncode == 0, result.stderr
    assert "gemini-secret-value" not in result.stdout
    assert "openai-from-system" not in result.stdout
    assert "set (system environment)" in result.stdout
    assert "pa$$word-secret" not in result.stdout
    assert "https://demo.test" in result.stdout


def test_set_refuses_secrets_and_managed_settings(workspace):
    assert "never set through LDA" in settings.validate_set("images.gemini-key", "abc")
    assert "managed by LDA" in settings.validate_set("liferay.host", "https://other.test")
    assert "not one of" in settings.validate_set("images.provider", "dalle")
    assert "unknown setting" in settings.validate_set("images.nope", "x")
    assert settings.validate_set("images.gemini-model", "gemini-3-pro-image") == ""


def test_set_through_the_script_writes_and_reads_back(workspace):
    result = run("set", "images.openai-model", "gpt-image-2.5-flare")
    assert result.returncode == 0, result.stdout
    assert settings.read_workspace()["images.openai-model"] == "gpt-image-2.5-flare"
    refused = run("set", "images.openai-key", "sk-should-not-be-written")
    assert refused.returncode == 1
    assert "sk-should-not-be-written" not in (workspace / "lda-settings.properties").read_text(encoding="utf-8")


def test_write_keeps_comments_and_other_keys(workspace):
    assert settings.ensure_workspace_file()
    assert not settings.ensure_workspace_file()
    settings.write_workspace("images.provider", "openverse")
    path = workspace / "lda-settings.properties"
    path.write_text(path.read_text(encoding="utf-8") + "# my note\ncustom=1\n", encoding="utf-8")
    settings.write_workspace("images.provider", "gemini")
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# LDA workspace settings")
    assert "# my note" in text and "custom=1" in text
    assert text.count("images.provider=") == 1
    assert settings.read_workspace()["images.provider"] == "gemini"


def test_workspace_value_falls_back_to_the_default(workspace):
    assert GEMINI_DEFAULT and settings.workspace_value("images.gemini-model") == GEMINI_DEFAULT
    settings.write_workspace("images.gemini-model", "another-image-model")
    assert settings.workspace_value("images.gemini-model") == "another-image-model"


def test_flag_and_osgi_helpers(workspace):
    from lda.requirements import OSGI_CONFIGS, REQUIRED_FLAGS

    (workspace / "files").mkdir()
    flags = list(REQUIRED_FLAGS)
    lines = [f"feature.flag.{flag}=true" for flag in flags[1:]] + [f"feature.flag.{flags[0]}=false"]
    (workspace / "files" / "portal-ext.properties").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert settings.missing_flags() == [flags[0]]
    assert len(settings.wrong_osgi()) == sum(len(v) for v in OSGI_CONFIGS.values())
    (workspace / "osgi" / "configs").mkdir(parents=True)
    for name, values in OSGI_CONFIGS.items():
        body = "".join(f"{k}={v}\n" for k, v in values.items())
        (workspace / "osgi" / "configs" / name).write_text(body, encoding="utf-8")
    assert settings.wrong_osgi() == []


def test_api_keys_fall_back_to_the_system_environment(workspace, monkeypatch):
    gemini, openai = settings.find("images.gemini-key"), settings.find("images.openai-key")
    monkeypatch.setenv("GEMINI_API_KEY", "from-system")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-from-system")
    assert settings.secret_value(gemini) == ("gemini-secret-value", ".env")  # .env wins
    assert settings.secret_value(openai) == ("openai-from-system", "system environment")
    monkeypatch.delenv("OPENAI_API_KEY")
    assert settings.secret_value(openai) == ("", "")


def test_liferay_credentials_never_come_from_the_system_environment(workspace, monkeypatch):
    (workspace / ".env").write_text("LIFERAY_HOST=https://demo.test\n", encoding="utf-8")
    monkeypatch.setenv("LIFERAY_ADMIN_PASSWORD", "from-system")
    assert settings.secret_value(settings.find("liferay.password")) == ("", "")


def test_remove_restores_the_default(workspace):
    settings.write_workspace("images.gemini-model", "x")
    settings.write_workspace("images.provider", "openverse")
    settings.remove_workspace("images.gemini-model")
    assert settings.workspace_value("images.gemini-model") == GEMINI_DEFAULT
    assert settings.read_workspace()["images.provider"] == "openverse"


def test_global_file_location(monkeypatch, tmp_path):
    monkeypatch.delenv("LDA_HOME", raising=False)
    assert settings.global_file() == Path.home() / ".lda" / "settings.properties"
    monkeypatch.setenv("LDA_HOME", str(tmp_path))
    assert settings.global_file() == tmp_path / "settings.properties"


def test_choices_cascade_workspace_global_default(workspace):
    key = "images.gemini-model"
    assert settings.choice(key) == (GEMINI_DEFAULT, "default")
    settings.write_file(settings.global_file(), key, "global-model", settings.GLOBAL_HEADER)
    assert settings.choice(key) == ("global-model", "global")
    settings.write_workspace(key, "workspace-model")
    assert settings.choice(key) == ("workspace-model", "workspace")
    settings.remove_workspace(key)
    assert settings.choice(key) == ("global-model", "global")
    assert settings.choice("images.provider") == ("", "")


def test_keys_cascade_env_global_system(workspace, monkeypatch):
    openai = settings.find("images.openai-key")
    monkeypatch.setenv("OPENAI_API_KEY", "from-system")
    assert settings.secret_value(openai) == ("from-system", "system environment")
    settings.write_file(settings.global_file(), "OPENAI_API_KEY", "from-global", settings.GLOBAL_HEADER)
    assert settings.secret_value(openai) == ("from-global", "global")
    (workspace / ".env").write_text(
        (workspace / ".env").read_text(encoding="utf-8") + "OPENAI_API_KEY=from-env\n", encoding="utf-8"
    )
    assert settings.secret_value(openai) == ("from-env", ".env")


def test_liferay_login_never_comes_from_the_global_file(workspace):
    (workspace / ".env").write_text("LIFERAY_HOST=https://demo.test\n", encoding="utf-8")
    settings.write_file(settings.global_file(), "LIFERAY_ADMIN_PASSWORD", "global-pw", settings.GLOBAL_HEADER)
    assert settings.secret_value(settings.find("liferay.password")) == ("", "")


def test_set_global_through_the_script(workspace):
    home = workspace / "global"
    result = run("set", "--global", "images.openai-model", "gpt-image-2.5-flare", environment={"LDA_HOME": str(home)})
    assert result.returncode == 0, result.stdout
    text = (home / "settings.properties").read_text(encoding="utf-8")
    assert text.startswith("# LDA global settings")
    assert "images.openai-model=gpt-image-2.5-flare" in text
    assert not (workspace / "lda-settings.properties").exists()
    settings.write_workspace("images.openai-model", "gpt-image-2")
    again = run("set", "--global", "images.openai-model", "gpt-image-2.5-sunburst", environment={"LDA_HOME": str(home)})
    assert "this workspace overrides it" in again.stdout
    refused = run("set", "--global", "images.gemini-key", "secret", environment={"LDA_HOME": str(home)})
    assert refused.returncode == 1
    assert "images.gemini-key" not in (home / "settings.properties").read_text(encoding="utf-8")


def test_show_names_the_layer(workspace):
    home = workspace / "global"
    settings.write_file(home / "settings.properties", "images.provider", "openverse", settings.GLOBAL_HEADER)
    settings.write_file(
        home / "settings.properties", "PIXABAY_API_KEY", "pixabay-global-secret", settings.GLOBAL_HEADER
    )
    result = run("show", environment={"LDA_HOME": str(home)})
    assert "openverse (global)" in result.stdout
    assert f"{GEMINI_DEFAULT} (default)" in result.stdout
    assert "set (global)" in result.stdout
    assert "pixabay-global-secret" not in result.stdout


def test_the_remote_host_opt_in_is_never_set_through_lda():
    # an agent that hits the host guard must not be able to switch it off (#475)
    reason = settings.validate_set("liferay.remote", "true")
    assert "never set through LDA" in reason and "LDA_ALLOW_REMOTE_HOST=true" in reason
