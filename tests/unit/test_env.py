"""Unit tests for lib/lda/env.py: reading the workspace .env (#71)."""

import base64
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from lda import env  # noqa: E402

ENV_TEXT = """# LDA workspace configuration
LIFERAY_HOST=https://test.demo
LIFERAY_ADMIN_EMAIL_ADDRESS = admin@example.com
LIFERAY_ADMIN_PASSWORD=pa$$=word
#LIFERAY_HOST=https://commented.out

NOT A SETTING
"""


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(ENV_TEXT, encoding="utf-8")
    (tmp_path / "meta").write_text('{"host_name": "test.demo", "ssl": "true"}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_the_env_file_is_found_from_a_nested_folder(workspace, monkeypatch):
    nested = workspace / "liferay" / "specs"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    assert pathlib.Path(env.get_env_path()) == workspace / ".env"


def test_no_env_file_anywhere_returns_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # A parent of the temporary folder could hold a .env: pretend that no file exists anywhere.
    monkeypatch.setattr("os.path.exists", lambda path: False)
    assert env.get_env_path() is None


def test_a_missing_env_file_stops_the_script(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(env, "get_env_path", lambda: None)
    with pytest.raises(SystemExit) as stop:
        env.read_env_variable("LIFERAY_HOST")
    assert stop.value.code == 1
    assert ".env file not found" in capsys.readouterr().out


def test_values_are_read_literally(workspace):
    # Passwords may contain $ and =: only the first = separates the key; nothing is expanded.
    assert env.get_admin_password() == "pa$$=word"


def test_keys_and_values_are_trimmed(workspace):
    assert env.get_admin_email() == "admin@example.com"


def test_comments_are_skipped(workspace):
    assert env.get_host() == "https://test.demo"


def test_an_optional_key_falls_back_to_its_default(workspace):
    assert env.read_env_variable("IMAGE_PROVIDER", default_value="none") == "none"


def test_the_host_defaults_to_the_local_ldm_host(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("LIFERAY_ADMIN_PASSWORD=x\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert env.get_host() == "https://localhost"


def test_a_missing_required_key_stops_the_script_without_printing_values(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text("LIFERAY_ADMIN_PASSWORD=secret\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stop:
        env.get_admin_email()
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "LIFERAY_ADMIN_EMAIL_ADDRESS" in out
    assert "secret" not in out


def test_the_auth_header_is_basic_auth_of_the_admin(workspace):
    header = env.get_auth_headers()["Authorization"]
    assert header.startswith("Basic ")
    assert base64.b64decode(header[len("Basic ") :]).decode() == "admin@example.com:pa$$=word"


# --- the host guard (#475) -------------------------------------------------------------------------------------


def set_env(workspace, text):
    (workspace / ".env").write_text(text, encoding="utf-8")


def test_the_ldm_projects_host_is_allowed(workspace):
    assert env.get_host() == "https://test.demo"


def test_localhost_is_allowed(workspace):
    set_env(workspace, "LIFERAY_HOST=https://localhost:8443\n")
    assert env.get_host() == "https://localhost:8443"


def test_another_host_is_refused(workspace):
    set_env(workspace, "LIFERAY_HOST=https://shared.example.com\n")
    with pytest.raises(SystemExit) as stop:
        env.get_host()
    message = str(stop.value.code)
    assert "https://shared.example.com" in message and "test.demo" in message
    assert "LDA_ALLOW_REMOTE_HOST=true" in message


def test_a_host_from_env_does_not_make_itself_local(workspace):
    # meta, not .env, says which host is the LDM project's: another .demo name is refused too
    set_env(workspace, "LIFERAY_HOST=https://other.demo\n")
    with pytest.raises(SystemExit):
        env.get_host()


def test_the_guard_finds_meta_next_to_env_from_a_nested_folder(workspace, monkeypatch):
    nested = workspace / "liferay" / "specs"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    assert env.get_host() == "https://test.demo"


def test_without_meta_only_localhost_is_local(workspace):
    (workspace / "meta").unlink()
    with pytest.raises(SystemExit) as stop:
        env.get_host()
    assert "no LDM meta file found" in str(stop.value.code)


@pytest.mark.parametrize("value, allowed", [("true", True), ("TRUE ", True), ("false", False), ("1", False)])
def test_the_opt_in_allows_another_host(workspace, value, allowed):
    set_env(workspace, f"LIFERAY_HOST=https://shared.example.com\nLDA_ALLOW_REMOTE_HOST={value}\n")
    if allowed:
        assert env.get_host() == "https://shared.example.com"
    else:
        with pytest.raises(SystemExit):
            env.get_host()


def test_an_unchecked_read_never_refuses(workspace):
    set_env(workspace, "LIFERAY_HOST=https://shared.example.com\n")
    assert env.get_host(check=False) == "https://shared.example.com"


def test_the_rest_client_refuses_another_host(workspace):
    from lda.rest import Liferay

    set_env(
        workspace,
        "LIFERAY_HOST=https://shared.example.com\nLIFERAY_ADMIN_EMAIL_ADDRESS=a@b.c\nLIFERAY_ADMIN_PASSWORD=x\n",
    )
    with pytest.raises(SystemExit):
        Liferay()


def test_env_runs_as_a_script_with_the_host_check(workspace):
    # the resume skill runs lib/lda/env.py directly; the host check must import lda.tls from there
    import subprocess

    script = pathlib.Path(__file__).resolve().parents[2] / "lib" / "lda" / "env.py"
    ok = subprocess.run([sys.executable, str(script)], cwd=workspace, capture_output=True, text=True, timeout=30)
    assert ok.returncode == 0 and "targeting https://test.demo" in ok.stdout, ok.stderr
    set_env(workspace, "LIFERAY_HOST=https://shared.example.com\nLIFERAY_ADMIN_EMAIL_ADDRESS=a@b.c\n")
    refused = subprocess.run([sys.executable, str(script)], cwd=workspace, capture_output=True, text=True, timeout=30)
    assert refused.returncode == 1 and "not this LDM project's host" in refused.stderr
